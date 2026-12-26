"""Read selected same-world journals, measure logical motion through credits.

Usage: python -B -X utf8 src/tas/v2_metrics.py clear [other_node ...]
Reports go to tas/continuity/<node>.metrics.json. No game requests or world writes.
"""
import argparse
import csv
import json
import math
from collections import Counter
from dataclasses import dataclass

import line
from desk import ROOT, folder_path, read, require, sha


OUT = ROOT/'tas/continuity'
DIRECTIONS = {'key.forward','key.back','key.left','key.right'}
BUSY = {'key.attack','key.use'}


def clock(t):
    return f'{t//1200:02}:{t//20%60:02}.{5*(t%20):02}'


def xyz(v):
    return [round(x,4) for x in v]


def runs(indices):
    """Convert sorted matching frame numbers into [start, stop) intervals."""
    a = b = None
    for t in indices:
        if b != t:
            if a is not None:
                yield a,b
            a = t
        b = t+1
    if a is not None:
        yield a,b


@dataclass(slots=True)
class State:
    feet: list
    dim: str
    yaw: float
    pitch: float
    hand: str
    hp: float
    moving: bool
    free: bool
    collision: bool
    water: int
    blazes: int
    piglins: int
    gold: int
    dragon: object

    @classmethod
    def from_log(cls, s):
        keys = set(s['held'])
        clear = not (s['water'] or s['breaking'] or s['screen'])
        entities = s['entities']
        pigs = [e for e in entities if e['type']=='piglin' and not e.get('baby')]
        return cls(s['feet'],s['dimension'].split(':')[-1],s['yaw'],s['pitch'],s['hand'],
                   s['serverHealth'],clear and bool(keys & DIRECTIONS) and not (keys & BUSY),
                   clear and not keys,s['collision'],sum(b[-1]=='water' for b in s['nearbyBlocks']),
                   sum(e['type']=='blaze' for e in entities),len(pigs),
                   sum('gold_ingot' in (e.get('off'),e.get('main')) for e in pigs),
                   s.get('dragonPhase'))


def read_chain(name):
    """A state row precedes input t. Use its outgoing JVM at duplicate boundaries."""
    parts = line.segments(name)
    require(parts, 'Select a descendant of birth')
    states, inputs, modes, waypoints, joins, alarms = [], [], [], [], [], []
    requests = Counter()
    credits = None
    end = parts[-1]['stop']
    for part in parts:
        f = folder_path(part['run'])
        base, n = part['start'], part['stop']-part['start']
        require(len(states)==len(inputs)==len(modes)==base,'Non-contiguous source clock')
        cfg = read(f/'line-run.json')
        if base:
            parent = line.meta(cfg['parent'])['state']
            restored = read(f/'restore-check.json')['actual']
            joins.append(dict(t=base,time=clock(base),parent=cfg['parent'],run=f.name,
                              clientDelta=math.dist(parent['feet'],restored['feet']),
                              serverDelta=math.dist(parent['serverFeet'],restored['serverFeet'])))
        # The independent report includes play requests issued at the cutoff tick.
        # Their count is retained separately. Only accepted input spans set a mode.
        active = None
        with (f/'events.jsonl').open('rb') as log:
            for raw in log:
                if not raw.endswith(b'\n'):
                    break
                ev = json.loads(raw)
                t, kind = ev['t'], ev['event']
                if t > n:
                    break
                if kind=='credits_begin':
                    credits = base+t
                    n = t
                if kind=='alarm' and t < n:
                    alarms.append(dict(t=base+t,reason=ev['reason']))
                if kind=='request' and ev['q']['op'] in ('play','run'):
                    q = ev['q']
                    requests['inclusive'] += 1
                    requests['inclusiveWaypoints'] += int(q.get('waypoint') is not None)
                    active = t,q
                elif kind=='paused' and active:
                    first,q = active
                    active = None
                    require(base+first==len(modes) and first<=t<=first+q.get('length',n),
                            f'Unaccounted play interval in {f.name} at {t}')
                    if t==first:
                        continue
                    mode = q.get('monitor','auto')
                    modes.extend([mode]*(t-first))
                    requests['accepted'] += 1
                    requests['explicitMode'] += int('monitor' in q)
                    requests['explicitTicks'] += (t-first)*int('monitor' in q)
                    if q.get('waypoint') is not None:
                        waypoints.append(dict(start=base+first,stop=base+t,mode=mode,
                                              target=q['waypoint']))
        require(len(modes)==base+n,'Missing play/pause pair at '+f.name)
        with (f/'states.jsonl').open('rb') as records, (f/'inputs.jsonl').open('rb') as journal, \
                (f/'frames.csv').open(encoding='ascii',newline='') as framefile:
            frames = csv.DictReader(framefile)
            for i in range(n+1):
                frame = next(frames,None)
                require(frame and int(frame['frame'])==int(frame['tick'])==i and int(frame['ms'])==50*i,
                        f'Invalid frame at {f.name} {i}')
                if i==n and not credits and base+n<end:
                    break
                if i<n or base+n<part['stop']:
                    s = json.loads(next(records))
                else:
                    s = line.meta(part['node'])['state']
                require(s['t']==i and s['global']==base+i and s['serverTime']==70+base+i
                        and s['serverTick']==cfg['warmup']+i and s['framesRecorded']==i+1
                        and s['difficulty']=='NORMAL' and s['mode']=='SURVIVAL',
                        f'Unexpected clock or mode at {f.name} {i}')
                states.append(State.from_log(s))
                if i<n:
                    r = json.loads(next(journal))
                    require(r['t']==i and 'handoff' not in r,'Bad input at '+str(base+i))
                    inputs.append(r)
        if credits is not None:
            break
    require(len(states)==len(inputs)+1==len(modes)+1 and len(inputs)==(credits or end),
            'Missing logical frame or input')
    return states,inputs,modes,dict(node=name,checkpointSHA256=sha(line.node(name)/'checkpoint.json'),
                 checkpointTick=end,creditsTick=credits,joins=joins,alarms=alarms,
                 requests=dict(requests),waypoints=waypoints)


def used(row):
    return any(op[0] in ('tap','hold') and op[1]=='key.use' and
               (op[0]=='tap' or op[2]) for op in row.get('ops',()))


def delta_angle(a,b):
    return abs((a.yaw-b.yaw+180)%360-180)+abs(a.pitch-b.pitch)


def span_stats(rows):
    total = sum(r['ticks'] for r in rows)
    longest = max((r['ticks'] for r in rows),default=0)
    return dict(count=len(rows),ticks=total,seconds=total/20,longestTicks=longest,
                longestSeconds=longest/20)


def measure(name):
    s, inputs, modes, data = read_chain(line.resolve(name))
    n = len(inputs)
    frames = range(1,n+1)
    dxz = [0.]+[math.dist(s[t-1].feet[::2],s[t].feet[::2]) for t in frames]
    d3 = [0.]+[math.dist(s[t-1].feet,s[t].feet) for t in frames]
    move = [t for t in frames if s[t].moving]
    collisions = [t for t in move if s[t].collision]
    blocked = [t for t in collisions if dxz[t]<.055]
    idle = [t for t in frames if s[t].free and len(inputs[t-1])==1 and d3[t]<.001
            and delta_angle(s[t],s[t-1])<.01]

    def window(a,b):
        return dict(start=a,stop=b,time=clock(a),ticks=b-a,seconds=(b-a)/20,
                    mode=modes[a-1],dimension=s[a].dim,feet=xyz(s[a].feet))

    def motion(a,b):
        return dict(window(a,b),pathXZ=round(sum(dxz[a:b]),6),
                    netXZ=round(math.dist(s[a-1].feet[::2],s[b-1].feet[::2]),6),
                    deltaY=round(s[b-1].feet[1]-s[a-1].feet[1],6))

    data['collisions'] = [motion(a,b) for a,b in runs(collisions)]
    data['blocked'] = [motion(a,b) for a,b in runs(blocked)]
    flags = set(blocked)
    hits = [t for t in blocked if sum(i in flags for i in range(t-9,t+1))>=8]
    alerts = []
    # A brief free tick does not create a second incident while the same
    # eight blocked ticks are still in the rolling history.
    for t in hits:
        if alerts and t-alerts[-1]['lastHit']<=3:
            alerts[-1]['lastHit'] = t
        else:
            alerts.append(dict(t=t,time=clock(t),mode=modes[t-1],lastHit=t,
                               feet=xyz(s[t].feet),dimension=s[t].dim))
    data['rolling8of10'] = alerts
    data['largeSteps'] = jumps = []
    last_pearl = None
    ordinary = []
    for t in frames:
        if used(inputs[t-1]) and s[t-1].hand=='ender_pearl':
            last_pearl = t-1
        if dxz[t]<=.72 and d3[t]<=1.5 and s[t].dim==s[t-1].dim:
            ordinary.append(t)
            continue
        event = dict(t=t,time=clock(t),before=xyz(s[t-1].feet),after=xyz(s[t].feet),
                     fromDim=s[t-1].dim,toDim=s[t].dim,d3=round(d3[t],6),xz=round(dxz[t],6))
        if s[t].dim!=s[t-1].dim:
            event['kind'] = 'dimension'
        elif last_pearl is not None and t-last_pearl<=200:
            event.update(kind='afterPearlUse',input=last_pearl)
        else:
            event['kind'] = 'review'
        jumps.append(event)
        last_pearl = None

    for point in data['waypoints']:
        a,b = point['start'],point['stop']
        distances = [math.dist(x.feet[::2],point['target']) for x in s[a:b+1]]
        point.update(before=round(distances[0],4),after=round(distances[-1],4),
                     closest=round(min(distances),4),progress=round(distances[0]-distances[-1],4))

    data['stationary'] = waits = []
    for a,b in runs(idle):
        if b-a<40:
            continue
        x,y = s[a],s[b-1]
        after_gold = a>=2 and s[a-2].hand=='gold_ingot' and used(inputs[a-2])
        kind = ('afterGoldUse' if after_gold else 'holdingGold' if x.hand=='gold_ingot'
                else 'inEnd' if x.dim=='the_end' else 'nearBlaze' if x.blazes
                else 'nearWater' if x.water else 'other')
        event = dict(window(a,b),hand=x.hand,context=kind,
                     health=[round(x.hp,3),round(y.hp,3)],water=[x.water,y.water],
                     blazes=[x.blazes,max(z.blazes for z in s[a:b]),y.blazes],
                     adultPiglins=[x.piglins,y.piglins],piglinsHoldingGold=[x.gold,y.gold])
        if x.hp!=y.hp:
            last = max(t for t in range(a+1,b) if s[t].hp!=s[t-1].hp)
            event.update(lastHealthChange=last,stableTailSeconds=(b-1-last)/20)
        if x.dim=='the_end':
            event.update(dragonPhase=[x.dragon,y.dragon])
        waits.append(event)
    nether = next((t for t in frames if s[t].dim=='the_nether'),n+1)
    data['summary'] = dict(
        ticks=n,seconds=n/20,time=clock(n),joins=len(data['joins']),credits=data['creditsTick'] is not None,
        modes=dict(Counter(modes)),movementTicks=len(move),movingModes=dict(Counter(modes[t-1] for t in move)),
        requests=data['requests'],combatPercent=round(100*modes.count('combat')/n,3),
        waypointRequests=len(data['waypoints']),
        waypointTicks=sum(p['stop']-p['start'] for p in data['waypoints']),
        waypointMovementTicks=sum(s[t].moving for p in data['waypoints']
                                  for t in range(p['start']+1,p['stop']+1)),
        collisions=span_stats(data['collisions']),blocked=span_stats(data['blocked']),
        preNetherCollisions=span_stats([r for r in data['collisions'] if r['start']<nether]),
        preNetherBlocked=span_stats([r for r in data['blocked'] if r['start']<nether]),
        rolling8of10=[r['t'] for r in alerts],observedAlarms=len(data['alarms']),
        stationary=span_stats(waits),stationaryPercent=round(100*sum(r['ticks'] for r in waits)/n,3),
        holdingGold=span_stats([r for r in waits if r['hand']=='gold_ingot']),
        afterGoldUse=span_stats([r for r in waits if r['context']=='afterGoldUse']),
        largeSteps=dict(Counter(r['kind'] for r in jumps)),
        maxOrdinaryXZ=round(max((dxz[t] for t in ordinary),default=0),6))
    data['notes'] = [
        'Frame t follows input t-1. Ranges are [start,stop). 20 fps through the first credits tick.',
        'The final tick uses the logged pre-input state after Esc for dimension comparison. No post-credits inputs.',
        'Movement requires a direction and excludes water, screens, breaking, held attack/use. Blocked = collision and XZ <0.055.',
        'Idle >=40 ticks requires no new command, held keys, screen, water or breaking, d3 <0.001 and angle sum <0.01.',
        'Contexts and pearl-use correlations are observations. They do not prove wasted time, causes, camera stability or completion.',
        'Inclusive request counts include t at each prefix end. Accepted counts and mode ticks use actual played spans.']
    return data


def check_reference(data):
    """Regression targets from the independent first-clear report, not detector input."""
    r = data['summary']
    require(data['node']=='clear' and r['ticks']==26614 and r['joins']==16
            and r['movementTicks']==4155 and r['modes']['combat']==16182 and r['movingModes']['combat']==945
            and r['requests']['inclusive']==990 and r['waypointRequests']==0
            and r['blocked']['count']==40 and r['blocked']['ticks']==165
            and r['rolling8of10']==[9634,13899,13938,21799,23749,24225]
            and (r['stationary']['count'],r['stationary']['ticks'])==(59,7904)
            and (r['holdingGold']['count'],r['holdingGold']['ticks'])==(35,4527)
            and (r['afterGoldUse']['count'],r['afterGoldUse']['ticks'])==(30,3725)
            and [e['t'] for e in data['largeSteps']]==[7224,21690,22035,24303,24382,26614]
            and [(e['start'],e['ticks']) for e in data['collisions']
                 if e['start'] in (5228,5502)]==[(5228,14),(5502,13)],
            'Reference disagreement: '+str(r))
    data['independentReferenceMatched'] = True


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('nodes',nargs='+',help='One or more saved nodes, e.g. clear head')
    args = parser.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    for key in args.nodes:
        data = measure(key)
        name = data['node']
        if name=='clear':
            check_reference(data)
        dest = OUT/(name+'.metrics.json')
        line.atomic(dest,data)
        print(dest)
        print(json.dumps(data['summary'],ensure_ascii=False))
