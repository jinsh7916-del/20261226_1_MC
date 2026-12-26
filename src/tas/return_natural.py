"""B on the actual C37 reached from natural spawn. Dedicated encounter row only."""
import argparse
from desk import launch, ask, read, RUNS
from return_route import OUT, compile_route, checked_play, concat, section, interval, write

CP=RUNS/"20261223-233055-996345-spawn/checkpoints/C37"


def natural(aligned=False):
    base=compile_route(True)
    parts={s["name"]:interval(base,s["t"],s["t"]+s["length"]) for s in base["sections"]}
    supply=dict(length=11,commands=[dict(t=5,handoff="C37")])
    arrange=section(10,(0,None,"inventory"),(3,None,
        ["click_slot",38,0,"SWAP"],["click_slot",42,1,"SWAP"],
        ["click_slot",19,2,"SWAP"],["click_slot",18,5,"SWAP"],
        ["click_slot",30,6,"SWAP"],["click_slot",17,7,"SWAP"]),
        (7,None,["close_screen"]))
    stages=dict(supply=supply,arrange=arrange,**parts)
    c37=parts["c37"]
    c37["commands"]=[r for r in c37["commands"] if r["t"]<129]
    for row in c37["commands"]:
        if row["t"]==7:
            first=[0,14,22,28,32,27,33,1,13]
            row["ops"]=[["click_slot",i,0,"QUICK_MOVE"] for i in first+[i for i in range(54) if i not in first]]
        if row["t"]==37:
            row["ops"].append(["hold","key.forward",True])
        if row["t"]==52:
            row["ops"].append(["hold","key.forward",False])
        if row["t"]==53:
            row["look"]=[0,72]
        if aligned and row["t"]==53:
            # In 235335 a Piglin pushed the player against the surviving chest
            # half, whose collision face is inset by 1/16. Register there, then
            # take one diagonal step away before entering the one-block cut.
            row["ops"]=[["hold","key.left",True]]
        if aligned and row["t"]==68:
            row["look"]=[39,20]
            row["ops"].insert(0,["hold","key.left",False])
    if aligned:
        c37["commands"].append(dict(t=69,look=[0,20]))
        c37["commands"].sort(key=lambda r:r["t"])
    # Natural terrain has an extra basalt column at (-165,43..44,90).
    # Enter the channel to the east and use its hard stops for the two cuts.
    stages["align"]=section(105,
        (0,(-90,18),"+forward"),(12,(0,18),"+jump"),(13,None,"-jump"),
        (16,None,"-forward"),(24,None,"+forward"),(38,(90,18)),
        (42,(160,4),"-forward","hotbar.2"),(43,None,"+attack"),
        (55,(160,55),"-attack"),(56,None,"+attack"),
        (69,(180,18),"-attack","+forward"),(74,(-90,18)),
        (80,(89.96429443359375,18)),(81,(89.73907470703125,18)),
        (82,(89.84893798828125,18)),(83,(89.77203369140625,18)),
        (84,(0,18)),(95,(142.62,18)),(96,(99.712,18)),(97,None,"-forward"))
    gate=parts["gate"]
    swap=section(8,(0,None,"inventory"),(3,None,["click_slot",19,7,"SWAP"],
                    ["click_slot",42,8,"SWAP"]),(6,None,["close_screen"]))
    stages["gate"]=concat(interval(gate,0,95),swap,interval(gate,95,gate["length"]))
    if aligned:
        # 235612 landed slightly inside the edge of the basalt at z=90.
        # First take one step north, then continue along the east wall.
        moves=stages["align"]["commands"]
        moves[0]["look"]=[180,18]
        moves.insert(1,dict(t=1,look=[-90,18]))
        next(row for row in moves if row["t"]==16)["t"]=18
        # A late basalt pickup can fill hotbar 9 after the last inventory swap.
        # Clear that slot only after crossing, before the original west clip.
        stages["cross"]=section(88,(82,None,"hotbar.9"),(84,None,"swapOffhand"),(86,None,"hotbar.1"))
    sections=[]
    t=0
    for name,stage in stages.items():
        sections.append(dict(name=name,t=t,length=stage["length"]))
        t+=stage["length"]
    return dict(mode="A",setup="natural",source=str(CP.relative_to(RUNS)),sections=sections,**concat(*stages.values()))


def run(tape,aligned=False):
    folder=launch(label="return-aligned" if aligned else "return-natural",checkpoint=CP)
    write(folder/"natural.json",tape)
    try:
        state=checked_play(folder,tape)
        write(folder/"return-end.json",state)
    except ValueError as exc:
        write(folder/"return-abort.json",dict(reason=str(exc),state=ask(folder)))
        raise
    finally:
        if not (folder/"result.json").exists():
            try:
                ask(folder,"save")
            finally:
                ask(folder,"stop")
    return folder


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--play",action="store_true")
    cli.add_argument("--aligned",action="store_true")
    args=cli.parse_args()
    tape=natural(args.aligned)
    print(tape["sections"],flush=True)
    write(OUT/("natural-aligned.json" if args.aligned else "natural.json"),tape)
    if args.play:
        run(tape,args.aligned)
