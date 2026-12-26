"""Independent readback of route B. Run only after the client's final save."""
import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

from return_route import ROOT, WEST, fixture, compare, lines, write, OUT
sys.path.insert(0, str(ROOT/"tools/survey"))
import source
sys.path.insert(0, str(ROOT/"src/runner"))
from video import decode, ensure_ffmpeg
from build import sha


def at(states, pred):
    return next((s["t"] for s in states if pred(s)), None)


def inventory(s):
    result = Counter()
    for slot, name, n, damage in s["inventory"]:
        result[name] += n
    return result


def audit(folder):
    tape = json.loads(next(p for p in (folder/"C37.json",folder/"low.json",folder/"trade.json",
                                       folder/"natural.json") if p.exists()).read_bytes())
    plan = fixture(tape["setup"]=="C37")
    save = folder/"instance/saves/R3Lab"
    player = source.nbt(save/"level.dat")["Data"]["Player"]
    inv = Counter()
    for st in player.get("Inventory", []):
        inv[st["id"].split(":")[-1]] += st["Count"]
    states = lines(folder/"states.jsonl")
    inputs = lines(folder/"inputs.jsonl")
    result = json.loads((folder/"result.json").read_bytes())
    clock = states+[result["state"]]
    issue = []
    meta = dict(run=folder.name, setup=tape["setup"], label="development", errors=issue)
    def check(pred, name):
        if not pred:
            issue.append(name)
    expected = {row["t"]:row for row in tape["commands"]}
    check(result["reason"]=="stop", "stop")
    check(len(inputs)==len(states)==tape["length"], "length")
    check(all(row==expected.get(i,dict(t=i)) for i,row in enumerate(inputs)), "fixed_inputs")
    check(all(s["t"]==i and s["serverTick"]==clock[0]["serverTick"]+i and
              s["serverTime"]==clock[0]["serverTime"]+i for i,s in enumerate(clock)), "clock")
    check(all(s["mode"]=="SURVIVAL" and s["difficulty"]=="PEACEFUL" for s in clock),"survival_peaceful")
    marks = {r["name"]:r["t"] for r in tape["sections"]}
    meta.update(ticks=len(states), sections=tape["sections"], initial=states[0]["inventory"],
                savedInventory=inv, savedDim=player["Dimension"],serverStart=states[0]["serverTime"])
    if tape["setup"]=="trade":
        handoff=json.loads((folder/"handoff.json").read_bytes())
        original=handoff["before"]
        commands=[e["command"] for e in lines(folder/"events.jsonl") if e["event"]=="fixture_only"]
        check(commands==handoff["commands"]==["/give @s minecraft:ender_pearl 13",
              "/give @s minecraft:blaze_powder 12"],"supply_commands")
        check(original["feet"]==states[0]["feet"] and original["dimension"]==states[0]["dimension"] and
              sorted(original["inventory"]+[[4,"ender_pearl",13,0],[9,"blaze_powder",12,0]])==states[0]["inventory"],
              "handoff_preservation")
        check(inv["fire_charge"]==2 and not inv["netherrack"] and not inv["cobblestone"],"trade_spending")
        meta.update(supply=commands,fromCheckpointT=original["t"],handoffFeet=original["feet"])
    natural=tape["setup"]=="natural"
    origin=ROOT/"game/1.16.1/saves/Survey"
    if natural:
        cp=Path(json.loads((folder/"run.json").read_bytes())["checkpoint"])
        origin=cp/"world"
        checkpoint=json.loads((cp/"checkpoint.json").read_bytes())["state"]
        handoff=json.loads((folder/"development-handoff.json").read_bytes())
        original=handoff["before"]
        commands=handoff["commands"]
        check(commands==["give @s minecraft:ender_pearl 13","give @s minecraft:blaze_powder 12",
              "give @s minecraft:obsidian 3"],"supply_commands")
        check(handoff["t"]==5 and states[0]["inventory"]==checkpoint["inventory"]
              and states[0]["feet"]==checkpoint["feet"] and checkpoint["t"]==10038,"natural_initial")
        start=states[marks["arrange"]]
        check(inventory(original)["obsidian"]==2 and inventory(start)==inventory(original)+Counter(
              {"obsidian":3,"ender_pearl":13,"blaze_powder":12}) and
              original["dimension"]==start["dimension"] and original["feet"]==start["feet"],"handoff_preservation")
        check(inv["gold_block"]==3 and sum(v for k,v in inv.items() if k.endswith("_bed"))==4 and
              inv["netherrack"]==inventory(original)["netherrack"]-8 and
              inv["cobblestone"]==inventory(original)["cobblestone"]-1,"natural_spending")
        meta.update(supply=commands,handoffT=handoff["t"],handoffFeet=original["feet"],
                    fromCheckpointT=checkpoint["t"],fromCheckpointServerTime=checkpoint["serverTime"])
    if tape["setup"] in ("C37","trade","natural"):
        first = at(states,lambda s: s["screen"]=="GenericContainerScreen")
        check(first is not None and inventory(states[first])["obsidian"]==5,"C37_open")
        peak = max([sum(n for slot,name,n,_ in s["slots"] if slot<54 and name=="obsidian")
                    for s in states if s["screen"]=="GenericContainerScreen"],default=0)
        check(peak==5,"C37_obsidian")
        check(source.name(-1,-165,82,59,save)=="air","west_chest")
        east=source.tile(-1,-164,82,59,save).get("Items",[])
        check(not east or natural and not any(v["id"]=="minecraft:obsidian" for v in east),"east_loot")
        meta["eastChestRemainingStacks"]=len(east)
        check(all(source.name(-1,-165,y,z,save)=="air" for y,z in [(82,60),(83,60),(82,61)]),"clear_path")
        pad = "netherrack" if tape["setup"]=="trade" or natural else "cobblestone"
        check(source.name(-1,-165,81,62,save)==pad and
              source.name(-1,-165,81,62,origin)=="air","new_pad")
        meta.update(chestT=first,padT=at(states, lambda s: inventory(s)[pad]==inventory(states[0])[pad]-1))
    throw = marks["throw"]+5
    if len(states)>throw:
        shot = states[throw]
        meta.update(throwT=throw,throwFeet=shot["feet"], throwInventory=shot["inventory"])
        check(shot["yaw"]==-0.5 and shot["pitch"]==45.5 and shot["ground"] and
              inventory(shot)["obsidian"]==10 and inventory(shot)["ender_pearl"]==13 and
              shot["hand"]=="ender_pearl", "throw")
    land = at(states,lambda s: s["dimension"]=="minecraft:the_nether" and s["feet"][2]>85 and
              s["ground"] and s["feet"][1] in (42,43) and s["velocity"][1]<0)
    check(land is not None,"missing_landing")
    if land is not None:
        meta.update(landT=land,landFeet=states[land]["feet"])
    if len(states)>marks["gate"]:
        meta.update(alignedFeet=states[marks["gate"]]["feet"])
    if (folder/"return-abort.json").is_file():
        # An early cut may not even have the stronghold region loaded yet.
        abort=json.loads((folder/"return-abort.json").read_bytes())
        if len(states)>=marks["west"]+WEST["length"]:
            comparison=compare(folder,marks["west"])
            meta.update(firstDeviation=comparison["firstDeviation"],westFields=comparison["firstPerField"],
                        failedGuards=[g["t"] for g in comparison["guards"] if not g["ok"]])
        ensure_ffmpeg()
        video=decode(folder/"window.mp4")
        video.update(sha256=sha(folder/"window.mp4"))
        check(video["decoded"]==len(clock),"recording")
        meta.update(passed=False, reason=abort["reason"], stoppedAt=abort["state"]["t"],
                    stopFeet=abort["state"]["feet"],video=video,commandSHA=sha(folder/(tape["setup"]+".json")),
                    modSHA=sha(folder/"r3-client-dev.jar"))
        write(folder/"return-audit.json",meta)
        return meta
    built = [source.name(-1,*pos,save) for pos in plan["routeFrame"]]
    baseline=[source.name(-1,*pos,origin) for pos in plan["routeFrame"]]
    check(all(block in ("air","cave_air") or natural and block=="basalt" for block in baseline),"no_existing_gate")
    if natural:
        check(baseline.count("basalt")==2,"natural_basalt")
        cuts=[]
        for y in [44,43]:
            pos=[-165,y,90]
            hit=at(states,lambda s:s["hit"].get("pos")==pos and s["hit"].get("block")=="basalt"
                   and s["hand"]=="iron_pickaxe" and "key.attack" in s["held"])
            check(hit is not None,"mine_basalt_"+str(y))
            cuts.append(dict(pos=pos,attackObserved=hit))
        meta["basalt"]=cuts
    support = "netherrack" if tape["setup"]=="trade" or natural else "cobblestone"
    n_support=sum(source.name(-1,*step["point"],save)==support for step in plan["construction"]
                  if step["op"] in ("pillar","support"))
    check(n_support==7,"supports")
    check(source.name(0,-1327,32,731,save)=="cobblestone","west_pillar")
    portals = sum(source.name(-1,x,y,90,save)=="nether_portal" for x in (-167,-166) for y in (43,44,45))
    exit_portals = sum(source.name(0,-1336,y,z,save)=="nether_portal" for y in (31,32,33) for z in (731,732))
    check(built.count("obsidian")==10 and portals==exit_portals==6,"gate")
    frames = [source.blk(0,*t["frame"],save) for t in plan["sequence"]]
    eyes = sum(b["Name"]=="minecraft:end_portal_frame" and b["Properties"]["eye"]=="true" for b in frames)
    x,y,z = plan["gate_center"]
    end_blocks = sum(source.name(0,x+i,y,z+j,save)=="end_portal" for i in (-1,0,1) for j in (-1,0,1))
    check(eyes==12 and end_blocks==9,"saved_ring")
    compare_data = compare(folder,marks["west"])
    check(compare_data["measuredTicks"]==WEST["length"] and compare_data["firstDeviation"] is None,
          "west_reference")
    check(len(compare_data["guards"])==len(WEST["guards"]) and all(g["ok"] for g in compare_data["guards"]),"west_guards")
    check(clock[-1]["dimension"]==player["Dimension"]=="minecraft:the_end" and player["Health"]>0, "the_end")
    check(inv==inventory(clock[-1]),"exit_inventory")
    check(all(inv[k]==0 for k in ("ender_eye","blaze_powder","ender_pearl","obsidian")), "spending")
    start = marks["west"]
    check(interval_inputs(inputs, start, 170)==WEST["commands"], "west_input_identity")
    if natural and any(["tap","key.swapOffhand"] in row.get("ops",[]) for row in tape["commands"]):
        meta["clearedBeforeWest"] = [r for r in states[start-4]["inventory"] if r[0] == 8]
        check(not any(r[0]==8 for r in states[start]["inventory"]) and
              all([40,*r[1:]] in states[start]["inventory"] for r in meta["clearedBeforeWest"]),
              "west_hotbar_clear")
    ensure_ffmpeg()
    video = decode(folder/"window.mp4")
    video.update(sha256=sha(folder/"window.mp4"))
    with (folder/"frames.csv").open(encoding="ascii") as file:
        index = list(csv.DictReader(file))
    check(video["decoded"]==len(clock)==len(index) and video["distinct"]>10 and
          all(int(row["frame"])==int(row["tick"])==i and int(row["ms"])==50*i
              for i,row in enumerate(index)), "recording")
    meta.update(video=video, commandSHA=sha(folder/(tape["setup"]+".json")),
                modSHA=sha(folder/"r3-client-dev.jar"))
    meta.update(frame=built.count("obsidian"),supports=n_support,netherPortal=portals,overworldPortal=exit_portals,
                overworldT=at(states,lambda s: s["dimension"]=="minecraft:overworld"),
                craftedT=at(states,lambda s: s["eyes"]==12),
                activeT=at(states,lambda s: s["portal"]==9 and s["mask"]==4095),
                endT=at(clock,lambda s: s["dimension"]=="minecraft:the_end"),
                savedEyes=eyes,savedPortal=end_blocks,firstDeviation=compare_data["firstDeviation"],
                westFields=compare_data["firstPerField"],passed=not issue)
    write(folder/"return-audit.json",meta)
    return meta


def interval_inputs(inputs, start, length):
    return [dict(row,t=row["t"]-start) for row in inputs[start:start+length] if len(row)>1]


def series(folders, name):
    first = None
    reports = []
    for folder in folders:
        states = lines(folder/"states.jsonl")
        if not states:
            reports.append(dict(run=folder.name,passed=False,reason="no measured tick"))
            continue
        if first is None:
            first = states
        keys = ("serverTime","ground","velocity","feet","inventory","entities","health","portal")
        drift = {key:next((i for i,(a,b) in enumerate(zip(first,states)) if a[key]!=b[key]),None)
                 for key in keys}
        report = audit(folder)
        report["firstDifferenceFromRound1"]=drift
        print(folder.name, report["passed"],report["errors"],report["landFeet"] if "landFeet" in report else None)
        reports.append(report)
    write(OUT/name,reports)


if __name__=="__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("folders",nargs="+",type=Path)
    cli.add_argument("--series",choices=["trade-repeats.json","repeats.json","natural-repeats.json",
                                        "natural-aligned-repeats.json"])
    args=cli.parse_args()
    if args.series:
        series(args.folders,args.series)
    else:
        for folder in args.folders:
            print(audit(folder))
