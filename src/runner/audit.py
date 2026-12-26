"""Check the experiment evidence after the client exits."""
import json
import math
import sys
from pathlib import Path
from build import ROOT, require


def lines(p):
    return [json.loads(s) for s in p.read_bytes().splitlines()]


from evidence import check_inputs, check_c04, check_sessions, check_recipe, check_build, check_placement, check_fault
from evidence import check_fill, check_pearl, check_barter, count, one, by_event, window, spent


def saved_ring(folder, plan, final):
    # A separate data source after the integrated server has shut down.
    sys.path.insert(0,str(ROOT/"tools/survey"))
    import source
    save=folder/"instance/saves/R3Lab"
    frames=[source.blk(0,*t["frame"],save) for t in plan["sequence"]]
    eyes=sum(b["Name"]=="minecraft:end_portal_frame" and b["Properties"]["eye"]=="true" for b in frames)
    x,y,z=plan["gate_center"]
    portals=sum(source.name(0,x+i,y,z+j,save)=="end_portal" for i in (-1,0,1) for j in (-1,0,1))
    player=source.nbt(save/"level.dat")["Data"]["Player"]
    remaining=sum(v["Count"] for v in player.get("Inventory",[]) if v["id"]=="minecraft:ender_eye")
    require((eyes,portals,remaining)==(12,9,count(final,"ender_eye")),"Saved copy disagrees with the client")
    report=dict(savedEyes=eyes,savedPortal=portals,remaining=remaining)
    if plan["task"]=="chain":
        for item in ("ender_pearl","blaze_powder","obsidian","cobblestone","flint_and_steel"):
            amount=sum(v["Count"] for v in player.get("Inventory",[]) if v["id"]=="minecraft:"+item)
            require(count(final,item)==amount,"exit inventory changed "+item)
            report["saved_"+item]=amount
        for step in plan["construction"]:
            if step["op"]=="walk":
                continue
            expected="obsidian" if step["op"]=="obsidian" else "cobblestone"
            require(source.name(-1,*step["point"],save)==expected and source.name(-1,*step["point"]) in ("air","cave_air"),
                    "missing or preexisting gate block")
        x,y,z=map(math.floor,plan["gateFeet"])
        require(all(source.name(-1,i,j,z,save)=="nether_portal" and source.name(-1,i,j,z)!="nether_portal"
                    for i in (-167,-166) for j in range(y,y+3)), "source portal missing")
        report.update(savedFrame=10,savedSourceBlocks=6)
    if plan["mode"]=="B":
        chest=source.tile(0,*plan["chest"],save)
        require("Items" in chest and not any(v["id"]=="minecraft:ender_pearl" for v in chest["Items"]),
                "Pearl still in C17")
        pearls=sum(v["Count"] for v in player.get("Inventory",[]) if v["id"]=="minecraft:ender_pearl")
        require(pearls==count(final,"ender_pearl") and remaining==count(final,"ender_eye"), "Incorrect saved pearl count")
        report.update(c17EmptyOfPearls=True,savedPearls=pearls)
    return report


def travel_evidence(folder, plan, events, samples):
    sys.path.insert(0,str(ROOT/"tools/survey"))
    import source
    save=folder/"instance/saves/R3Lab"
    dest=next(e for e in events if e["event"]=="destination")
    lit=next(e for e in events if e["event"]=="lit")
    require(lit["tick"]<dest["tick"] and dest["anchor"]==plan["expectedAnchor"]
            and dest["axis"]=="z" and len({tuple(p) for p in dest["blocks"]})==6,
            "Unexpected portal transition")
    dim=0 if plan["task"] in ("return","chain") else -1
    for pos in dest["blocks"]:
        require(source.name(dim,*pos,save)=="nether_portal"
                and source.name(dim,*pos)!="nether_portal","Invalid destination portal")
    report=dict(anchor=dest["anchor"],axis=dest["axis"],exitFeet=dest["feet"],newDestinationBlocks=6)
    if plan["mode"]=="B":
        require(len([e for e in events if e["event"]=="door_open"])==2,"Missing door action")
        loot=next(e for e in events if e["event"]=="looted")
        require(loot["pearls"]==plan.get("initialPearls",0)+1,"Pearl not looted")
        report["lootedAtMs"]=loot["ms"]
        if plan.get("initialPearls"):
            crafted=next(e for e in events if e["event"]=="crafted")
            require(crafted["tick"]>loot["tick"] and crafted["eyes"]==12,"No crafting evidence")
            report["crafted"]=12
    if plan["task"]=="cast":
        pours=[e for e in events if e["event"]=="cast"]
        sources=[e["source"] for e in events if e["event"]=="scooped"]
        placed=[e for e in events if e["event"]=="placed_top"]
        n=3 if plan["mode"]=="three" else 5
        require(len(pours)==n and len(placed)==5-n and sources==plan["cast"]["lava_sources"][:n]
                and lit["obsidianLeft"]==count(samples[0],"obsidian")-(5-n)
                and count(samples[0],"fire_charge")-count(samples[-1],"fire_charge")==1,"Incorrect bucket sequence")
        for event, pos in zip(pours+placed,plan["cast"]["cast_order"]):
            require(event["block"]==pos and source.name(0,*pos,save)=="obsidian"
                    and source.name(0,*pos)!="obsidian","Missing C04 frame block")
        require(all(source.name(0,x,y,-320,save)=="nether_portal" for x in (167,168) for y in (51,52,53)),
                "Invalid source portal")
        report.update(pours=n,placedTops=5-n,obsidianLeft=lit["obsidianLeft"],savedSourceBlocks=6)
    return report


def check_exit(folder,plan,sample):
    from collections import Counter
    sys.path.insert(0,str(ROOT/"tools/survey"))
    import source
    save=folder/"instance/saves/R3Lab"
    player=source.nbt(save/"level.dat")["Data"]["Player"]
    inventory=Counter()
    for item in player.get("Inventory",[]):
        inventory[item["id"].split(":")[-1]]+=item["Count"]
    expected=Counter()
    for slot,item,n,damage in sample["inventory"]:
        expected[item]+=n
    require(inventory==expected and sample["dimension"]==player["Dimension"],"last client inventory or dimension differs from save")
    if plan["task"]=="fill":
        for i,t in enumerate(plan["sequence"]):
            b=source.blk(0,*t["frame"],save)
            require(b["Name"]=="minecraft:end_portal_frame" and
                    (b["Properties"]["eye"]=="true")==bool(sample["mask"]&(1<<i)),"exit mask mismatch")
    return dict(inventory=dict(inventory),dimension=player["Dimension"])


def audit(folder):
    plan=json.loads((folder/"plan.json").read_bytes())
    result=json.loads((folder/"result.json").read_bytes())
    events=lines(folder/"events.jsonl")
    samples=lines(folder/"states.jsonl")
    started=one(events,"start")
    require(all(a["tick"]<=b["tick"] and a["ms"]<=b["ms"] for a,b in zip(events,events[1:]))
            and one(events,"finish")["tick"]==result["tick"],"out of order or late input")
    require(events[-1]["event"]=="finish" and result==events[-1]["result"] and result["released"],
            "Incomplete run")
    require([e["command"] for e in events if e["event"]=="prepare"]==plan["prepare"]
            and all(e["tick"]<started["tick"] for e in events if e["event"]=="prepare"), "Unexpected setup")
    require(samples and all(s["source"]=="client" and s["mode"]=="SURVIVAL" for s in samples), "Wrong mode")
    require(all(s["tick"]<t["tick"] for s,t in zip(samples,samples[1:])), "Non-monotonic samples")
    report=dict(clientSamples=len(samples), startTick=started["tick"],endTick=result["tick"],released=True)
    if "skills" in plan:
        if result["success"]:
            expected={"fill":"portal_active","travel":"first_nether_entry","pearl":"pearl_landed",
                      "barter":"barter_picked_up","combat":"zombie_defeated","bridge":"bridge_confirmed",
                      "observe":"observed","motion":"wall_stop" if plan["mode"]=="wall" else "walk_stop"}
            require(result["reason"]==expected[plan["skills"][-1]],"invalid skill outcome")
        report["sessions"]=check_sessions(plan,events,samples,result)
        report["loadingTicks"]=check_inputs(plan,events,samples,result)
        if plan["task"]=="cast" and result["success"]:
            check_c04(plan,events,samples)
        if plan["task"]=="barter" and result["success"]:
            one(events,"pickup")
        if plan["task"]=="pearl":
            require(len(by_event(events,"landed"))==1 and one(events,"landed").get("confirmedAfter")==12,"landing format")
        report.update(check_fault(plan,events,samples,result))
        if result["success"] and "craft" in plan["skills"]:
            report["crafted"]=check_recipe(events,samples)
    if result["success"] and plan["task"] in ("return","cast","chain"):
        report.update(travel_evidence(folder,plan,events,samples))
    if plan['task']=="chain":
        require(result['success'] and result['reason']=="portal_active","incomplete chain")
        report.update(check_pearl(events,samples))
        report["supports"]=check_build(plan,events,samples)
        first=window(samples,started["tick"],started["tick"])[0]
        require(first["feet"]==plan["start"] and first["dimension"]=="minecraft:the_nether"
                and first["eyes"]==0 and count(first,"ender_pearl")==plan["initialPearls"]>=13
                and count(first,"blaze_powder")==12 and count(first,"obsidian")==10 and count(first,"flint_and_steel")==1
                and count(first,"cobblestone")==32 and count(samples[-1],"ender_pearl")==plan["initialPearls"]-13
                and count(samples[-1],"cobblestone")==31-report["supports"]
                and all("setblock" not in cmd or cmd=="/setblock -165 81 62 minecraft:cobblestone keep" for cmd in plan["prepare"])
                and not any("/fill " in cmd for cmd in plan["prepare"]),"invalid supplies or preset frame")
        report["elapsedMs"]={key:one(events,key)["ms"]-started["ms"]
                             for key in ("throw","landed","ignite","lit","destination","crafted","finish")}
        report["elapsedMs"].update(firstPlacement=by_event(events,'place_gate')[0]["ms"]-started["ms"],
            frameComplete=by_event(events,'placed')[-1]["ms"]-started["ms"],active=by_event(events,'confirm')[-1]["ms"]-started["ms"])
    if result["reason"]=="portal_active":
        require(result["success"] and plan["task"] in ("fill","approach","return","chain"),"invalid portal outcome")
        report.update(check_fill(plan,events,samples,result))
        report.update(saved_ring(folder,plan,samples[-1]))
    elif "stopped" in report:
        if plan["mode"]=="stop": require((folder/"STOP").exists(),"no STOP")
        if plan["mode"]=="f8":
            posted=json.loads((folder/"f8.json").read_bytes())
            require(posted["posted"] and posted["released"] and posted["windowClass"]=="GLFW30"
                    and not (folder/"STOP").exists(),"unconfirmed F8")
    elif result["reason"]=="emergency_stop":
        require(any(e["event"]=="key" and e["down"] for e in events) and not result["success"]
                and abs(samples[-1]["velocity"][0])<.003,"Emergency stop did not halt motion")
    elif result["reason"]=="position_drift":
        require(not result["success"] and not any(e["event"]=="use" for e in events) and samples[-1]["eyes"]==plan.get("initialEyes",started["eyes"])
                and math.dist(started["feet"],plan["feet"])>.24, "Unsafe drift")
    elif result["reason"]=="observed":
        require(not any(e["event"] in ("key","tap","use","aim") for e in events), "Not read-only")
    elif result["reason"] in ("walk_stop","wall_stop"):
        brake=next(e for e in events if e["event"]=="brake")
        require(brake["collision"]==(plan["mode"]=="wall") and abs(samples[-1]["velocity"][0])<.003,
                "Unconfirmed stop")
        report["dx"]=result["feet"][0]-started["feet"][0]
    elif result["reason"]=="bridge_confirmed":
        blocks=[e["pos"] for e in events if e["event"]=="bridge_block"]
        require(len(blocks)==3 and len({tuple(p) for p in blocks})==3,"Missing bridge blocks")
        sys.path.insert(0,str(ROOT/"tools/survey"))
        import source
        require(all(source.name(0,*pos,folder/"instance/saves/R3Lab")=="cobblestone" for pos in blocks),
                "Bridge did not persist")
        if "skills" in plan:
            starts=by_event(events,"bridge_place")
            require([a["pos"] for a in starts]==blocks,"bridge actions")
            for a,b in zip(starts,by_event(events,"bridge_block")):
                rows=window(samples,a["tick"],b["tick"])
                check_placement(rows[0],rows[-1],a['pos'],'cobblestone')
        report["bridge"]=blocks
    elif result["reason"]=="zombie_defeated":
        hits=[e for e in events if e["event"]=="strike"]
        hp=[e["after"] for e in events if e["event"]=="damage"]
        require(len(hits)==len(hp) and all(e["hit"]["entity"]=="zombie" and e["cooldown"]>=.999
                for e in hits) and hp[-1]==0,"Unexpected combat trace")
        report["afterHits"]=hp
    elif result["reason"] in ("barter_drop_observed","barter_collected","barter_picked_up"):
        report.update(check_barter(events,samples))
    elif result["reason"]=="first_nether_entry":
        require(result["success"] and plan["task"]=="cast","invalid cast result")
    elif result["reason"]=="pearl_landed":
        report.update(check_pearl(events,samples))
    else:
        raise RuntimeError("unknown outcome: "+result["reason"])
    if "skills" in plan:
        report["exitSave"]=check_exit(folder,plan,samples[-1])
    return report


if __name__=="__main__":
    for name in sys.argv[1:]:
        print(name,audit(Path(name).resolve()))
