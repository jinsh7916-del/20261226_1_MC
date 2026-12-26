"""Review only. Compare command logs, movement, clocks and decoded video against the authoring run."""
import csv
import json
import math
from cast import OUT, save, readlog
from desk import RUNS, read, sha
from video import decode


def first_change(ref, trial, fields):
    for a,b in zip(ref,trial):
        for field in fields:
            if a[field]!=b[field]:
                return dict(t=a['t'],field=field,expected=a[field],actual=b[field])
    return None


def audit(folder, ref, tape):
    run=read(folder/'run.json')
    states=readlog(folder/'states.jsonl')
    inputs=readlog(folder/'inputs.jsonl')
    actions=readlog(folder/'events.jsonl')
    results=read(folder/'result.json')
    frames=list(csv.DictReader((folder/'frames.csv').open(encoding='ascii')))
    play=[e['q'] for e in actions if e['event']=='request' and e['q']['op']=='play']
    planned={i['t']:i for i in tape['commands']}
    video=folder/'window.mp4'
    path=folder/'cast-video.json'
    digest=sha(video)
    if not path.exists() or read(path)['sha256']!=digest:
        save(path,dict(sha256=digest,**decode(video)))
    vid=read(path)
    stop=results['state']
    target=ref[-1]
    n=tape['length']
    checks=dict(
        fixed=len(play)==1 and 'until' not in play[0] and play[0].get('commands')==tape['commands'],
        inputs=len(inputs)==n and all(r==planned.get(t,{'t':t}) for t,r in enumerate(inputs)),
        clock=len(states)==n==results['ticks'] and all(i==s['t']==s['serverTick']-states[0]['serverTick']
            ==s['serverTime']-states[0]['serverTime'] for i,s in enumerate([*states, stop])),
        video=len(frames)==n+1==vid['decoded'] and vid['distinct']>500 and all(
            int(r['tick'])==int(r['frame'])==i and int(r['ms'])==i*50 for i,r in enumerate(frames)),
        fixture=run['case']=='C04' and run['source']=='fixture',
        survival=all(s['mode']=='SURVIVAL' and s['health']>0 and s['difficulty']=='PEACEFUL' for s in states),
        c04=read(folder/'cast-compare.json')['differingTicks']==0,
        east=states[1829]['hit'].get('pos')==[47,56,69] and states[1829]['hit'].get('block')=='spawner',
        west=states[2214]['hit'].get('pos')==[-32,56,91] and states[2214]['hit'].get('block')=='spawner',
        C37=stop['hit'].get('pos')==[-165,82,59] and stop['hit'].get('block')=='chest'
            and math.dist(stop['feet'],[-164.5,82,58.5])<=2 and stop['dimension']=='minecraft:the_nether',
        released=results['released'] and results['reason']=='stop')
    values=dict(folder=folder.name,passed=all(checks.values()),checks=checks,
        mod=run['mod'],video=vid,inputHash=sha(folder/'inputs.jsonl'),ticks=len(states),
        serverTime=states[0]['serverTime'],firstNether=next((s['t'] for s in states if
            s['dimension']=='minecraft:the_nether'),None),
        firstMotionDifference=first_change(ref,states,('feet','velocity','ground','collision','yaw','pitch')),
        firstInventoryDifference=first_change(ref,states,('inventory',)),
        firstHealthDifference=first_change(ref,states,('health','food')),
        finalInventoryMatches=stop['inventory']==target['inventory'],
        exactEndpoint=stop['feet']==target['feet'],finalFeet=stop['feet'],finalHealth=stop['health'])
    save(folder/'cast-audit.json',values)
    print(folder.name,checks,values['firstMotionDifference'],flush=True)
    return values


if __name__=='__main__':
    tape=read(OUT/'double-cage.json')
    ref=readlog(RUNS/tape['source']/'states.jsonl')
    results=[audit(f,ref,tape) for f in sorted(RUNS.glob('*-cast-r[0-9]*')) if
             (f/'result.json').exists() and (f/'cast-compare.json').exists()]
    save(OUT/'acceptance.json',dict(fixtureOnly=True,kind='A',draft=tape['source'],
         controls='double-cage.json',sha256=sha(OUT/'double-cage.json'),
         passed=sum(s['passed'] for s in results),
         exactEndpoint=sum(s['exactEndpoint'] for s in results),finished=len(results),runs=results))
