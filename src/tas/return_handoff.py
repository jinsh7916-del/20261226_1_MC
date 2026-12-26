"""Replay B on a copy of the actual cast2 C37 checkpoint. No teleport, block or inventory replacement."""
import argparse
from pathlib import Path
from return_route import ROOT, OUT, compile_route, section, interval, concat, checked_play, write
from desk import launch, ask, read

CP = ROOT/"runs/tas-step1/20261223-233328-705783-cast2/checkpoints/trade"
GIVE = ["/give @s minecraft:ender_pearl 13","/give @s minecraft:blaze_powder 12"]


def compile_handoff():
    base = compile_route(True)
    parts = {s["name"]:interval(base,s["t"],s["t"]+s["length"]) for s in base["sections"]}
    # Fire charge in slot 0, iron pick in 1, powder in 2, cobble in 3, bucket
    # in 4, pearls in 5, merged obsidian in 6 and netherrack in 7. All clicks
    # use ordinary 2x2 survival inventory. Slot 8 is free for the eyes later.
    rearrange = section(12,
        (0,None,"inventory"),
        (3,None,["click_slot",44,1,"SWAP"],["click_slot",44,7,"SWAP"],
            ["click_slot",39,0,"SWAP"],["click_slot",9,2,"SWAP"]),
        (5,None,["click_slot",41,0,"PICKUP"],["click_slot",42,0,"PICKUP"]),
        (7,None,["click_slot",40,5,"SWAP"],["click_slot",44,4,"SWAP"]),
        (9,None,["close_screen"]))
    # 75 ticks for the west chest with a non-tool, against 19 with the axe.
    c37 = parts["c37"]
    c37 = concat(interval(c37,0,36),section(56),interval(c37,36,c37["length"]))
    for row in c37["commands"]:
        if row.get("ops")==[["click_slot",26,8,"SWAP"]]:
            row["ops"][0][1] = 19
        # Get out of the Piglin aisle immediately after the chest breaks.
        # In take 234152 the player started drifting west while mining.
        if row["t"]==93:
            row["ops"].append(["hold","key.forward",True])
        if row["t"]==108:
            row["ops"].append(["hold","key.forward",False])
        if row["t"]==109:
            row["look"]=[0,72]
    gate = parts["gate"]
    assert gate["length"]==129
    # Pad plus seven supports use the eight mined netherrack. Swap the final
    # piece of cobblestone into slot 7 before the actual TABLE pillar input.
    swap = section(8,(0,None,"inventory"),(3,None,["click_slot",39,7,"SWAP"]),
                   (6,None,["close_screen"]))
    stages = dict(rearrange=rearrange,**parts)
    stages["c37"] = c37
    # At z=89.370 in take 234033 the descent began 0.048 short of the lip.
    # One extra forward impulse on jump tick 5 keeps the same tape for both heights.
    stages["align"]["commands"].append(dict(t=29,ops=[["tap","key.forward"]]))
    stages["align"]["commands"].sort(key=lambda r:r["t"])
    stages["gate"] = concat(interval(gate,0,95),swap,interval(gate,95,gate["length"]))
    sections = []
    t=0
    for name,stage in stages.items():
        sections.append(dict(name=name,t=t,length=stage["length"]))
        t+=stage["length"]
    return dict(mode="A",setup="trade",source=base["source"],sections=sections,
                **concat(*stages.values()))


def handoff(cp,tape):
    folder=launch(label="return-trade",checkpoint=cp,handoff=GIVE)
    write(folder/"trade.json",tape)
    before=read(cp/"checkpoint.json")["state"]
    try:
        start=ask(folder)
        write(folder/"trade-start.json",start)
        expected=sorted(before["inventory"]+[[4,"ender_pearl",13,0],[9,"blaze_powder",12,0]])
        if start["inventory"]!=expected or start["dimension"]!=before["dimension"]:
            raise ValueError("trade inventory or dimension mismatch")
        last=checked_play(folder,tape)
        write(folder/"return-end.json",last)
    except ValueError as e:
        write(folder/"return-abort.json",dict(reason=str(e),state=ask(folder)))
        raise
    finally:
        try:
            ask(folder,"save")
        finally:
            ask(folder,"stop")
    from return_audit import audit
    report=audit(folder)
    if not report["passed"]:
        raise RuntimeError(report["errors"])
    print("Verified",folder,report["endT"])


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--play",action="store_true")
    cli.add_argument("--checkpoint",default=CP,type=Path)
    args=cli.parse_args()
    tape=compile_handoff()
    write(OUT/"trade.json",tape)
    print(tape["sections"],flush=True)
    if args.play:
        handoff(args.checkpoint,tape)
