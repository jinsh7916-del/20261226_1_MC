"""Read-only checks of birth replays. No game launch or input submission."""
import csv
import sys
import desk
from replay import stream, tape
from start import OUT, save


def amount(s, item):
    return sum(n for _,name,n,_ in s['inventory'] if name==item)


def beds(s):
    return sum(n for _,name,n,_ in s['inventory'] if name.endswith('_bed'))


def offset(t, revised):
    return (40*(t>=4170) + 66*(t>=4771)) if revised else 0


def report(source, folder, revised):
    """Use original input boundaries. A sample is taken before the command at that t."""
    end = 10038+offset(10038,revised)
    actual = list(stream(folder/'inputs.jsonl'))[:end]
    n = len(actual)
    states=[]
    for s in stream(folder/'states.jsonl'):
        if s['t']>=n:
            break
        assert len(states)==s['t']==actual[s['t']]['t']
        states.append(s)
    assert n and len(states)==n
    origin=states[0]
    clocks=all(v[k]-origin[k]==v['t'] for v in states for k in ('serverTick','serverTime'))
    assert not any('handoff' in command for command in actual)
    original, fixed = tape(source,10038), tape(folder,n)
    first={}
    milestones={}
    mismatch={}
    identical_motion=[]
    keys=('feet','velocity','ground','yaw','pitch','inventory','hit','screen','hand','cursor','serverTime')
    for a in stream(source/'states.jsonl'):
        i=a['t']
        j=i+offset(i,revised)
        if j>=n: break
        b=states[j]
        if a['feet']==b['feet'] and a['velocity']==b['velocity']:
            if identical_motion and identical_motion[-1][1]==j-1:
                identical_motion[-1][1]=j
            else:
                identical_motion.append([j,j])
        for key in keys:
            if a[key]!=b[key]:
                first.setdefault(key,dict(tSource=i,t=j,expected=a[key],actual=b[key]))
                mismatch[key]=j
        if i in [539,941,1207,1780,3498,3532,3690,3868,3933,4050,4170,4410,
                 4771,5003,5484,5619,6033,6937,7055,8528,9155,10037]:
            milestones[i]=dict(t=j,feet=b['feet'],sameFeet=b['feet']==a['feet'],
                sameVelocity=b['velocity']==a['velocity'],sameInventory=b['inventory']==a['inventory'],
                beds=beds(b),wood=amount(b,'spruce_log'),ore=amount(b,'iron_ore'),
                ingots=amount(b,'iron_ingot'),gold=amount(b,'gold_block'),
                screen=b['screen'],dimension=b['dimension'])
    with (folder/'frames.csv').open(encoding='ascii') as handle:
        video=list(csv.reader(handle))[1:n+2]
    indices=len(video)==n+1 and all(list(map(int,row[:3]))==[i,50*i,i] for i,row in enumerate(video))
    assert desk.read(folder/'run.json')['source']=='restore'
    clocked=dict(ticks=n,seconds=n/20,serverClock=clocks,frames=len(video),frameIndex=indices)
    if n==end:
        final=desk.read(folder/'result.json')['state']
        assert final['t']==n
        same=desk.read(source/'checkpoints/C37/checkpoint.json')['state']
        clocked.update(finalBeds=beds(final),gold=amount(final,'gold_block'),sameExitPosition=final['feet']==same['feet'],
                       sameExitVelocity=final['velocity']==same['velocity'],dimension=final['dimension'],
                       sameExitInventory=final['inventory']==same['inventory'])
        save(OUT/f'A-replay{7 if revised else 6}.json',fixed)
    return dict(folder=folder.name,source=source.name,firstDeviation=first,lastDeviation=mismatch,
                identicalMotionInclusive=identical_motion,firstNether=next((s['t'] for s in states if 'nether' in s['dimension']),None),
                firstBedCount=[next((s['t'] for s in states if beds(s)==n),None) for n in range(1,5)],
                sameAsAuthoringTape=original['commands']==fixed['commands'],
                status=clocked,milestones=milestones)


if __name__=='__main__':
    source=desk.folder_path(desk.read(OUT/'opening.json')['source'])
    for k in sys.argv[1:]:
        if k not in ('6','7'): raise ValueError('Expected replay 6 or 7')
        data=report(source,next(desk.RUNS.glob('*-birth-replay'+k)),k=='7')
        save(OUT/f'audit-replay{k}.json',data)
        print(k,data['status'])
