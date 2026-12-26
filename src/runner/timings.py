"""Build per-trial timing tables without editing recordings or game saves."""
import csv
from collections import defaultdict
import json
import statistics

from audit import lines
from run import write


def extract(root, row):
    trace=lines(root/row['id']/'events.jsonl')
    result=row['result']
    start=result['startMs']
    def time(event, name=None):
        return next((e['ms']-start for e in trace if e['event']==event and
                     (name is None or e.get('name')==name)),None)
    def span(a,b):
        return b-a if a is not None and b is not None else None
    out={k:row[k] for k in ('id','series','case','modSHA256','difficulty','accepted')}
    out.update(reason=result['reason'],durationMs=result['durationMs'],issue=row.get('issue'),
               video=row['id']+'/window.mp4')
    land=next((e for e in trace if e['event']=='landed'),{})
    out.update(zip(('landX','landY','landZ'),land.get('feet',[None,None,None])))
    for key in ("throw","landed","ignite","lit","destination","crafted","fill_start"):
        out[key+"AtMs"]=time(key)
    placements=[e for e in trace if e["event"]=="placed"]
    obs=[e for e in placements if e['block']=='obsidian']
    walk=place=0
    steps={e['index']:e for e in trace if e['event']=='construction'}
    for e in trace:
        if e['event']=='built_step':
            op=steps[e['index']]
            if op["op"]=="walk":
                walk+=e['ms']-op['ms']
            else:
                place+=e['ms']-op['ms']
    gate=time("skill_end","build") if time("ignite") is not None else None
    active=next((e['ms']-start for e in trace if e['event']=='confirm' and e['active']==9),None)
    out.update(firstPlaceAtMs=time('place_gate'),firstObsidianAtMs=obs[0]['ms']-start if obs else None,
               frameAtMs=obs[-1]['ms']-start if len(obs)==10 else None,gateReadyAtMs=gate,
               positionedAtMs=time('skill_end','approach'),activeAtMs=active,
               buildWithMovementMs=span(time('landed'),gate),
               netherWalkMs=walk,netherPlacementMs=place,obsidian=len(obs),supports=len(placements)-len(obs),
               ignitionMs=span(gate,time('lit')),transferMs=span(time('lit'),time('destination')),
               strongholdMs=span(time('destination'),time('skill_end','approach')),
               recipeMs=span(time('recipe'),time('crafted')),eyesMs=span(time('fill_start'),active),
               stabilityMs=span(active,result["durationMs"]))
    return out


def export(root,checked):
    data=[extract(root,r) for r in checked if r['case'] in ('low','prime','surplus','low-normal')]
    if not data:
        return
    with (root/'timings.csv').open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(data[0]))
        writer.writeheader()
        writer.writerows(data)
    groups=defaultdict(list)
    for d in data:
        groups[d["series"],d["modSHA256"],d["case"],d["difficulty"]].append(d)
    stats=[]
    for (series,jar,case,level),rows in groups.items():
        ok=[r for r in rows if r['accepted']]
        stats.append(dict(series=series,modSHA256=jar,case=case,difficulty=level,n=len(rows),passed=len(ok),
            failedMs=sum(r['durationMs'] for r in rows if not r['accepted']),
            fastest=min(ok,key=lambda r:r['durationMs'])['id'] if ok else None,
            fastestMs=min((r['durationMs'] for r in ok),default=None),
            median={k:statistics.median(r[k] for r in ok) for k in data[0] if k.endswith('Ms') and ok
                    and all(r[k] is not None for r in ok)}))
    write(root/'timings.json',dict(groups=stats,rows=data))
