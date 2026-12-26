"""Singleplayer-only experiment runner. All writes are in a fresh run or in cache/r3."""
import argparse
import datetime
import gzip
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import time
import traceback

from build import ROOT, MC, MOD, NATIVES, NAMED, CACHE, LOCK, build, classpath, require, sha, tool

RUNS = ROOT / "runs/r3-lab"
from construction import gate_steps
LAB15 = ROOT / "runs/r3-stage15"
SURVEY = ROOT / "game/1.16.1/saves/Survey"
MANIFEST = ROOT / "runs/survey/20261223-164854-468453/evidence/primary-sha256.json"
ROUTE = ROOT / "tools/r3-engine/MC-Route-R3-1764513580.json"
ROUTE_HASH = "37df3b9013bdd97479e25fba5641041f88006bf1b96bde214cb2deb6b6386730"
CASES = {"low":("chain","west","A_low"),"prime":("chain","west","A_prime"),
         "surplus":("chain","west","A_low"),"low-normal":("chain","west","A_low"),
         **{"west-"+k: ("fill","west",k) for k in ("resume","shift","delay","missing","menu","focus","hit","hit-row","stop","split","f8")},"observe": ("observe", "west", "clean"),
         **{k:(k,"west","isolated") for k in ("bridge","combat","barter","pearl")},
         "pearl-control": ("pearl","west","control"),
         "west-normal": ("fill","west","normal"),
         "B-craft": ("return","north","B"),
         "C04": ("cast","west","five"), "C04-three": ("cast","west","three"),
         **{k: ("return", "west" if k!="B" else "north",k) for k in ("A_prime","A_low","B")},
         **{s+"-walk": ("approach",s,"walk") for s in ("west","north")},
         **{s: ("fill",s,"clean") for s in ("west","north")},
         **{s+"-deflect": ("fill",s,"deflect") for s in ("west","north")},
         "west-drift": ("fill","west","drift"),
         **{k: ("motion", "west", k) for k in ("walk","wall","stop")}}


EXPECTED_STOP={"west-f8":"emergency_stop","stop":"emergency_stop","west-stop":"emergency_stop","west-drift":"position_drift",
               "west-hit":"hurt","west-focus":"focus_lost","west-menu":"unexpected_menu","west-missing":"confirm_timeout_5"}


def write(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf8")


def verify(folder=SURVEY):
    require(sha(MANIFEST) == "b806b1708ac3392c959994d5276da16ade6b2f76ce6e2a7a17991223f68b4dcb",
            "Unexpected Survey manifest")
    hashes = json.loads(MANIFEST.read_bytes())
    for rel, h in hashes.items():
        p = (folder / rel).resolve(strict=True)
        require(p.is_relative_to(folder.resolve()) and sha(p) == h, f"Changed Survey file {rel}")
    return hashes


def copy_fixture(folder):
    dst = folder / "instance/saves/R3Lab"
    for rel in verify():
        out = dst / rel
        out.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(SURVEY / rel, out)
    verify(dst)
    level = dst / "level.dat"
    raw = gzip.decompress(level.read_bytes())
    def name(v):
        return b"\x08\x00\x09LevelName" + struct.pack(">H", len(v)) + v
    require(raw.count(name(b"Survey")) == 1, "Unexpected save name")
    level.write_bytes(gzip.compress(raw.replace(name(b"Survey"), name(b"R3Lab"))))
    (dst / "r3.marker").write_text(folder.name, encoding="ascii")
    (folder / "instance/options.txt").write_text("\n".join([
        "version:2567", "autoJump:false", "enableVsync:false", "pauseOnLostFocus:true",
        "snooperEnabled:false", "fullscreen:false", "realmsNotifications:false", "hideServerAddress:true",
        "renderDistance:4", "maxFps:60", "guiScale:2", "graphicsMode:0", "mipmapLevels:0", "gamma:1.0",
        "tutorialStep:none", "soundCategory_master:0.0", "chatOpacity:0.0", "chatHeightUnfocused:0.0",
        "lang:en_us", "bobView:false", "resourcePacks:[]", "incompatibleResourcePacks:[]", ""]),
        encoding="ascii")


def plan_for(case, route, confirm=20):
    task, side, mode = CASES[case]
    frame = route["frame_fill"][side]
    sequence = [dict(t, pos=t["frame"]) for t in frame["sequence"]]
    start = frame["feet"].copy()
    if mode=="drift":
        start[2]+=.30
    if task=="motion":
        start=[-1332.5,31,731.5]
    cmds = ["/gamerule sendCommandFeedback false", "/difficulty peaceful",
            "/replaceitem entity @s hotbar.3 minecraft:ender_eye 12"]
    legs = []
    dimension="minecraft:overworld"
    route_frame=[]
    anchor=None
    c04=route["C04_experimental"]
    if mode=="normal":
        cmds[1]="/difficulty normal"
    angles=None
    if task in ("pearl","chain"):
        angles=next(row[:2] for row in route["pearl_model"]["R3"]["independent_tests"]
                    if row[0]==(0 if mode=="control" else -.5) and row[2]==0)
        start=route["pearl_model"]["origin_feet"]
        dimension="minecraft:the_nether"
        cmds=cmds[:2]+["/replaceitem entity @s hotbar.0 minecraft:ender_pearl 1",
                      "/gamemode spectator @s",
                      "/execute in minecraft:the_nether run tp @s -164.5 82 62.5",
                      "/setblock -165 81 62 minecraft:cobblestone keep"]
    if task=="chain":
        option=route["return_portal_options"][mode]
        route_frame=option["frame"]
        anchor=option["anchor_directions_center"][0]
        items=[("hotbar.5","ender_pearl",13),("hotbar.2","blaze_powder",12),
               ("hotbar.6","obsidian",10),("hotbar.0","flint_and_steel",1),("hotbar.7","cobblestone",32)]
        if case=="surplus":
            items=[("hotbar.8","ender_pearl",3),("inventory.1","ender_pearl",11),
                   ("inventory.3","blaze_powder",7),("hotbar.4","blaze_powder",5),
                   ("hotbar.7","obsidian",5),("inventory.6","obsidian",5),("inventory.8","flint_and_steel",1),
                   ("hotbar.1","cobblestone",2),("hotbar.2","cobblestone",30),("hotbar.0","bread",5)]
        cmds[2:3]=[f"/replaceitem entity @s {slot} minecraft:{name} {n}" for slot,name,n in items]
        if case=="low-normal":
            cmds[1]="/difficulty normal"
    if task in ("bridge","combat","barter"):
        start=[180.5,101, -144.5]
        cmds=cmds[:2]+["/setblock 180 100 -145 minecraft:stone keep"]
        if task=="bridge":
            cmds.append("/replaceitem entity @s hotbar.4 minecraft:cobblestone 1")
            cmds.append("/replaceitem entity @s hotbar.7 minecraft:cobblestone 6")
        else:
            cmds.extend(["/difficulty normal","/gamerule doMobSpawning false",
                         "/fill 179 100 -147 184 100 -143 minecraft:stone",
                         "/fill 179 104 -147 184 104 -143 minecraft:stone",
                         "/setblock 181 101 -145 minecraft:stone",
                         "/setblock 183 101 -145 minecraft:stone",
                         "/setblock 182 101 -144 minecraft:stone",
                         "/setblock 182 101 -146 minecraft:stone"])
            if task=="barter":
                cmds.extend(["/replaceitem entity @s armor.feet minecraft:golden_boots 1",
                             "/replaceitem entity @s hotbar.8 minecraft:gold_ingot 5",
                             '/summon minecraft:piglin 182.5 101 -144.5 {IsImmuneToZombification:1b,PersistenceRequired:1b,IsBaby:0b}'])
            else:
                cmds.extend(["/replaceitem entity @s inventory.6 minecraft:iron_axe 1",
                             '/summon minecraft:zombie 182.5 101 -144.5 {PersistenceRequired:1b,IsBaby:0b}'])
    if task=="cast":
        # Prioritize the two sources most exposed to the southward spill.
        order=[3,4,0,1,2] if mode=="five" else [0,1,2,3,4]
        c04=dict(c04,lava_sources=[c04["lava_sources"][i] for i in order],sourceOrder=order)
        start=c04["feet"]
        anchor=route["nether_gate"]["direction0_anchor"]
        cmds=cmds[:2]+["/replaceitem entity @s hotbar.7 minecraft:water_bucket 1",
                      "/replaceitem entity @s hotbar.8 minecraft:iron_pickaxe 1",
                      "/replaceitem entity @s hotbar.3 minecraft:fire_charge 4",
                      "/replaceitem entity @s hotbar.5 minecraft:obsidian 1",
                      "/replaceitem entity @s hotbar.6 minecraft:obsidian 4",
                      "/gamemode spectator @s", "/tp @s "+" ".join(map(str,start))]
        for pos in [*c04["platform"],c04["south_support"],*c04["dams"]]:
            cmds.append("/setblock "+" ".join(map(str,pos))+" minecraft:cobblestone keep")
        legs=[("jump",[167.5,51,-318.49]), ("walk", route["nether_gate"]["from"])]
    if task in ("approach","return","chain"):
        if side=="west":
            if task!="chain": start=[-1335.5,31,731.55]
            if task!="chain": cmds.append("/replaceitem entity @s hotbar.7 minecraft:cobblestone 17")
            legs=[("walk",[-1327.55,31,731.5]), ("jump",[-1326.5,32,731.5]),
                  ("pillar",[-1326.5,33,731.5]), ("jump",frame["feet"])]
        else:
            start=[-1325.5,31,724.5]
            legs=[("walk",[-1325.5,34,730.54]), ("walk",[-1324.5,34,730.54]),("walk",frame["feet"])]
    if task=="return":
        option=route["return_portal_options"][mode]
        start=option["target"]
        route_frame=option["frame"]
        anchor=option["anchor_directions_center"][0]
        if mode=="B":
            if case=="B-craft":
                cmds[2:]=["/replaceitem entity @s hotbar.8 minecraft:ender_pearl 6",
                          "/replaceitem entity @s inventory.3 minecraft:ender_pearl 5",
                          "/replaceitem entity @s hotbar.4 minecraft:blaze_powder 14"]
            box=route["B_chest"]
            def walk(x,z,y=37):
                return ("walk",[x+.5,y,z+.5])
            # Use the turns of return path 1. The active portal blocks and both posts stay off this path.
            path=box["return_paths"][0]
            turns=[curr for prev,curr,nxt in zip(path,path[1:],path[2:])
                   if any(curr[i]*2!=prev[i]+nxt[i] for i in (0,2))]
            legs=[walk(-1313,701),("door",box["door"]),("walk",box["feet"]),("loot",box["aim"]),
                  *[walk(x,z) for x,y,z in turns[:-1]],
                  # The open south door still occupies the west 3/16 of its cell.
                  ("walk",[-1316.405,37,706.5]),("door",[-1317,37,707]),
                  ("walk",[-1316.405,37,709.5]),walk(-1320,709),walk(-1320,712),walk(-1325,712),
                  walk(-1325,724,31),walk(-1326,724,31),*legs]
        dimension="minecraft:the_nether"
        cmds.extend(["/replaceitem entity @s hotbar.2 minecraft:flint_and_steel 1",
                     "/gamemode spectator @s",
                     "/execute in minecraft:the_nether run tp @s "+" ".join(map(str,start))])
        for pos in route_frame:
            cmds.append("/execute in minecraft:the_nether run setblock "+" ".join(map(str,pos))+" minecraft:obsidian keep")
    skills={"chain":["pearl","build","travel","approach","craft","fill"],
            "cast":["cast","approach","travel"],"approach":["approach","fill"],
            "return":["travel","approach","fill"]}.get(task,[task])
    if case=="B-craft":
        legs.insert(4,("craft",box["feet"]))
        skills=["travel","loot","craft","continue","fill"]
    if mode=="resume":
        skills=["fill","fill"]
    if mode=="split":
        cmds[2:]=["/replaceitem entity @s hotbar.6 minecraft:ender_eye 4",
                  "/replaceitem entity @s inventory.7 minecraft:ender_eye 11"]
    if mode in ("hit","hit-row"):
        cmds[1]="/difficulty normal"
        cmds.extend(["/tp @s "+" ".join(map(str,start)), "/setblock -1325 33 729 minecraft:air",
                     '/summon minecraft:arrow -1326.5 35 728.5 {Motion:[0.0d,0.0d,0.105d],NoGravity:1b,damage:5.0d}' if mode=="hit-row" else
                     '/summon minecraft:arrow -1321.5 35 733.5 {Motion:[-0.105d,0.0d,0.0d],NoGravity:1b,damage:5.0d}'])
    cmds.extend(["/tp @s " + " ".join(map(str,start)) + " 43 10", "/gamemode survival @s"])
    return dict(world="R3Lab", task=task, side=side, mode=mode, dimension=dimension,
                throwAngles=angles, routeFrame=route_frame, expectedAnchor=anchor, skills=skills, lootEnd=next((i for i,(op,_) in enumerate(legs) if op=="craft"),0),
                construction=gate_steps(mode,option) if task=="chain" else [],
                gateFeet=option["target"] if task in ("chain","return") else None,
                chest=route["B_chest"]["chest"],
                cast=c04 if task=="cast" else None,
                initialEyes=15 if mode=="split" else 0 if task in ("chain","cast","bridge","combat","barter","pearl") or case=="B-craft" else 12,
                initialPearls=(14 if case=="surplus" else 13) if task=="chain" else 11 if case=="B-craft" else 1 if task=="pearl" else 0,
                gate_center=route["gate_center"], feet=frame["feet"], sequence=sequence,
                legs=[dict(op=k,point=v) for k,v in legs],
                start=start, prepare=cmds, settleTicks=5 if mode in ("hit","hit-row") else 30, confirmTicks=confirm, maxTicks=2000 if task=="chain" else 1200 if task in ("return","cast") else 480)


def command(folder, libs):
    instance = folder / "instance"
    libs = [folder/MOD.name if lib==MOD else lib for lib in libs]
    return [tool("java"), "-Xms512m", "-Xmx2600m", "-XX:ActiveProcessorCount=6", "-Dfile.encoding=UTF-8",
            "-Duser.language=en", "-Duser.country=US", "-Dfabric.development=true",
            f"-Dfabric.gameJarPath={NAMED}", f"-Djava.library.path={NATIVES}",
            f"-Dorg.lwjgl.librarypath={NATIVES}", f"-Dr3.dir={folder}",
            "-cp", classpath(libs), "net.fabricmc.loader.impl.launch.knot.KnotClient",
            "--gameDir", str(instance), "--assetsDir", str(MC / "assets"), "--assetIndex", "1.16",
            "--username", "R3Local", "--accessToken", "0", "--version", "1.16.1", "--versionType", "release",
            "--width", "960", "--height", "540"]


def window_f8(proc,folder):
    """Test only the foreground GLFW window belonging to this new child, never global input."""
    import ctypes
    from ctypes import wintypes as wt
    win=ctypes.WinDLL("user32",use_last_error=True)
    win.GetForegroundWindow.restype=wt.HWND
    win.GetWindowThreadProcessId.argtypes=[wt.HWND,ctypes.POINTER(wt.DWORD)]
    win.GetClassNameW.argtypes=[wt.HWND,wt.LPWSTR,ctypes.c_int]
    win.PostMessageW.argtypes=[wt.HWND,wt.UINT,wt.WPARAM,wt.LPARAM]
    window=win.GetForegroundWindow()
    name=ctypes.create_unicode_buffer(128)
    def ours():
        pid=wt.DWORD()
        win.GetWindowThreadProcessId(window,ctypes.byref(pid))
        win.GetClassNameW(window,name,len(name))
        return (proc.poll() is None and window==win.GetForegroundWindow() and pid.value==proc.pid
                and name.value=="GLFW30")
    if not ours():
        return
    down=win.PostMessageW(window,0x100,0x77,0x420001)
    time.sleep(.17)
    up=win.PostMessageW(window,0x101,0x77,0xC0420001) if ours() else 0
    write(folder/"f8.json",dict(pid=proc.pid,windowClass=name.value,posted=bool(down),released=bool(up),
                               trigger="after fifth confirm",key="F8",method="WM_KEYDOWN"))


def launch(folder, libs, case):
    with (folder / "client.log").open("wb") as log:
        proc = subprocess.Popen(command(folder,libs), cwd=folder/"instance", stdout=log, stderr=subprocess.STDOUT)
        try:
            if case in ("stop","west-stop","west-f8"):
                until=time.monotonic()+105
                logpath=folder/"events.jsonl"
                while proc.poll() is None and time.monotonic()<until:
                    marker=b'"down":true' if case=="stop" else b'"event":"confirm","tick"'
                    if logpath.is_file() and logpath.read_bytes().count(marker)>=(1 if case=="stop" else 5):
                        if case=="west-f8":
                            window_f8(proc,folder)
                            break
                        if case=="stop": time.sleep(.32)
                        (folder/"STOP").touch()
                        break
                    time.sleep(.04)
            return proc.wait(timeout=155)
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            (folder / "STOP").touch()
            try:
                proc.wait(timeout=12)
            except subprocess.TimeoutExpired:
                proc.terminate()
                proc.wait(timeout=12)
            raise


def run(case, libs, confirm=20, series="dev"):
    require(sha(ROUTE) == ROUTE_HASH, "Original R3 JSON changed")
    route = json.loads(ROUTE.read_bytes())
    require(route["seed"] == 1764513580 and route["edition"] == "Java 1.16.1", "Wrong R3 route")
    plan = plan_for(case, route, confirm)
    folder = LAB15 / (datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f-") + case)
    folder.mkdir(parents=True)
    print("RUN", folder, flush=True)
    meta = dict(case=case, series=series, seed=str(route["seed"]), edition=route["edition"], loader="0.16.14",
                java=subprocess.check_output([tool("java"), "-version"],stderr=subprocess.STDOUT,
                                             text=True,errors="replace").splitlines()[0],
                python=sys.version.split()[0], instance="instance/saves/R3Lab",
                mappings="1.16.1+build.21", routeSHA256=sha(ROUTE), modSHA256=sha(MOD),
                depsSHA256=sha(LOCK), rules="fixture commands then local survival, client input only",
                videoSource="GLFW game window GL_BACK, 20fps timeline, silent",
                started=datetime.datetime.now().astimezone().isoformat(), accepted=False)
    write(folder/"run.json", meta)
    write(folder/"plan.json", plan)
    shutil.copyfile(ROUTE, folder/ROUTE.name)
    shutil.copyfile(MOD, folder/MOD.name)
    try:
        copy_fixture(folder)
        meta["exitCode"] = launch(folder,libs,case)
        result = folder / "result.json"
        if result.exists():
            meta["result"] = json.loads(result.read_bytes())
        else:
            meta["result"] = {"success":False,"reason":"client_exit_without_result"}
            print((folder / "client.log").read_text("utf8",errors="replace")[-2300:])
        if (folder/"frames.csv").is_file():
            from video import encode
            meta["video"] = encode(folder)
        result=meta["result"]
        expected=EXPECTED_STOP.get(case)
        passed=(result["reason"]==expected and not result["success"] and result["released"]) if expected else result["success"]
        if passed:
            from audit import audit
            meta["audit"]=audit(folder)
            write(folder/"audit.json",meta["audit"])
        meta["accepted"] = bool(meta["exitCode"] == 0 and passed
                                and meta.get("video",{}).get("verified"))
    except Exception as error:
        meta["error"] = str(error) or type(error).__name__
        traceback.print_exc()
    finally:
        if not (folder/"audit.json").exists():
            write(folder/"audit.json",dict(passed=False,issue=meta.get("error") or meta.get("result",{}).get("reason","launch")))
        meta["finished"] = datetime.datetime.now().astimezone().isoformat()
        write(folder/"run.json", meta)
        meta["surveyFilesVerified"] = len(verify())
        write(folder/"run.json", meta)
    print(case, meta.get("result"), "verified", meta["accepted"], flush=True)
    return meta["accepted"]


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("cases", nargs="+", choices=list(CASES))
    cli.add_argument("--confirm",type=int,choices=range(1,61),default=20,metavar="1..60")
    args = cli.parse_args()
    from video import ensure_ffmpeg
    ensure_ffmpeg()
    libs = build()
    for case in args.cases:
        if not run(case,libs,args.confirm):
            sys.exit(1)
