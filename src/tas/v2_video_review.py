"""Check the decoded MP4 against its raw recordings one frame at a time.

python -B -X utf8 src/tas/v2_video_review.py tas/line/R3-First-Clear.mp4
python -B -X utf8 src/tas/v2_video_review.py tas/continuity/<movie>.mp4
The default output is tas/continuity/video-review.json for a complete v2 film.
"""
import argparse
import csv
import html
import json
import math
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

import numpy as np
from PIL import Image

import line
import line_credits
import line_video
from desk import FF, folder_path, read, require, sha
from v2_camera_check import samples
from v2_join_review import W, H, sheets
from v2_metrics import OUT, clock, runs

WIDTH, HEIGHT = 96, 54
BLOCK = 128


def validate(movie, idx):
    """Reconstruct the exact frame/input intervals from the immutable chain."""
    start,end = idx['start'],idx['end']
    node = idx.get('node',idx['segments'][-1]['node'])
    require(idx['video']==movie.name and idx['sha256']==sha(movie)
            and idx['inputs']==movie.with_suffix('.inputs.json').name
            and idx['inputsSHA256']==sha(movie.with_suffix('.inputs.json')), 'Changed movie or tape')
    tape = read(movie.with_suffix('.inputs.json'))
    parts = list(line_video._parts(line.segments(node),start,end))
    require(len(parts)==len(idx['segments']), 'Selected chain differs from movie index')
    commands = []
    for p,row in zip(parts,idx['segments']):
        wh = line_video._check(p,commands)
        require(wh==(idx['width'],idx['height']), 'Wrong input size')
        require(all(row[k]==v for k,v in p.items() if k not in ('raw','journal','frameIndex')),
                'Source, hash or interval differs for '+p['run'])
    require(tape==dict(length=end-start,sourceStart=start,commands=commands),
            'Input sequence differs from the selected journals')
    count = end-start+1
    if 'credits' in idx:
        tail = line_credits.check_record(folder_path(parts[-1]['run']),closed=True)
        require(start==0 and tail['globalTick']==end and idx['savedThrough']==line.meta(node)['stop']
                and all(idx['credits'][k]==v for k,v in dict(tail,size=list(tail['size'])).items()
                        if k not in ('raw','frameIndex','receipt','events')), 'Unexpected credits source')
        parts.append(tail)
        count += line_credits.FRAMES
    require(count==idx['decoded'] and idx['fps']==20 and idx['durationMs']==50*count,
            'Movie duration mismatch')
    return node,parts


def blocks(path,first,limit,log=None):
    """Index raw frames in decoder order, bypassing any demuxer time offset."""
    vf = ('showinfo=checksum=0' if log else f'trim=start_frame={first}:end_frame={limit}')
    cmd = [FF,'-nostdin','-nostats','-v','info' if log else 'error','-xerror','-copyts',
           '-threads','2','-filter_threads','1','-i',path,'-map','0:v:0',
           '-vf',vf+f',scale={WIDTH}:{HEIGHT}:flags=area,format=gray','-fps_mode','passthrough',
           '-f','rawvideo','pipe:1']
    with subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=log,
                          creationflags=getattr(subprocess,'BELOW_NORMAL_PRIORITY_CLASS',0)) as p:
        for a in range(first,limit,BLOCK):
            n = min(limit-a,BLOCK)
            data = p.stdout.read(WIDTH*HEIGHT*n)
            require(len(data)==WIDTH*HEIGHT*n,f'Frame missing near {path} {a}')
            yield a,np.frombuffer(data,np.uint8).reshape((n,HEIGHT,WIDTH))
        require(not p.stdout.read(1) and p.wait()==0,'Extra frame or decode error '+str(path))


def movie_frames(movie,idx):
    frames = np.empty((idx['decoded'],HEIGHT,WIDTH),np.uint8)
    with tempfile.TemporaryFile(dir=OUT) as log:
        for a,chunk in blocks(movie,0,len(frames),log):
            frames[a:a+len(chunk)] = chunk
        log.seek(0)
        counter,unit = 0,None
        for row in log:
            if b'Parsed_showinfo' not in row:
                continue
            if b'config in time_base:' in row:
                num,den,fps,div = map(int,re.search(
                    rb'time_base: (\d+)/(\d+), frame_rate: (\d+)/(\d+)',row).groups())
                require(num and den and fps==20*div,'Invalid stream time base')
                unit = [num,den]
            if b' pts:' not in row:
                continue
            match = re.search(rb'n:\s*(\d+) pts:\s*(-?\d+).* duration:\s*(-?\d+).* s:(\d+)x(\d+)',row)
            require(match and unit,'No timestamp or duration in FFmpeg output')
            i,pts,duration,w,h = map(int,match.groups())
            require(i==counter and pts*num*20==i*den and duration*num*20==den
                    and (w,h)==(idx['width'],idx['height']),f'PTS, duration or size mismatch at {i}')
            counter += 1
        require(counter==len(frames), 'Missing decoded timestamps')
    return frames,unit


@dataclass
class Pose:
    pos: list
    yaw: float
    pitch: float
    screen: str
    dim: str
    fov: float
    turn: bool
    action: bool

    @classmethod
    def capture(cls,s,before):
        c = s.get('camera') or {}
        active = bool(s.get('breaking') or {'key.attack','key.use'}.intersection(s['held'])
                      or any(op[0] in ('hold','tap') and op[1] in ('key.use','key.attack')
                             for op in (before or {}).get('ops',())))
        return cls(c.get('pos',s['feet']),s['yaw'],s['pitch'],s['screen'],s['dimension'],
                   c.get('degrees'),bool(before and 'look' in before),active)


def mae(a,b):
    return np.abs(a.astype(np.int16)-b).mean(axis=(1,2))


def compare(idx,parts,film):
    """Also compare against the previous and following display slots."""
    n = len(film)
    errors,earlier,later = np.zeros((3,n))
    labels,poses,intervals = [],[],[]
    for part in parts:
        lo,hi = part['frames']
        a,b = part['outputFrames']
        ui = 'globalTick' in part
        require(a==len(labels)==len(poses) and hi-lo==b-a,'Noncontiguous timeline')
        for j,chunk in blocks(part['raw'],lo,hi):
            i = a+j-lo
            k = i+len(chunk)
            errors[i:k] = mae(chunk,film[i:k])
            x,y = max(i,1),min(k,n-1)
            if k>x:
                earlier[x:k] = mae(chunk[x-i:],film[x-1:k-1])
            if y>i:
                later[i:y] = mae(chunk[:y-i],film[i+1:y+1])
        labels.extend(('poem' if ui else part['node'],j) for j in range(lo,hi))
        if ui:
            poses.extend([None]*(b-a))
        else:
            f = folder_path(part['run'])
            final = line.meta(part['node'])['state']
            last = part['stop']-part['start']
            if 'credits' in idx and part['run']==idx['credits']['run']:
                last = idx['credits']['local']
                final = read(f/'credits.json')['state']
            for s,before,_ in samples(f,last,final):
                if lo<=s['t']<hi:
                    require(s['global']==len(poses)+idx['start'],'Mixed clocks at '+f.name)
                    poses.append(Pose.capture(s,before))
                if s['t']>=hi-1:
                    break
        require(len(poses)==b, 'Incorrect number of states in '+part['run'])
        if b>a:
            intervals.append(dict(node=labels[a][0],run=part['run'],first=a,limit=b,local=[lo,hi],
                                  mean=round(float(errors[a:b].mean()),6),
                                  maximum=round(float(errors[a:b].max()),6)))
    require(len(labels)==n,'Missing ending')
    earlier[0] = later[-1] = np.inf
    offset = np.flatnonzero(np.minimum(earlier,later)+.25<errors).tolist()
    return errors,earlier,later,offset,labels,poses,intervals


def assess(film,poses):
    """Look for visible single-frame flashes with and without camera motion."""
    n = len(film)
    delta,scene,span = np.zeros((3,n))
    top = film[:,1:33,2:-2]
    for a in range(1,n,BLOCK):
        b = min(n,a+BLOCK)
        delta[a:b] = mae(film[a:b],film[a-1:b-1])
        scene[a:b] = mae(top[a:b],top[a-1:b-1])
    # Compare the views bracketing each interior frame, including block edges.
    for a in range(1,n-1,BLOCK):
        b = min(n-1,a+BLOCK)
        span[a:b] = mae(top[a-1:b-1],top[a+1:b+1])
    contexts = ['start']
    for x,y in zip(poses,poses[1:]):
        if not x or not y:
            reason = 'poem'
        elif x.dim!=y.dim:
            reason = 'dimension'
        elif x.screen or y.screen:
            reason = 'screen'
        elif y.turn or abs((x.yaw-y.yaw+180)%360-180)+abs(x.pitch-y.pitch)>.2:
            reason = 'look'
        elif math.dist(x.pos,y.pos)>.025:
            reason = 'move'
        elif x.fov and y.fov and abs(x.fov-y.fov)>1:
            reason = 'fov'
        elif x.action or y.action:
            reason = 'interaction'
        else:
            reason = 'stable'
        contexts.append(reason)
    markers = {}
    for i in range(1,n):
        if scene[i]>14 and contexts[i]=='stable':
            markers[i] = 'stableScene'
        if i+1<n and min(scene[i],scene[i+1])>max(6,span[i]*1.75):
            markers[i] = 'flash' if contexts[i]==contexts[i+1]=='stable' else 'contextFlash'
    for i in np.flatnonzero((film.max(axis=(1,2))<=3) | (film.min(axis=(1,2))>=252)):
        markers[int(i)] = 'blank'
    frozen = []
    for a,b in runs(np.flatnonzero(delta[1:]==0).tolist()):
        if b-a>=39:
            frozen.append([a,b+1])
            if any(x in ('move','look') for x in contexts[a+1:b+1]):
                markers[a] = 'frozenMovement'
    return delta,scene,span,contexts,markers,frozen


def watch_page(movie,folder,summary,joins,windows):
    """A local 1x reviewer. The source movie is read directly by the video tag."""
    path = quote(Path(os.path.relpath(movie,folder)).as_posix())
    reasons = dict(stableScene='视角平稳时画面变化',flash='单帧闪变',contextFlash='动作中闪变',
                   blank='暗场或亮场',checkAlignment='检查帧位置',frozenMovement='移动中画面静止')
    def item(i,title):
        return (f'<button data-frame="{i}"><b>{clock(i)}</b> {html.escape(title)}'
                f' <small>#{i}</small></button>')
    changes = ''.join(item(r['frame'],r['source']) for r in joins)
    flags = ''.join(item(w['peak'],reasons[w['reason']]) for w in windows)
    template = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>R3 · 原速复核</title>
<style>
*{box-sizing:border-box}body{margin:auto;background:#10161e;color:#e6edf4;font:16px/1.6 "Microsoft Yahei",sans-serif;
max-width:1700px;padding:3vw}main{display:grid;grid-template-columns:minmax(0,1fr) 355px;gap:24px}
header{color:#6edbc4;letter-spacing:.05em;font-weight:bold}video{width:100%;background:black;aspect-ratio:16/9;display:block}
button{border:1px solid #35485d;border-radius:5px;color:inherit;background:#1b2736;padding:9px;cursor:pointer;font:inherit}
aside button{width:100%;text-align:left;font-size:14px;margin:2px 0}button:hover,button:focus{border-color:#6edbc4}
small,p{color:#a8b7cb}small{float:right}b,output{font:16px Consolas,monospace;color:#6edbc4}
aside{overflow:auto;max-height:78vh;padding-right:10px}summary{cursor:pointer;color:#ffbc83;padding:6px}
nav{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:15px}output{margin-left:auto}
@media(max-width:950px){main{display:block}aside{max-height:none}}
</style>
<header>MINECRAFT　/　R3　　原速复核　·　NODE</header>
<h2>连续播放与逐帧定位</h2>
<main><section>
<video id="film" src="MOVIE" controls preload="metadata"></video>
<nav><button id="start">从头原速播放</button><button id="back">前一帧</button><button id="next">后一帧</button>
<button id="resume">继续原速播放</button><output id="position"></output></nav>
<p>原文件共 COUNT 帧，20 帧/秒。选取接点或标记，可从前 1 秒原速回看。逐帧按钮会暂停播放器。显示帧号按视频时间估算，精确数据见 frames.csv。</p>
<p>标记供人眼复核。游戏内光照、粒子、交互、切屏和诗文开场也可能触发。这里没有改动原片。</p>
</section>
<aside><details open><summary>续段首个展示帧及诗文</summary>JOINS</details>
<details open><summary>需要复看的窗口</summary>FLAGS</details></aside></main>
<script>
const v=document.querySelector('video'), pos=document.querySelector('output'), last=COUNT-1;
function cursor(){return Math.round(Math.min(last,Math.floor(v.currentTime*20+.001)))}
function seek(i){v.currentTime=(Math.min(last,Math.max(0,i))+.05)/20}
function play(i){if(i!==undefined)v.currentTime=Math.max(0,i/20);v.playbackRate=1;v.play()}
document.querySelector('#start').onclick=()=>play(0);
document.querySelector('#back').onclick=()=>{v.pause();seek(cursor()-1)};
document.querySelector('#next').onclick=()=>{v.pause();seek(cursor()+1)};
document.querySelector('#resume').onclick=()=>play();
document.querySelectorAll('button[data-frame]').forEach(b=>b.onclick=()=>play(Number(b.dataset.frame)-20));
function draw(){pos.value='#'+cursor()+'   '+v.currentTime.toFixed(2)+' s';requestAnimationFrame(draw)}draw();
</script></html>"""
    page = (template.replace('COUNT',str(summary['frames'])).replace('JOINS',changes).replace('FLAGS',flags)
            .replace('NODE',html.escape(summary['node'])).replace('MOVIE',html.escape(path)))
    (folder/'watch.html').write_text(page,encoding='utf8')


def review(movie):
    idx = read(movie.with_suffix('.index.json'))
    node,parts = validate(movie,idx)
    OUT.mkdir(exist_ok=True,parents=True)
    stem = 'video-review' if node.startswith('v2-') and 'credits' in idx else movie.stem+'.video-review'
    folder = OUT/stem
    folder.mkdir(exist_ok=True)
    film,unit = movie_frames(movie,idx)
    errors,left,right,offset,labels,poses,intervals = compare(idx,parts,film)
    delta,scene,span,contexts,markers,frozen = assess(film,poses)
    for i in offset+np.flatnonzero(errors>1).tolist():
        markers[i] = 'checkAlignment'
    def row(i):
        return dict(frame=i,time=clock(i),source=labels[i][0],local=labels[i][1],
                    mae=round(float(errors[i]),6),scene=round(float(scene[i]),3),context=contexts[i],
                    nextContext=contexts[i+1] if i+1<len(film) else None,reason=markers.get(i))
    candidates = [row(i) for i in sorted(markers)]
    joins = [row(p['first']) for p in intervals[1:]]
    with (folder/'frames.csv').open('w',encoding='utf8',newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['outputFrame','ms','node','localFrame','mae','maeAtPrevSlot','maeAtNextSlot',
                         'delta','sceneDelta','bracketDelta','context','flag'])
        for i,(name,local) in enumerate(labels):
            writer.writerow([i,i*50,name,local]+[round(float(x[i]),6) if np.isfinite(x[i]) else ''
                for x in (errors,left,right,delta,scene,span)]+[contexts[i],markers.get(i,'')])
    panels,windows = [],[]
    for item in candidates:
        i = item['frame']
        if windows and i-windows[-1]['last']<=4 and item['reason']==windows[-1]['reason']:
            w = windows[-1]
            w['last'] = i
            if scene[i]>scene[w['peak']]:
                w['peak'] = i
        else:
            windows.append(dict(first=i,last=i,peak=i,reason=item['reason']))
    for w in windows:
        item = row(w['peak'])
        i = item['frame']
        desc = (f"{item['time']}   #{i}   [{w['first']}–{w['last']}]   {item['source']}   {item['reason']}     "
                f"{item['context']} / {item['nextContext']}     Δ {item['scene']:.2f}")
        panels.append((desc,[Image.fromarray(film[j]).resize((W,H)) if 0<=j<len(film) else None
                            for j in range(i-2,i+4)]))
    images = sheets(panels,folder,'check',node+'   |   成片灰度复核    各列间隔 0.05 秒，标记项需结合输入判断',
                    ['−2','−1','标记帧','+1','+2','+3'])
    maximum = int(np.argmax(errors))
    summary = dict(node=node,frames=len(film),fps=20,time=clock(len(film)),worldFrames=idx['end']-idx['start']+1,
                   poemFrames=idx.get('credits',{}).get('frames',[0,0])[1],timeBase=unit,
                   ptsVerified=True,inputsVerified=True,sourceHashesVerified=True,
                   peakMAE=round(float(errors[maximum]),6),peakFrame=maximum,
                   meanMAE=round(float(errors.mean()),6),offsetWarnings=offset,
                   alignmentPassed=not offset and float(errors[maximum])<=1,
                   reviewFrames=len(candidates),reviewWindows=len(windows),frozen=frozen)
    watch_page(movie,folder,summary,joins,windows)
    report = dict(summary=summary,video=movie.name,sha256=idx['sha256'],indexSHA256=sha(movie.with_suffix('.index.json')),
                  inputsSHA256=idx['inputsSHA256'],intervals=intervals,firstFrames=joins,review=candidates,
                  windows=windows,evidence=[stem+'/'+x for x in ['frames.csv','watch.html']+images],
                  notes=['Full stream including any credits, consecutive native timestamps, no skipping or output resampling.',
                         'FFmpeg area grayscale 96x54 mean absolute errors on a 0..255 scale. Each raw frame is compared to its expected output slot.',
                         'Check MAE above 1 or a neighbor better by more than 0.25. Identical static frames cannot identify a one-tick offset.',
                         'Upper scene crop avoids most of hand and HUD. Stable excludes screens, dimension changes, look or action input, >0.2 degree turn, >0.025 movement and >1 degree measured FOV change.',
                         'Stable-scene change >14, blink if both changes >6 and >1.75 times the bracket change. Frozen intervals use at least 40 identical gray frames.',
                         'Each review window shows one peak. Same-reason markers up to four frames apart are grouped. Window last is inclusive.',
                         'Review candidates include in-game lighting, particles, effects and input changes. Alignment is distinct from visual continuity.',
                         'Frame numbers and clocks refer to output slots. This is a decoded inspection, not a claim of real-time viewing.'])
    dest = OUT/(stem+'.json')
    line.atomic(dest,report)
    print(dest,flush=True)
    print(json.dumps(summary,ensure_ascii=False),flush=True)
    require(summary['alignmentPassed'],'Review alignment warnings in '+str(dest))
    return report


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('movie',type=Path)
    review(cli.parse_args().movie.resolve())
