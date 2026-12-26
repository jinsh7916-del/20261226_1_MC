"""Compile the independent B development tape. Inputs alone go to the desk."""
import argparse
import hashlib
import json
import math
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "tas/return"
OUT.mkdir(exist_ok=True, parents=True)
TABLE = json.loads((ROOT / "TABLE/MC-R3-Step1-TAS.json").read_bytes())
WEST = TABLE["clips"]["west"]
DEMO = ROOT / WEST["source"]


def write(path, data):
    value = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if path.exists() and path.read_text(encoding="utf8")==value:
        return
    path.write_text(value, encoding="utf8")


def lines(path):
    return [json.loads(row) for row in path.read_bytes().splitlines()]


def section(length, *rows):
    changes = {}
    for t, look, *keys in rows:
        assert 0 <= t < length
        row = changes.setdefault(t, {"t": t})
        if look is not None:
            row["look"] = list(look)
        for key in keys:
            op = key if isinstance(key, list) else (
                ["hold", "key."+key[1:], key[0] == "+"] if key[0] in "+-" else ["tap", "key."+key])
            row.setdefault("ops", []).append(op)
    return dict(length=length, commands=[changes[t] for t in sorted(changes)])


def concat(*sections):
    rows = []
    start = 0
    for data in sections:
        rows.extend(dict(row, t=row["t"] + start) for row in data["commands"])
        start += data["length"]
    return dict(length=start, commands=rows)


def interval(data, start, end):
    assert 0 <= start <= end <= data["length"]
    return dict(length=end-start, commands=[dict(row, t=row["t"]-start)
                for row in data["commands"] if start <= row["t"] < end])


def legacy_inputs(start, end):
    """Recover missing absolute view changes from consecutive pre-input rows."""
    for name, digest in WEST["source_sha256"].items():
        if hashlib.sha256((DEMO/name).read_bytes()).hexdigest() != digest:
            raise ValueError("Historical evidence changed " + name)
    frames = {s["tick"]: s for s in lines(DEMO/"states.jsonl")}
    events = lines(DEMO/"events.jsonl")
    rows = []
    for t in range(start, end):
        now = [frames[t][k] for k in ("yaw", "pitch")]
        nxt = [frames[t+1][k] for k in ("yaw", "pitch")]
        keys = []
        for e in events:
            if e["tick"] == t:
                if e["event"] == "tap":
                    keys.append(["tap", e["key"]])
                elif e["event"] == "key":
                    keys.append(["hold", e["key"], e["down"]])
        if keys or now != nxt:
            rows.append((t-start, nxt if now != nxt else None, *keys))
    return section(end-start, *rows)


def fixture(c37):
    """Never edit a live world. Only this isolated copy gets the development handoff."""
    plan = json.loads((DEMO/"plan.json").read_bytes())
    if c37:
        plan["start"] = [-164.5, 82, 58.5]
        plan["settleTicks"] = 2
        plan["prepare"] = [
            "/gamerule sendCommandFeedback false", "/difficulty peaceful",
            "/replaceitem entity @s hotbar.0 minecraft:flint_and_steel 1",
            "/replaceitem entity @s hotbar.1 minecraft:iron_pickaxe 1",
            "/replaceitem entity @s hotbar.2 minecraft:blaze_powder 12",
            "/replaceitem entity @s hotbar.3 minecraft:stone_axe 1",
            "/replaceitem entity @s hotbar.5 minecraft:ender_pearl 13",
            "/replaceitem entity @s hotbar.6 minecraft:obsidian 5",
            "/replaceitem entity @s hotbar.7 minecraft:cobblestone 9",
            "/gamemode spectator @s",
            "/execute in minecraft:the_nether run tp @s -164.5 82 58.5",
            "/tp @s -164.5 82 58.5 0 50", "/gamemode survival @s",
        ]
    return plan


def loot_and_clear():
    # Inventory clicks use the active double chest. Reserve hotbar 9 for the eyes.
    loot = [["click_slot", i, 0, "QUICK_MOVE"] for i in range(54)]
    return section(139,
        (0, (0, 50)), (2, None, "use"), (7, None, *loot), (11, None, ["close_screen"]),
        (14, (0, 50), "hotbar.4"), (16, None, "+attack"), (37, None, "-attack"),
        (38, (0, 4), "hotbar.2"), (40, None, "+attack"), (52, None, "-attack"),
        (53, (0, 32)), (55, None, "+attack"), (68, None, "-attack", "+forward"),
        # A Piglin pushed us in take 233701. Use the existing corner to align
        # both horizontal axes before removing the final obstruction at z=61.
        (79, (-90, 20)), (83, (0, 72), "-forward"),
        (85, None, "+attack"), (101, None, "-attack"),
        (102, (90, 20), "+forward"), (103, (0, 20)),
        (108, None, "-forward", "hotbar.8"),
        (115, (31.4, 65.6)), (117, None, "use"),
        (121, (0, 25), "+forward"), (123, None, "+sneak"),
        (125, None, "-forward", "-sneak"),
        (129, None, "inventory"), (132, None, ["click_slot", 26, 8, "SWAP"]),
        (136, None, ["close_screen"]))


def converge():
    # Both observed heights use the very same inputs. Hit basalt x=-163 then
    # step west into the z=91 wall's span. Jump and use only three airborne
    # forward ticks, so the higher landings do not vault the southern wall.
    return section(52,
        (0, (-90, 18), "+forward"),
        (12, (89.96429443359375, 18)), (13, (89.73907470703125, 18)),
        (14, (89.84893798828125, 18)), (15, (89.77203369140625, 18)),
        (16, None, "-forward"),
        (24, (0, 18), "+jump"), (25, None, "-jump", "+forward"),
        (28, None, "-forward"), (36, None, "+forward"),
        (43, (142.62, 18)), (44, (99.712, 18)), (45, None, "-forward"))


def compact_gate():
    # Group only standing placements. Preserve all velocity-sensitive transitions.
    data = legacy_inputs(244,409)
    by_t = {row["t"]:row for row in data["commands"]}
    def standing(*taps):
        rows = []
        for i,t in enumerate(taps):
            rows.append((3*i, by_t[t-1]["look"], *by_t.get(t-2,{}).get("ops",[])))
            rows.append((3*i+1,None,*by_t[t]["ops"]))
        return section(len(taps)*3,*rows)
    return concat(interval(data,0,18), standing(20,26), interval(data,30,42),
                  standing(43,49,55,61,66,71,76), interval(data,80,103),
                  standing(105,110,116,122,127), interval(data,131,165))


def compile_route(c37=False):
    stages = {}
    if c37:
        stages["c37"] = loot_and_clear()
    stages["throw"] = concat(legacy_inputs(183,189), section(42 if c37 else 48))
    stages["align"] = converge()
    stages["gate"] = compact_gate() if c37 else legacy_inputs(244,409)
    stages["cross"] = section(88 if c37 else 100)
    stages["west"] = dict(length=WEST["length"], commands=WEST["commands"])
    stages["enter"] = section(32 if c37 else 42, (0, (-88, 34), "+jump", "+forward"),
                              (1, None, "-jump"), (6, None, "-forward"))
    sections = []
    t = 0
    for name, stage in stages.items():
        sections.append(dict(name=name, t=t, length=stage["length"]))
        t += stage["length"]
    return dict(mode="A", source=WEST["source"], setup="C37" if c37 else "low",
                sections=sections, **concat(*stages.values()))


def compare(folder, offset):
    states = {s["t"]: s for s in lines(folder/"states.jsonl")}
    fields = TABLE["semantics"]["reference_pre_fields"]
    first = {}
    maximum = {}
    deviations = []
    for row in WEST["reference_pre"]:
        t = row[0]
        s = states.get(offset+t)
        if not s:
            break
        actual = [t, *s["feet"], *s["velocity"], int(s["ground"]), s["yaw"], s["pitch"],
                  s["selected"], s["screen"], s["eyes"], s["mask"], s["portal"]]
        diff = {}
        for i, (name, a, b) in enumerate(zip(fields, row, actual)):
            err = abs(b-a) if isinstance(a, (float,int)) else int(a != b)
            if i == 8:
                err = abs((b-a+180)%360-180)
            maximum[name] = max(maximum.get(name, 0), err)
            if err > (1e-4 if i in (8,9) else 1e-8):
                first.setdefault(name, t)
                diff[name] = dict(expected=a, actual=b)
        if diff:
            deviations.append(dict(t=t, absolute=offset+t, difference=diff))
    checks = []
    for guard in WEST["guards"]:
        s = states.get(guard["t"] + offset)
        if not s:
            break
        if "slot" in guard:
            got = next((slot[1] for slot in s["slots"] if slot[0]==guard["slot"]), "air")
            ok = got==guard["item_before"] and s["screen"]==guard["screen"]
        else:
            got = s["hit"]
            ok = s["hand"]==guard["hand"] and all(got.get(k)==v for k,v in guard["ray_hit"].items())
        checks.append(dict(t=guard["t"], ok=ok, observed=got))
    last = states.get(offset+169,{})
    data = dict(source=WEST["source"],offset=offset,measuredTicks=sum(offset+i in states for i in range(170)),
        firstDeviation=deviations[0] if deviations else None,firstPerField=first,maximum=maximum,
        tolerances=dict(angles=1e-4,other=1e-8),finalFeet=last.get("feet"),finalMask=last.get("mask"),
        activePortal=last.get("portal"),guards=checks,deltas=deviations)
    write(folder/"west-compare.json", data)
    return data


def show(s):
    print(s["t"],s["dimension"],s["feet"],s["velocity"],s["hit"],s["hand"],s["inventory"],
          s["screen"],s["mask"],s["portal"],flush=True)


def play(folder, data):
    from desk import ask
    before = ask(folder)["t"]
    path = folder/"return-drafts"
    path.mkdir(exist_ok=True)
    write(path/f"{before:06d}.json",data)
    s = ask(folder,"play",**data)
    show(s)
    assert s["t"] == before+data["length"]
    return s


def start(c37=False,checkpoint=None):
    from desk import launch, ask
    label = "return-restore" if checkpoint else "return-c37" if c37 else "return-low"
    folder = launch(case="low",label=label,plan=fixture(c37),checkpoint=checkpoint)
    print(folder,flush=True)
    show(ask(folder))
    return folder


def checked_play(folder, tape):
    # Conditions can only stop a take. No retry, input replacement, or extra tick.
    from desk import ask
    state = ask(folder)
    for step in tape["sections"]:
        name = step["name"]
        if name=="throw" and (math.dist(state["feet"],[-164.5,82,62.5])>.04 or
                              not any(v[:3]==[6,"obsidian",10] for v in state["inventory"])):
            raise ValueError("throw pad or inventory mismatch")
        if name=="gate" and math.dist(state["feet"],[-164.497,43,90.498])>.02:
            raise ValueError("landing failed to converge")
        if name=="west" and (state["dimension"]!="minecraft:overworld" or
                            math.dist(state["feet"],[-1335.5,31,731.5554])>.01):
            raise ValueError("west handoff mismatch")
        if name=="enter" and (state["mask"]!=4095 or state["portal"]!=9):
            raise ValueError("not an active end portal")
        assert state["t"]==step["t"]
        state = play(folder, interval(tape,step["t"],step["t"]+step["length"]))
    return state


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--c37",action="store_true")
    parser.add_argument("--play",action="store_true")
    parser.add_argument("--checkpoint",type=Path)
    parser.add_argument("--save-start",action="store_true")
    args = parser.parse_args()
    tape = compile_route(args.c37)
    name = tape["setup"]+".json"
    write(OUT/name,tape)
    write(OUT/(tape["setup"]+"-plan.json"),fixture(args.c37))
    print(tape["sections"],flush=True)
    if args.play:
        from desk import ask, save
        folder = start(args.c37, args.checkpoint)
        write(folder/name,tape)
        try:
            if args.save_start:
                print("Checkpoint",save(folder,"start"),flush=True)
            last = checked_play(folder,tape)
            write(folder/"return-end.json",last)
            ask(folder,"save")
        except ValueError as exc:
            write(folder/"return-abort.json",dict(reason=str(exc),state=ask(folder)))
            raise
        finally:
            ask(folder,"stop")
            time.sleep(3)
        west = next(r["t"] for r in tape["sections"] if r["name"]=="west")
        result = compare(folder,west)
        print(result["firstDeviation"],result["finalMask"],result["activePortal"])
