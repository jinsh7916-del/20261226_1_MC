"""Read captured camera telemetry without launching or changing a game.

python -B -X utf8 src/tas/v2_camera_check.py --experiments
python -B -X utf8 src/tas/v2_camera_check.py <checkpoint> [<checkpoint> ...]
"""
import argparse
import csv
import json
import math
from collections import Counter, deque

import line
from desk import folder_path, read, require
from v2_metrics import OUT, clock, runs, used


EXPERIMENTS = dict(
    portalRaw='20261226-164027-640702-line-portal',
    portalEarly='20261226-164104-573054-line-portal',
    surfaceRaw='20261226-164146-505270-line-surface',
    surfaceRestored='20261226-164204-489726-line-surface',
    portalCheckpoint='20261226-164222-729441-line-lab-portal')
LENS = ('fovPrev','fov','eyePrev','eye')
PHYSICS = ('dimension','feet','serverFeet','velocity','yaw','pitch','ground','serverGround',
           'held','serverInv','serverSelected','serverHealth','serverFood','serverTick')
DETAIL = ('global','t','serverTime','serverTick','framesRecorded','worldTime','dimension',
          'feet','serverFeet','yaw','pitch','eye','velocity','ground','serverGround','held',
          'sprinting','sneaking','water','hand','selected','serverSelected','screen','serverHealth')


def capture(s, before, after):
    """Input at local i-1 produced frame i. At a restart, frame 0 has no input."""
    return dict({k:s.get(k) for k in DETAIL},camera=s.get('camera'),before=before,after=after)


def samples(folder, n, final):
    """Only the selected prefix, even if the original instance ran beyond it."""
    config = read(folder/'line-run.json')
    previous = None
    with (folder/'frames.csv').open(encoding='ascii',newline='') as csvfile, \
            (folder/'states.jsonl').open('rb') as states, (folder/'inputs.jsonl').open('rb') as journal:
        index = csv.DictReader(csvfile)
        for i in range(n+1):
            frame = next(index,None)
            s = json.loads(next(states)) if i<n else final
            r = json.loads(next(journal)) if i<n else None
            t = config['base']+i
            require(frame and int(frame['frame'])==int(frame['tick'])==i and int(frame['ms'])==i*50
                    and s['t']==i and s['global']==t and s['framesRecorded']==i+1
                    and s['serverTick']==i+config['warmup'] and s['serverTime']==t+70
                    and (r is None or r['t']==i), f'Frame/clock mismatch {folder.name} {i}')
            c = s.get('camera')
            if c:
                require(c['global']==t and c['frame']==i, f'Camera index mismatch {folder.name} {i}')
            yield s,previous,r
            previous = r


def angle(a,b):
    return abs((a['yaw']-b['yaw']+180)%360-180)+abs(a['pitch']-b['pitch'])


def difference(a,b):
    p,q = a.get('camera'),b.get('camera')
    d = dict(client=math.dist(a['feet'],b['feet']),server=math.dist(a['serverFeet'],b['serverFeet']),
             rotation=angle(a,b),age=b['serverTime']-a['serverTime'],
             changedVelocity=a['velocity']!=b['velocity'],changedGround=a['ground']!=b['ground'])
    if p and q:
        d.update(camera=math.dist(p['pos'],q['pos']),lens={k:q[k]-p[k] for k in LENS},
                 degrees=q['degrees']-p['degrees'],cameraRotation=angle(p,q))
    return d


def checkpoint_end(m):
    f = folder_path(m['run'])
    i = m['stop']-m['base']
    with (f/'inputs.jsonl').open('rb') as journal:
        for _ in range(i):
            row = next(journal)
    return capture(m['state'],json.loads(row) if i else None,None)


def experiments():
    rows = {}
    files = {}
    for label,run in EXPERIMENTS.items():
        f = folder_path(run)
        cfg,result = read(f/'line-run.json'),read(f/'result.json')
        require(result['reason']=='stop' and result['ticks']>=8, 'Incomplete experiment '+run)
        parent = line.meta(cfg['parent'])
        old = checkpoint_end(parent)
        rows[label] = r = list(samples(f,result['ticks'],result['state']))
        require(old['global']==cfg['base'] and r[0][0]['serverTick']==0,'Bad experiment origin')
        files[label] = dict(run=run,parent=cfg['parent'],parentRun=parent['run'],mod=read(f/'run.json')['mod'],
            raw=str(f/'window.mp4'),parentEnd=old,restoredDelta=difference(old,r[0][0]),
            first=[capture(*v) for v in r[:9]],last=capture(*r[-1]),
            fovDegrees=[v[0]['camera']['degrees'] for v in r[:9]],
            eyeHeights=[v[0]['camera']['eye'] for v in r[:9]],
            first8MaxFeetDelta=max(math.dist(old['feet'],v[0]['feet']) for v in r[:9]),
            maxFovDegrees=max(v[0]['camera']['degrees'] for v in r))
    comparisons = []
    for left,right in [('portalRaw','portalEarly'),('surfaceRaw','surfaceRestored'),
                       ('portalEarly','portalCheckpoint')]:
        x,y = rows[left],rows[right]
        n = min(len(x),len(y))
        offset = y[0][0]['serverTime']-x[0][0]['serverTime']
        checks = {k:all(a[0][k]==b[0][k] for a,b in zip(x,y)) for k in PHYSICS}
        checks.update(inputs=all(a[1]==b[1] for a,b in zip(x,y)),
                      ageOffsetConstant=all(b[0]['serverTime']-a[0]['serverTime']==offset for a,b in zip(x,y)))
        comparisons.append(dict(a=left,b=right,frames=n,inputs=n-1,worldTimeOffset=offset,
                                checks=checks,allMatch=all(checks.values()),
                                mismatchFrames={k:[i for i in range(n) if x[i][0][k]!=y[i][0][k]]
                                                for k in PHYSICS if not checks[k]}))
    # lab-portal is the t8 checkpoint of the earlier test. Compare its true
    # continuous continuation and the reloaded continuation without retiming.
    lab = line.meta('lab-portal')
    require(lab['run']==EXPERIMENTS['portalEarly'],'Different lab parent')
    i = lab['stop']-lab['base']
    control = [capture(*v) for v in rows['portalEarly'][i:i+9]]
    return dict(cases=files,pairs=comparisons,labContinuous=control,
        notes=['First arrays contain local 0 (overlapping restore) followed by frames 1..8.',
               'before is the executed input producing the frame. after is the next input.',
               'Old checkpoints have no camera telemetry. Player eye is not a rendered camera.',
               'portalEarly still captured invalid frame 0. Frames 1..8 were fixed.',
               'portalCheckpoint starts eight world ticks later. The same local inputs were repeated.',
               'labContinuous starts at the saved lab-portal frame. Its following movement begins immediately.',
               'The reloaded lab run has eight recorded idle inputs before this movement.'])


def count_pearls(s):
    return sum(n for _,item,n,_ in s['serverInv'] if item=='ender_pearl')


def scan(name):
    """Check the exact visual sequence. Inspect overlapping restore frames separately."""
    name = line.resolve(name)
    parts = line.segments(name)
    require(parts,'No recorded prefix')
    segments,joins,review,context,jumps,missing = [],[],[],[],[],[]
    metrics = Counter()
    low,high = {},{}
    prior = None
    pearl = None
    credits = None
    for part in parts:
        f = folder_path(part['run'])
        base = part['start']
        meta = line.meta(part['node'])
        n = part['stop']-base
        final = meta['state']
        if (f/'credits.json').is_file():
            receipt = read(f/'credits.json')
            if receipt['local']<=n:
                # The pre-input journal at the same tick contains the post-Esc
                # position. The first on-film credits frame is still in the End.
                n,final = receipt['local'],receipt['state']
                credits = dict(t=base+n,time=clock(base+n),dimension=final['dimension'],
                               uiFrames=receipt['frames'])
                if part['stop']>base+n:
                    with (f/'states.jsonl').open('rb') as log:
                        for _ in range(n+1):
                            row = next(log)
                    after = json.loads(row)
                    require(after['global']==base+n,'Credits clock mismatch')
                    credits.update(postEscDimension=after['dimension'],postEscFeet=after['feet'])
        start,tail = [],deque(maxlen=9)
        entry = dict(run=f.name,fromNode=line.meta(part['node'])['config']['parent'],
                     node=part['node'],base=base,end=base+n,first=start,video=str(f/'window.mp4'))
        segments.append(entry)
        for s,before,after in samples(f,n,final):
            t,i = s['global'],s['t']
            c = s.get('camera')
            if i<=8:
                start.append(capture(s,before,after))
            if i>=n-8:
                tail.append(capture(s,before,after))
            if base and i==0:
                require(prior['global']==t,'Gap between camera segments')
                initial = difference(prior,s)
                flags = []
                if max(initial['client'],initial['server'])>1e-5 or initial['rotation']>.01 or initial['age']:
                    flags.append('restore_pose_or_clock')
                if 'camera' in initial:
                    if initial['camera']>.001 or abs(initial['degrees'])>.05 or initial['cameraRotation']>.01:
                        flags.append('restore_projection')
                    if max(map(abs,initial['lens'].values()))>1e-5:
                        flags.append('restore_filter')
                if c and (c['fov']<.8 or c['eye']<=0 or c['degrees']<1 or abs(c['delta']-1)>.0001):
                    flags.append('invalid_restore_frame')
                joins.append(dict(t=t,time=clock(t),parent=entry['fromNode'],fromRun=segments[-2]['run'],
                                  toRun=f.name,restore=initial,checks=flags,
                                  measured='camera' in initial,origin=c and c['origin']))
                continue
            if base and i==1:
                joins[-1]['firstShown'] = difference(prior,s)
            require(metrics['frames']==t,'Skipped or repeated displayed frame')
            metrics['frames'] += 1
            if not c:
                missing.append(t)
            else:
                metrics['cameraFrames'] += 1
                for k in ('fov','eye','degrees','delta'):
                    low[k] = min(low.get(k,c[k]),c[k])
                    high[k] = max(high.get(k,c[k]),c[k])
            changed = prior and prior['dimension']!=s['dimension']
            event = None
            if prior:
                if before and used(before) and prior['hand']=='ender_pearl':
                    pearl = (t-1,count_pearls(prior))
                horizontal = math.dist(prior['feet'][::2],s['feet'][::2])
                distance = math.dist(prior['feet'],s['feet'])
                if changed or horizontal>.72 or distance>1.5:
                    event = dict(t=t,time=clock(t),run=f.name,frame=i,
                                 source=prior['dimension'],target=s['dimension'],
                                 feet=s['feet'],fromFeet=prior['feet'],xz=horizontal,distance=distance)
                    if changed:
                        event.update(kind='dimension')
                    elif pearl and t-pearl[0]<=200 and count_pearls(s)<pearl[1]:
                        event.update(kind='pearl',inputTick=pearl[0],before=pearl[1],after=count_pearls(s))
                    else:
                        event.update(kind='review')
                    if c and prior.get('camera'):
                        event['cameraDistance'] = math.dist(c['pos'],prior['camera']['pos'])
                    jumps.append(event)
                    pearl = None
                if angle(s,prior)>40:
                    metrics['turnsOver40Degrees'] += 1
            if c:
                p = prior and prior.get('camera')
                flags = []
                expected = list(s['feet'])
                expected[1] += c['eyePrev']+c['delta']*(c['eye']-c['eyePrev'])
                offset = math.dist(c['pos'],expected)
                if offset>.02:
                    flags.append('camera_off_player')
                if angle(c,s)>.2:
                    flags.append('camera_angle')
                if abs(c['delta']-1)>.0001:
                    flags.append('interpolation')
                if c['fov']<.8 or c['fov']>1.5 or c['degrees']<1:
                    flags.append('fov_range')
                if abs(c['eye']-c['eyeTarget'])>.3:
                    flags.append('eye_target')
                if p:
                    if abs(c['degrees']-p['degrees'])>9:
                        flags.append('degree_step')
                    if abs(c['fov']-p['fov'])>.13:
                        flags.append('fov_step')
                    if abs(c['eye']-p['eye'])>.25:
                        flags.append('eye_step')
                    if abs(p['eye']-c['eyePrev'])>.001 or abs(p['fov']-c['fovPrev'])>.001:
                        flags.append('filter_discontinuity')
                    if not event and (math.dist(p['pos'][::2],c['pos'][::2])>.72
                                      or math.dist(p['pos'],c['pos'])>1.5):
                        flags.append('camera_jump')
                if flags:
                    sample = dict(t=t,time=clock(t),run=f.name,frame=i,reasons=flags,
                                  offset=offset,before=before,feet=s['feet'],camera=c,previous=p)
                    # Keep fluid transitions, deliberate stance changes and loading
                    # frames visible in the evidence. They have different causes.
                    if changed or s['screen'] in ('DownloadingTerrainScreen','CreditsScreen'):
                        sample['context'] = s['screen'] or 'dimension'
                    elif p and (s['water'] or prior['water']) and set(flags) <= {
                            'degree_step','eye_target','eye_step','camera_jump'}:
                        sample['context'] = 'water'
                    elif p and (abs(c['eyeTarget']-p['eyeTarget'])>.2 or s['sneaking']) and set(flags) <= {
                            'eye_target','eye_step','camera_jump'}:
                        sample['context'] = 'posture'
                    (context if 'context' in sample else review).append(sample)
            prior = s
        entry['last'] = list(tail)
        if credits:
            break
    missed = [list(r) for r in runs(missing)]
    summary = dict(node=name,frames=metrics['frames'],cameraFrames=metrics['cameraFrames'],
                   joins=len(joins),measuredJoins=sum(j['measured'] for j in joins),
                   flaggedJoins=[j['t'] for j in joins if j['checks']],
                   reviewFrames=len(review),contextFrames=len(context),steps=dict(Counter(e['kind'] for e in jumps)),
                   turnsOver40Degrees=metrics['turnsOver40Degrees'],credits=credits,minimum=low,maximum=high)
    return dict(summary=summary,joins=joins,missingRanges=missed,review=review,context=context,
                steps=jumps,segments=segments,
                notes=['A frame follows its before input. First and last arrays include both boundaries.',
                       'Overlapping restore frame 0 is checked separately. Frame 1 follows the parent frame in the film.',
                       'Missing camera values on earlier builds are unknown, not zero. Missing ranges are half open.',
                       'Screen transitions and water or posture changes are listed separately. Look inputs and sprints are retained.',
                       'Review thresholds: FOV jump >9 deg or factor >0.13, eye jump >0.25, position residual >0.02 block.',
                       'Large steps: XZ >0.72 or XYZ >1.5. Pearl labels require use and an inventory decrement.',
                       'Post-Esc respawn at the frozen credits tick appears only in credits.postEscDimension.',
                       'These are logged projections and frame-index checks. Pixel verification is independent.'])


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('nodes',nargs='*')
    cli.add_argument('--experiments',action='store_true')
    args = cli.parse_args()
    OUT.mkdir(exist_ok=True,parents=True)
    if args.experiments or not args.nodes:
        data = experiments()
        path = OUT/'camera-experiments.json'
        line.atomic(path,data)
        print(path)
        for label,case in data['cases'].items():
            print(label,'FOV',case['fovDegrees'],'eye',case['eyeHeights'])
    for node in args.nodes:
        data = scan(node)
        path = OUT/(data['summary']['node']+'.camera.json')
        line.atomic(path,data)
        print(path)
        print(json.dumps(data['summary'],ensure_ascii=False))
