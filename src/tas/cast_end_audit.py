"""Independent survival-world, tape and video readback for the uninterrupted C04 development run."""
import csv
from cast import OUT, save, readlog, compare
from desk import RUNS, read, sha
from video import decode
import return_route
from return_audit import source, inventory, at


def verify(f):
    data=read(f/'c04-end.json')
    log=readlog(f/'states.jsonl')
    inputs=readlog(f/'inputs.jsonl')
    events=readlog(f/'events.jsonl')
    result=read(f/'result.json')
    world=f/'instance/saves/R3Lab'
    n=data['length']
    steps={s['name']:s['t'] for s in data['sections']}
    h=steps['development-C37']
    trade=steps['rearrange']
    west=steps['west']
    actual=len(inputs)
    checks={}
    report=dict(folder=f.name,reason=result['reason'],ticks=actual,expected=n,
        tapeSHA256=sha(f/'c04-end.json'),inputSHA256=sha(f/'inputs.jsonl'),checks=checks)
    requests=[e for e in events if e['event']=='request' and e['q']['op']=='play']
    expected={r['t']:r for r in data['commands']}
    checks['singleSubmission']=len(requests)==1 and requests[0]['q']['commands']==data['commands']
    checks['complete']=n==actual and result['reason']=='stop'
    checks['inputs']=all(r==expected.get(i,dict(t=i)) for i,r in enumerate(inputs))
    checks['clock']=all(i==s['t']==s['serverTick']-log[0]['serverTick']==s['serverTime']-log[0]['serverTime']
        for i,s in enumerate(log[:actual]+[result['state']])) and actual==result['ticks']
    checks['survival']=all(r['mode']=='SURVIVAL' and r['difficulty']=='PEACEFUL' for r in log)
    if len(log)>268:
        checks['c04']=compare(f,235)['differingTicks']==0
    if len(log)>trade:
        checks['east']=log[1829]['hit'].get('pos')==[47,56,69]
        checks['west']=log[2214]['hit'].get('pos')==[-32,56,91]
        report['handoffFeet']=log[h]['feet']
        checks['C37']=log[h]['hit'].get('block')=='chest'
        receipt=read(f/'development-handoff.json')
        checks['declaredHandoff']=receipt['t']==h and receipt['commands']==[
            'give @s minecraft:ender_pearl 13','give @s minecraft:blaze_powder 12']
        checks['supply']=sorted(log[h]['inventory']+[[4,'ender_pearl',13,0],[9,'blaze_powder',12,0]])==log[trade]['inventory'] \
            and log[h]['feet']==log[trade]['feet'] and sum(e['event']=='development_handoff_complete' for e in events)==1
    if len(log)>=n and result['reason']=='stop':
        report['entry']=at(log,lambda s:s['dimension']=='minecraft:the_nether')
        report['openC37']=at(log,lambda s:s['screen']=='GenericContainerScreen')
        report['throwFeet']=log[steps['throw']+5]['feet']
        landing=next((r for r in log[steps['throw']:] if r['feet'][2]>85 and r['ground'] and r['feet'][1] in (42,43)),None)
        report['landing']=None if landing is None else dict(t=landing['t'],feet=landing['feet'])
        report['returnT']=at(log[steps['cross']:],lambda r:r['dimension']=='minecraft:overworld')
        report['craftT']=at(log,lambda r:r['eyes']==12)
        report['activeT']=at(log,lambda r:r['portal']==9 and r['mask']==4095)
        report['enterT']=at(log,lambda r:r['dimension']=='minecraft:the_end')
        r=return_route.compare(f,west)
        report['westFirstDifference']=r['firstDeviation']
        checks['westClickGuards']=all(i['ok'] for i in r['guards']) and r['measuredTicks']==170
        checks['westReferences']=not r['deltas']
        route=return_route.fixture(True)
        checks['savedEyes']=all(source.blk(0,*i['frame'],world).get('Properties',{}).get('eye')=='true'
                               for i in route['sequence'])
        checks['builtGate']=all(source.name(-1,*pos,world)=='obsidian' for pos in route['routeFrame'])
        checks['clearedChest']=source.name(-1,-165,82,59,world)=='air' and not source.tile(-1,-164,82,59,world).get('Items',[])
        checks['pad']=source.name(-1,-165,81,62,world)=='netherrack'
        checks['obsidian']=inventory(log[steps['throw']+5])['obsidian']==10
        checks['portal']=all(source.name(0,x,33,z,world)=='end_portal'
                             for x in range(-1326,-1323) for z in range(732,735))
        saved=source.nbt(world/'level.dat')['Data']['Player']
        report['savedDim']=saved['Dimension']
        checks['end']=report['savedDim']==result['state']['dimension']=='minecraft:the_end' and saved['Health']>0
    frames=list(csv.DictReader((f/'frames.csv').open(encoding='ascii')))
    vid=decode(f/'window.mp4')
    report['video']=dict(sha256=sha(f/'window.mp4'),**vid)
    checks['recording']=vid['decoded']==actual+1==len(frames) and vid['distinct']>500 and all(
        i==int(r['frame'])==int(r['tick']) and int(r['ms'])==50*i for i,r in enumerate(frames))
    report['passed']=all(checks.values()) and checks.get('end',False)
    save(f/'cast-end-audit.json',report)
    return report


if __name__=='__main__':
    import sys
    completed=[]
    for f in sorted(RUNS.glob('*-cast-end*')):
        if not (f/'result.json').exists(): continue
        result=read(f/'cast-end-audit.json') if (f/'cast-end-audit.json').exists() and '--refresh' not in sys.argv else verify(f)
        print(result,flush=True)
        completed.append(result)
    save(OUT/'end-acceptance.json',completed)
