"""Re-read running evidence without launching Minecraft or invoking the engine probe."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import sys
from audit import audit, lines
from build import ROOT, MOD, require, sha
from run import LAB15 as RUNS, ROUTE, ROUTE_HASH, EXPECTED_STOP, plan_for, verify, write
import csv
from video import ensure_ffmpeg, decode


def check_engine():
    lab=ROOT/"tools/r3-engine"
    route=json.loads(ROUTE.read_bytes())
    require(sha(ROUTE)==ROUTE_HASH,"R3 checksum")
    facts={}
    for case in ("west","north","C04","A_prime"):
        p=lab/"evidence"/(case+".jsonl")
        trace=lines(p)
        require(trace[0]==dict(event="ready",case=case,seed=1764513580) and trace[-1]==dict(event="pass"),
                "Incomplete engine evidence")
        if case in ("west","north"):
            require(len(trace)==14,"Incorrect number of actions")
            for i,(target,result) in enumerate(zip(route["frame_fill"][case]["sequence"],trace[1:-1])):
                require(result["event"]=="use" and result["step"]==i+1 and result["target"]==target["frame"]
                        and result["eye"] and result["before"]==12-i and result["after"]==11-i
                        and result["active"]==(9 if i==11 else 0),"Invalid engine eye")
        else:
            require(len(trace)==3 and trace[1]["event"]=="portal" and trace[1]["axis"]=="z"
                    and trace[1]["lowest_min"]==([20,50,-39] if case=="C04" else [-1336,31,731])
                    and trace[1]["portal_blocks"]==6,"Engine gate evidence")
        facts[case]=dict(sha256=sha(p),records=len(trace))
    return facts


def check_video(d):
    v=json.loads((d/"video.json").read_bytes())
    path=d/"window.mp4"
    require(v["verified"] and v["sha256"]==sha(path),"Changed recording")
    with (d/"frames.csv").open(encoding="ascii") as stream:
        frames=list(csv.DictReader(stream))
    times=[int(f["ms"]) for f in frames]
    require(all(int(f['frame'])==i and (int(f["width"]),int(f["height"]))==(v["width"],v["height"])
                for i,f in enumerate(frames)) and len(frames)==v["received"]
            and times[0]==v["firstMs"] and times[-1]==v["lastMs"]
            and all(t<u for t,u in zip(times,times[1:]))
            and max(u-t for t,u in zip(times,times[1:]))==v["maxGapMs"],"incomplete frame timing")
    actual=decode(path)
    require(actual["decoded"]==v["decoded"] and actual["minContrast"]>3 and actual["distinct"]>1,
            "Invalid video stream")
    for name in v["screenshots"]:
        with (d/(name+".png")).open("rb") as f:
            require(f.read(8)==b"\x89PNG\r\n\x1a\n","Missing screenshot")
    return v


def check_run(d,v):
    meta=json.loads((d/"run.json").read_bytes())
    plan=json.loads((d/"plan.json").read_bytes())
    result=json.loads((d/"result.json").read_bytes())
    events=lines(d/"events.jsonl")
    require(sha(d/ROUTE.name)==meta["routeSHA256"]==ROUTE_HASH and sha(d/MOD.name)==meta["modSHA256"],
            "Wrong route or client binary")
    require(meta["exitCode"]==0 and result==meta["result"] and events[-1]["result"]==result,"Unclean exit")
    require(v["firstMs"]<=result["startMs"]<=result["endMs"]<=v["lastMs"],"Timecode bounds")
    require(abs(v["durationMs"]-(v["lastMs"]-v["firstMs"]))<=80, "Playback drift")
    start=next(e for e in events if e["event"]=="start")
    require(start["gameMode"]=="SURVIVAL" and not any(e["event"]=="prepare" and e["tick"]>=start["tick"]
                for e in events),"Commands during measurement")
    if meta.get('series')=="final":
        route=json.loads((d/ROUTE.name).read_bytes())
        require(plan==json.loads(json.dumps(plan_for(meta['case'],route,plan['confirmTicks']))),
                "Plan differs from the sealed scenario")
    expected=EXPECTED_STOP.get(meta['case'])
    candidate=(result['reason']==expected and not result['success']) if expected else result['success']
    accepted=False
    issue=None
    report={}
    if candidate:
        try:
            report=audit(d)
            accepted=True
        except Exception as error:
            issue=str(error) or type(error).__name__
            if meta.get("series")=="final" and meta["accepted"]:
                raise
    else:
        issue=result["reason"]
    if result["reason"]=="portal_active":
        route=json.loads((d/ROUTE.name).read_bytes())
        require(all(all(s[k]==value for k,value in t.items()) for t,s in
                    zip(route["frame_fill"][plan["side"]]["sequence"],plan["sequence"])),
                "Plan differs from R3")
    return dict(id=d.name, case=meta["case"], accepted=accepted, originalAccepted=meta["accepted"],
                series=meta.get("series","dev"),modSHA256=meta["modSHA256"],issue=issue,
                difficulty="normal" if "/difficulty normal" in plan["prepare"] else "peaceful",
                hasAudit=(d/"audit.json").is_file(), result=result,
                video={k:v[k] for k in ("durationMs","decoded","maxGapMs","sha256","startInVideoMs","endInVideoMs")},
                audit=report, events=[dict(t=e["ms"]-v["firstMs"],event=e["event"],step=e.get("step"))
                for e in events if e["event"] in ("start","lit","destination","looted","crafted","fill_start",
                    "deflect","reaim","cast","landed","gold_accepted","use","finish","throw","ignite",
                    "injury","restored","correct","withhold_ack","pickup","lost_focus")])


def main():
    count=len(verify())
    engine=check_engine()
    ensure_ffmpeg()
    folders=sorted(d for d in RUNS.iterdir() if d.is_dir() and (d/"run.json").is_file())
    unstarted=[]
    checked=[]
    errors=[]
    finished=[]
    for d in folders:
        meta=json.loads((d/"run.json").read_bytes())
        if not meta.get("finished"):
            errors.append(dict(id=d.name,issue="still running or incomplete"))
        elif not meta.get("result",{}).get("startMs") and not meta["accepted"]:
            unstarted.append(dict(id=d.name,reason=meta.get("result",{}).get("reason"),series=meta.get("series")))
        else:
            finished.append(d)
    folders=finished
    history=json.loads((RUNS/"history.json").read_bytes())
    for name,digest in history.items():
        require(sha(ROOT/name)==digest,"Changed history "+name)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures=[pool.submit(check_video,d) for d in folders]
        for d,f in zip(folders,futures):
            try:
                checked.append(check_run(d,f.result()))
            except Exception as e:
                errors.append({"id":d.name,"issue":str(e) or type(e).__name__})
    write(RUNS/"checks.json",dict(survey=count,history=len(history),engine=engine,runs=checked,
                                 unstarted=unstarted,errors=errors))
    from timings import export
    export(RUNS,checked)
    html=Path(__file__).with_name("review.html").read_text(encoding="utf8")
    data=json.dumps(checked,ensure_ascii=False).replace("<",r"\u003c")
    (RUNS/"index.html").write_text(html.replace("/*RUN_DATA*/",data),encoding="utf8")
    print("Survey",count,"engine traces",len(engine),"recordings",len(checked),
          "decoded",sum(row["video"]["decoded"] for row in checked),
          "accepted",sum(row["accepted"] for row in checked),"unstarted",len(unstarted),"errors",errors)
    return int(bool(errors))


if __name__=="__main__":
    sys.exit(main())
