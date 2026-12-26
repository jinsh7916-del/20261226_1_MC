"""Reproduce the two fixed cohorts in REPORT.md. Never exclude truncated runs."""
from pathlib import Path
from itertools import zip_longest
from desk import ROOT, RUNS, TABLE, read, require, sha, write
from replay import stream

COHORTS = {
    'main': ['20261223-235335-630037-full-1', '20261223-235535-880928-full-2',
             '20261223-235841-020039-full-3', '20261223-235843-692213-full-4',
             '20261223-235917-140705-full-5'],
    'shore': ['20261224-000300-303796-shore-test', '20261224-000846-322960-shore-2',
              '20261224-000856-832700-shore-3'],
}
FIELDS = ('serverTime','worldTime','feet','velocity','ground','yaw','pitch','inventory','screen',
          'hand','dimension','food','health','held','slots','cursor','hit','mask','portal')
KEYS = ('t','feet','velocity','ground','hit','hand','screen','dimension','held')


def compare(folders):
    first = [{} for p in folders]
    windows = [dict() for p in folders]
    relevant = {3574,4383,5367,5368,5496,5576,5584,5719,5725,10340,10347,10348,10350,10362}
    if 'shore-' in folders[0].name:
        relevant = {5496,5549,5772,10122,10123,10150,10197,10202}
    for i, rows in enumerate(zip_longest(*[stream(p/'states.jsonl') for p in folders])):
        for j, row in enumerate(rows):
            if row is None:
                continue
            require(i==row['t'],'nonsequential state')
            if i in relevant:
                sample={k:row[k] for k in KEYS}
                if i in (5368,10123):
                    sample['entities']=row['entities']
                windows[j][str(i)]=sample
            if not j or rows[0] is None:
                continue
            for key in FIELDS:
                if key not in first[j] and row[key] != rows[0][key]:
                    first[j][key] = dict(t=i, reference=rows[0][key], observed=row[key])
    return first, windows


def summarize(version,names):
    tape=ROOT/'tas'/(version+'.json')
    plan=read(tape)
    cp=ROOT/plan['checkpoint']
    base=read(cp/'checkpoint.json')['state']
    folders=[RUNS/n for n in names]
    results=[]
    for p in folders:
        run=read(p/'run.json')
        v=read(p/'verification.json')
        r=read(p/'result.json')
        require(run['source']=='restore' and Path(run['checkpoint']).resolve()==cp.resolve(),'checkpoint')
        require(sha(p/'fixed.json')==sha(tape) and run['table']==sha(TABLE),'wrong tape or TABLE')
        require(run['mod']==v['mod']==sha(p/'r3-client-dev.jar'),'mod')
        require(v['firstInputMismatch'] is None and v['singleSubmission'],'unexpected input')
        require(sha(p/'states.jsonl')==v['statesSHA256'] and sha(p/'inputs.jsonl')==v['inputsSHA256']
                and sha(p/'window.mp4')==v['video']['sha256'] and v['video']['complete'],'stale audit')
        require(v['source']==p.name and r['ticks']==v['ticks'],'mismatched verification')
        results.append(dict(run=p.name,passed=v['passed'],ticks=r['ticks'],reason=r['reason'],
                            video=v['video'],inputs=v['inputsSHA256'],states=v['statesSHA256'],
                            serverStart=v['serverStart'],loadTicks=v['serverStart']-base['serverTime'],
                            lastDimension=v['dimension'],landing=v.get('landing'),milestones=v['milestones'],
                            failed=[k for k,vv in v['checks'].items() if not vv]))
    # Compare each run against its own cohort leader until either track ends.
    first,windows=compare(folders)
    for i,row in enumerate(results):
        row['firstDifference']=first[i]
        row['samples']=windows[i]
    return dict(file=tape.name,sha256=sha(tape),checkpoint=plan['checkpoint'],baseTime=base['serverTime'],
                reference=names[0],wins=sum(r['passed'] for r in results),total=len(results),trials=results)


if __name__=='__main__':
    report={version:summarize(version,names) for version,names in COHORTS.items()}
    write(ROOT/'tas/repeats.json',report)
    for key,data in report.items():
        print(key,data['wins'],data['total'])
        for row in data['trials']:
            print(row['run'],row['reason'],{k:v['t'] for k,v in row.get('firstDifference',{}).items()})

