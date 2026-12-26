"""Read-only contact sheets from selected raw frames and a first-action audit.

python -B -X utf8 src/tas/v2_join_review.py v2-open2
Companion audits: line_audit.py, v2_camera_check.py, v2_metrics.py.
"""
import argparse
import json
import math
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import line
from desk import FF, folder_path, require, sha
from line_audit import source
from v2_camera_check import angle, scan
from v2_compare import BG, GREEN, ORANGE, SOFT, TXT, label
from v2_metrics import OUT, clock, runs

W, H = 224, 126


def decode(segment, indices):
    """Count raw frames, never seek a fragmented recording by timestamp."""
    movie = Path(segment['video'])
    n = segment['end']-segment['base']
    require(movie.is_file() and (movie.parent/'result.json').is_file(),
            'Please wait for this recording to be closed: '+movie.parent.name)
    frames = sorted(set(i for i in indices if 0<=i<=n))
    select = '+'.join(f'between(n,{a},{b-1})' for a,b in runs(frames))
    vf = f"select='{select}',scale={W}:{H}:flags=area,format=rgb24"
    cmd = [FF,'-nostdin','-v','error','-xerror','-threads','2','-filter_threads','1',
           '-i',movie,'-map','0:v:0','-vf',vf,'-fps_mode','passthrough',
           '-frames:v',str(len(frames)),'-f','rawvideo','pipe:1']
    result = {}
    with subprocess.Popen(cmd, stdout=subprocess.PIPE,
                          creationflags=getattr(subprocess,'BELOW_NORMAL_PRIORITY_CLASS',0)) as p:
        for i in frames:
            data = p.stdout.read(W*H*3)
            require(len(data)==W*H*3,f'Missing frame {i} of {movie}')
            result[i] = Image.frombytes('RGB',(W,H),data)
        require(not p.stdout.read(1) and p.wait()==0,'Error decoding '+str(movie))
    return result


def focus(s):
    """Camera location may enter water one tick before the player flag does."""
    c = s.get('camera')
    if not c:
        return dict(water=s['water'])
    rel = [math.floor(x)-math.floor(y) for x,y in zip(c['pos'],s['feet'])]
    block = next((b[-1] for b in s['nearbyBlocks'] if b[:3]==rel),None)
    return dict(water=s['water'],cameraCell=rel,recordedBlock=block,degrees=c['degrees'])


def overlays(parent):
    """Inspect the saved player, never the active JVM copy."""
    data = source.nbt(line.node(parent)/'world/level.dat')['Data']
    return {k:data.get('Player',{}).get(k) for k in ('Fire','PortalCooldown','HurtTime')}


def actions(segment, extras):
    """Check actual frame i+1 against input i, including first use after loading."""
    f = folder_path(segment['run'])
    n = segment['end']-segment['base']
    last = segment['last'][-1]
    found, notes, errors = {},{},[]
    requested = 0
    peak = None
    with (f/'states.jsonl').open('rb') as states, (f/'inputs.jsonl').open('rb') as journal:
        s = json.loads(next(states))
        for i in range(n):
            a = json.loads(next(journal))
            u = json.loads(next(states)) if i+1<n else last
            require(s['t']==a['t']==i and u['t']==i+1, 'Input/capture mismatch')
            if i in extras:
                notes[i] = focus(s)
            keys = [op[1][4:] for op in a.get('ops',()) if op[0] in ('tap','hold')
                    and (op[0]=='tap' or op[2]) and op[1] in ('key.attack','key.use','key.jump')]
            if 'look' in a:
                keys.append('look')
                requested += 1
            yaw,pitch = a.get('look',(s['yaw'],s['pitch']))
            expected = dict(yaw=yaw,pitch=pitch)
            camera = u.get('camera')
            error = angle(expected,camera) if camera else None
            if error is not None:
                peak = max(peak or 0,error)
            if error is not None and error>.05:
                errors.append(dict(frame=u['global'],error=error,requested=a.get('look'),
                                   screen=u['screen'],dimensionChange=s['dimension']!=u['dimension']))
            for key in keys:
                if key not in found:
                    found[key] = dict(localInput=i,inputTick=s['global'],frame=u['global'],
                        hand=s['hand'],resultHand=u['hand'],input=a,priorTarget=s['hit'],
                        targetAfter=u.get('hit'),feet=s['feet'],resultFeet=u['feet'],
                        requestedOrPrior=[yaw,pitch],camera=[camera['yaw'],camera['pitch']] if camera else None,
                        error=error,ground=[s['ground'],u['ground']])
            s = u
    return dict(requests=requested,errors=errors,peakError=peak,first=found),notes


def diff(a,b):
    # Lower right contains the held item. Compare the upper scenery separately.
    d = np.abs(np.asarray(a,dtype=np.int16)-np.asarray(b,dtype=np.int16))
    scene = d[3:74,4:-4]
    return dict(mean=round(float(d.mean()),3),scene=round(float(scene.mean()),3),
                changedPct=round(100*float((scene.max(axis=2)>18).mean()),2),
                hand=round(float(d[74:,140:].mean()),3))


def sheets(rows,folder,stem,title,columns):
    perpage = 6
    files = []
    for start in range(0,len(rows),perpage):
        group = rows[start:start+perpage]
        page = Image.new('RGB',(32+(W+4)*len(columns),84+(H+38)*len(group)),BG)
        d = ImageDraw.Draw(page)
        label(d,16,23,title,19,TXT,'bold')
        label(d,page.width-22,23,f'{start+1:02d} - {start+len(group):02d} / {len(rows):02d}',
              18,SOFT,'mono',True)
        for x,name in enumerate(columns):
            label(d,16+(W+4)*x,56,name,16,(ORANGE if '重叠' in name else GREEN),'bold')
        for y,(caption,frames) in enumerate(group):
            top = 74+(H+38)*y
            label(d,16,top+12,caption,16,SOFT)
            for x,frame in enumerate(frames):
                if frame:
                    page.paste(frame,(16+(W+4)*x,top+30))
        file = folder/f'{stem}-{len(files)+1:02d}.jpg'
        page.save(file,quality=95,subsampling=0)
        files.append(file.name)
    return files


def review(name):
    name = line.resolve(name)
    folder = OUT/(name+'.review')
    folder.mkdir(exist_ok=True,parents=True)
    cam = scan(name)
    checks, clips, details, interactions, special, events = [],[],[],[],[],[]
    prior = prior_frame = None
    for segment in cam['segments']:
        base,n = segment['base'],segment['end']-segment['base']
        flags = [x for x in cam['review']+cam['context'] if x['run']==segment['run']
                 and (not x.get('context') or 'degree_step' in x['reasons'])]
        extra = {x['frame']+j for x in flags for j in range(-2,4)}
        trial,observations = actions(segment,extra)
        trial.update(run=segment['run'],base=base,node=segment['node'])
        details.append(trial)
        wanted = set(range(9)) | {n} | extra
        for key in ('use','attack','jump'):
            if key in trial['first']:
                i = trial['first'][key]['localInput']
                wanted.update([i,i+1])
        shots = decode(segment,wanted)
        for x in flags:
            i = x['frame']
            special.append((f"t{x['t']}   {x['time']}    {segment['node']}    "+', '.join(x['reasons']),
                            [shots.get(i+j) for j in range(-2,4)]))
            events.append(dict(t=x['t'],reasons=x['reasons'],context=x.get('context'),
                               observations={base+j:observations[j] for j in range(i-2,i+4) if j in observations}))
        if prior:
            join = cam['joins'][len(checks)]
            changes = []
            for i,s in enumerate(segment['first']):
                changes.append(dict(i=i,vsParent=diff(prior_frame,shots[i]),
                    vsPrev=diff(shots[i-1],shots[i]) if i else None,look=(s['before'] or {}).get('look'),
                    angle=round(angle(prior,s),4),move=round(math.dist(prior['feet'],s['feet']),5)))
            checks.append(dict(t=base,fromNode=join['parent'],toNode=segment['node'],
                               checks=join['checks'],saved=overlays(join['parent']),changes=changes))
            c = changes[1]
            desc = f"t{base}   {clock(base)}    {join['parent']}   →   {segment['node']}"
            desc += f"       +1 帧转角和 {c['angle']:.2f}°     位移 {c['move']:.3f} 格     上部平均色差 {c['vsParent']['scene']:.2f} / 255"
            clips.append((desc,[prior_frame]+[shots.get(i) for i in range(9)]))
        row,labels = [],[]
        for key in ('use','attack','jump'):
            op = trial['first'].get(key)
            i = op['localInput'] if op else None
            labels.append('t'+str(base+i) if op else '—')
            row.extend([shots[i],shots[i+1]] if op else [None,None])
        interactions.append((f"{trial['node']}    首次使用 / 攻击 / 起跳键     "+'   /   '.join(labels),row))
        prior,prior_frame = segment['last'][-1],shots[n]
    files = sheets(clips,folder,'joins',name+'   |   接点原片帧    续段 0 仅用于核对，成片从 +1 接续',
                   ['上段末帧','续段 0 · 重叠']+[f'+{i}' for i in range(1,9)])
    files += sheets(interactions,folder,'actions',name+'   |   首次动作    输入刻对应动作前一帧，空白表示该段未发出此按键',
                    ['使用前','使用后','攻击前','攻击后','按跳前','按跳后'])
    files += sheets(special,folder,'events',name+'   |   镜头待复核帧与视场角变化',
                    ['−2','−1','标记帧','+1','+2','+3'])
    report = dict(node=name,sha256=sha(line.node(name)/'checkpoint.json'),summary=cam['summary'],
                  joins=checks,actions=details,events=events,files=files,
                  notes=['All raw decoded frames are reduced to 224x126. Only selected segment prefixes are used.',
                         'i=0 overlaps the previous endpoint and is excluded from the film.',
                         'scene is mean absolute RGB difference over x[4,220) y[3,74). Brightness and particles can also change.',
                         'changedPct uses max channel difference >18. hand includes the lower right HUD.',
                         'Action checks compare frame i+1 with input i or preceding pose. priorTarget precedes look commands.',
                         'Jump records a button press. It need not lift the player immediately.'])
    line.atomic(folder/'review.json',report)
    print(folder,'joins',len(checks),'requested looks',sum(t['requests'] for t in details),
          'angle exceptions',sum(len(t['errors']) for t in details),'events',len(events))
    for j in checks:
        c = j['changes'][1]
        print(j['t'],j['toNode'],'angle',c['angle'],'+1',c['vsParent'],
              'scene 0..8',[v['vsParent']['scene'] for v in j['changes']])


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('node')
    review(cli.parse_args().node)
