"""Render a separate, silent, annotated A/B film. Never edits either master.

Camera only: python -B -X utf8 src/tas/v2_compare.py
Full: python -B -X utf8 src/tas/v2_compare.py --node v2-clear --video NEW.mp4 --ticks A B C D E
The five NEW global state ticks correspond to old 5228 5502 9634 13938 24225.
"""
import argparse
import json
import math
import os
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import line
from desk import FF, ROOT, ensure_ffmpeg, folder_path, read, require, sha, write
from v2_camera_check import EXPERIMENTS
from v2_metrics import OUT, clock, read_chain


MASTER = ROOT/'tas/line/R3-First-Clear.mp4'
MASTER_SHA = 'af0cb40f3ad442fbd57488c42a1f6d47e2cf9773644297b8da3f5da276b86364'
TESTS = [('portal','portalRaw','portalEarly','末地门框','观察门框在重登后的大小和位置'),
         ('surface','surfaceRaw','surfaceRestored','草坡与树林','先看树干大小，再看起跳和疾跑时的视场变化')]
MOTION = [(5228,'主世界上坡','留意爬坡时哪里发生侧向碰撞'),
          (5502,'沿岸转弯','观察绕障碍后的横向移动'),
          (9634,'下界通道','观察到墙后何时松开前进键'),
          (13938,'下界低顶','留意脚前的砖与头顶净空'),
          (24225,'要塞回程','观察抵达墙边到低头下挖的衔接')]
W,H = 1728,972
FW,FH = 800,450
FPS = 20
BG,TOP,TXT,SOFT,FAINT = '#0e141c','#19232e','#f1f5fa','#bcc9d8','#394654'
ORANGE,GREEN = '#ffb875','#69e3c5'
FONTROOT = Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'


@lru_cache(None)
def font(pt,face='regular'):
    path = {'regular':'msyh.ttc','bold':'msyhbd.ttc','mono':'consolab.ttf'}[face]
    return ImageFont.truetype(str(FONTROOT/path),pt)


def label(draw,x,y,text,pt,color=TXT,face='regular',right=False,maxWidth=None):
    f = font(pt,face)
    if maxWidth:
        require(draw.textlength(text,font=f)<=maxWidth,'Caption too long: '+text)
    draw.text((x,y),text,font=f,fill=color,anchor='rm' if right else 'lm')


def frames(movie,a,b):
    """Decode the exact [a,b) frame interval, using 20 fps input time only for masters."""
    require(0<=a<b and movie.is_file(),f'Invalid source interval {movie} {a}..{b}')
    # Fragmented GL recordings may start at a nonzero PTS. For those clips
    # always count frames from zero. Exported CFR masters can seek to tick a.
    cmd = [FF,'-nostdin','-v','error','-xerror','-threads','3']
    raw = movie.name=='window.mp4'
    if not raw:
        cmd += ['-ss',f'{a/FPS:.2f}']
    cmd += ['-i',movie,'-map','0:v:0','-vf',
            ('trim=start_frame='+str(a)+',' if raw else '')+'format=rgb24',
            '-fps_mode','passthrough','-frames:v',str(b-a),'-f','rawvideo','pipe:1']
    with subprocess.Popen(cmd,stdout=subprocess.PIPE) as proc:
        for t in range(a,b):
            data = proc.stdout.read(FW*FH*3)
            require(len(data)==FW*FH*3,f'Missing frame {t} from {movie}')
            yield Image.frombytes('RGB',(FW,FH),data)
        require(not proc.stdout.read(1) and proc.wait()==0,'Source must be an 800x450 TAS capture')


def base(title,subtitle,number,total,speed,labels):
    im = Image.new('RGB',(W,H),BG)
    d = ImageDraw.Draw(im)
    for j,c in enumerate((ORANGE,GREEN)):
        d.rectangle((48+16*j,33,58+16*j,54),fill=c)
    label(d,92,43,'MINECRAFT   /   R3     同局回档 TAS',23,SOFT,'bold')
    label(d,W-48,44,f'{number:02}  /  {total:02}',25,SOFT,'mono',True)
    label(d,48,106,title,45,TXT,'bold')
    label(d,472,109,subtitle,26,SOFT,maxWidth=885)
    d.rounded_rectangle((1400,77,W-48,137),11,fill=TOP)
    speedText = '原速   ×1.0' if speed==1 else '逐帧慢放   ×0.1'
    label(d,W-70,106,speedText,27,GREEN if speed==1 else ORANGE,'bold',True)
    for side,(x,color) in enumerate(((48,ORANGE),(880,GREEN))):
        d.rectangle((x,177,x+7,202),fill=color)
        label(d,x+21,189,labels[side],28,color,'bold')
        d.rounded_rectangle((x,687,x+800,800),12,fill=TOP)
    d.line((48,842,W-48,842),fill=FAINT,width=2)
    return im


def footer(draw,n,total,marker,description,tail):
    label(draw,48,887,description,26,TXT,maxWidth=1180)
    label(draw,W-48,887,tail,23,SOFT,right=True,maxWidth=425)
    left,span = 48,W-96
    x = left+round(span*(n+1)/total)
    draw.rectangle((left,932,W-48,937),fill=FAINT)
    draw.rectangle((left,932,x,937),fill=GREEN)
    mark = left+round(span*marker/total)
    draw.rectangle((mark-2,924,mark+2,945),fill=TXT)


def values(d,x,entries):
    for offset,(key,value) in zip((25,285,545),entries):
        label(d,x+offset,716,key,21,SOFT,maxWidth=230)
        label(d,x+offset,762,value,29,TXT,'bold',maxWidth=230)


def camera_frames(test,slow,chapter):
    name,raw,fixed,title,subtitle = test
    fs = [folder_path(EXPERIMENTS[key]) for key in (raw,fixed)]
    baseTick = line.meta(name)['stop']
    a,b = (-1,9) if slow else (-30,9 if name=='portal' else 60)
    repeat = 10 if slow else 1
    canvas = base(title,subtitle,*chapter,repeat,('修前   /   原生读档','修后   /   恢复相机状态'))
    # Match line_video's seam convention exactly: same selected parent frame,
    # then local 1..8. Exclude both local frame-zero duplicates.
    shared = frames(MASTER,baseTick+a,baseTick+1)
    post = [frames(f/'window.mp4',1,b) for f in fs]
    logs = []
    for f in fs:
        cfg = read(f/'line-run.json')
        require(cfg['base']==baseTick and cfg['parent']==name,'Mismatched camera checkpoint')
        data = [json.loads(row) for row in (f/'states.jsonl').read_bytes().splitlines()]
        data.append(read(f/'result.json')['state'])
        logs.append(data)
    for i in range(1,b):
        for k in ('feet','yaw','pitch','serverTime'):
            require(logs[0][i][k]==logs[1][i][k],f'Camera test differs in {k} at {i}')
    for i in range(a,b):
        image = canvas.copy()
        d = ImageDraw.Draw(image)
        pair = [next(shared)]*2 if i<=0 else [next(src) for src in post]
        for j,x in enumerate((48,880)):
            image.paste(pair[j],(x,222))
            label(d,x+800,190,clock(baseTick+i)+f'     t{baseTick+i}',25,SOFT,'mono',True)
            if i<=0:
                fields = [('画面来源','共同父段'),('原始存档',name),('相机数据','旧档未记录')]
            else:
                s = logs[j][i]
                c = s['camera']
                require(c['frame']==i and s['global']==baseTick+i,'Misaligned camera record')
                fields = [('视场角',f"{c['degrees']:.2f}°"),('相机眼高',f"{c['eye']:.3f} 格"),
                          ('视场倍率',f"{c['fov']:.3f}×")]
            values(d,x,fields)
        if i<=0:
            desc = '两侧取自同一段首通录像，白色刻线标记读档接点。'
            marker = '父段末帧' if i==0 else '读档前'
        elif i<=8:
            desc = '读档后前 8 刻没有新操作，两侧的脚下坐标和朝向保持不变。'
            marker = f'续段第 {i} 帧'
        else:
            desc = '两侧执行相同的疾跑起跳输入，修复后仍保留正常的视场变化。'
            marker = f'续段第 {i} 帧'
        footer(d,i-a,b-a,1-a,desc,marker)
        yield image,repeat
    for stream in (shared,*post):
        require(next(stream,None) is None,'Long camera stream')


def motion_radius(old):
    # Include the nearby foot-level brick and the following sprint in one view.
    return 60 if old==13938 else 40


def motion_frames(test,center,chapter,movies,states):
    old,title,subtitle = test
    centers = old,center
    radius = motion_radius(old)
    template = base(title,subtitle,*chapter,1,('修前   /   首通版','修后   /   第二版'))
    clips = [frames(movie,t-radius,t+radius) for movie,t in zip(movies,centers)]
    counts = [[0,0],[0,0]]
    for i in range(-radius,radius):
        image = template.copy()
        d = ImageDraw.Draw(image)
        for side,x in enumerate((48,880)):
            image.paste(next(clips[side]),(x,222))
            t = centers[side]+i
            label(d,x+800,190,clock(t)+f'     t{t}',25,SOFT,'mono',True)
            s = states[side]
            now,prev = s[t],s[t-1]
            dxz = math.dist(prev.feet[::2],now.feet[::2])
            collision = now.moving and now.collision
            counts[side][0] += int(collision)
            counts[side][1] += int(collision and dxz<.055)
            values(d,x,[('本刻水平位移',f'{dxz:.3f} 格'),('累计碰撞',f'{counts[side][0]} 刻'),
                        ('其中低速受阻',f'{counts[side][1]} 刻')])
        footer(d,i+radius,2*radius,radius,f'本段 {2*radius//FPS} 秒。移动时发生水平碰撞且单刻水平位移小于 0.055 格，计为低速受阻。','按任务对齐   /   每秒 20 刻')
        yield image,1
    for stream in clips:
        require(next(stream,None) is None,'Long movement stream')


def verify(video,expected):
    data = subprocess.check_output([FF,'-nostdin','-v','error','-xerror','-threads','3','-i',video,
        '-vf','scale=48:27,format=gray','-fps_mode','passthrough','-f','rawvideo','pipe:1'])
    unit = 48*27
    require(len(data)==expected*unit,'Decoded frame count differs')
    return dict(frames=expected,fps=20,seconds=expected/20,size=[W,H],sha256=sha(video))


def render(dest,node=None,movie=None,ticks=None):
    ensure_ffmpeg()
    require(sha(MASTER)==MASTER_SHA,'Primary reference changed')
    sidecar = dest.with_suffix('.index.json')
    require(dest.suffix.lower()=='.mp4' and not dest.exists() and not sidecar.exists(),
            'Choose a new comparison filename')
    dest.parent.mkdir(parents=True,exist_ok=True)
    chapters = []
    info = dict(cameraExperiments=EXPERIMENTS,reference=str(MASTER),referenceSHA256=MASTER_SHA,
                chapters=chapters,notes=['Intervals are half open. Both 800x450 pictures retain the full original frame.',
                'Camera chapters use the same parent and restore from local frame 1. Slow chapters repeat each frame 10 times.',
                'Motion chapters run at native 20 fps. Counts reset at the start of each window.'])
    total = 4+(len(MOTION) if node else 0)
    for test in TESTS:
        for slow in (False,True):
            t = line.meta(test[0])['stop']
            start,end = ((-1,9) if slow else (-30,9 if test[0]=='portal' else 60))
            chapters.append(dict(title=test[3],checkpoint=test[0],rate=.1 if slow else 1,
                parentFrames=[t+start,t+1],experiments=list(test[1:3]),localFrames=[1,end]))
    if node:
        require(movie and movie.is_file() and ticks and len(ticks)==len(MOTION),'Supply --video and five --ticks')
        node = line.resolve(node)
        require(node!='clear' and movie.resolve()!=MASTER.resolve(),'Need a second version')
        states = [read_chain(key)[0] for key in ('clear',node)]
        info.update(node=node,revision=str(movie),revisionSHA256=sha(movie))
        idx = movie.with_suffix('.index.json')
        if idx.is_file():
            manifest = read(idx)
            require(manifest.get('start',0)==0 and manifest.get('sha256',info['revisionSHA256'])==info['revisionSHA256']
                    and manifest.get('node',node)==node and manifest.get('fps',FPS)==FPS,
                    'New video must start at zero and match node, fps and index')
        for (old,title,_),t in zip(MOTION,ticks):
            r=motion_radius(old)
            require(r<t and t+r<=len(states[1]),f'Bad new comparison tick {t}')
            require(states[0][old].dim==states[1][t].dim,'Comparison points differ in dimension')
            chapters.append(dict(title=title,rate=1,oldFrames=[old-r,old+r],newFrames=[t-r,t+r],
                            oldFeet=states[0][old].feet,newFeet=states[1][t].feet))
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        out = Path(temp)/dest.name
        cmd = [FF,'-nostdin','-v','error','-xerror','-n','-f','rawvideo','-pix_fmt','rgb24',
               '-video_size',f'{W}x{H}','-framerate','20','-i','pipe:0','-an','-c:v','libx264',
               '-threads','4','-preset','veryfast','-crf','15','-pix_fmt','yuv420p','-movflags','+faststart',
               '-metadata','title=R3 同局回档 TAS | 修前与修后对照',out]
        count = 0
        with subprocess.Popen(cmd,stdin=subprocess.PIPE) as enc:
            for i,chapter in enumerate(chapters):
                chapter.update(firstOutput=count,at=clock(count))
                order = (i+1,total)
                if i<4:
                    source = camera_frames(TESTS[i//2],i%2,order)
                else:
                    source = motion_frames(MOTION[i-4],ticks[i-4],order,(MASTER,movie),states)
                for frame,repeat in source:
                    raw = frame.tobytes()
                    for _ in range(repeat):
                        enc.stdin.write(raw)
                    count += repeat
                chapter['stopOutput'] = count
            enc.stdin.close()
            require(enc.wait()==0,'Comparison encode failed')
        info.update(verify(out,count))
        write(Path(temp)/sidecar.name,info)
        out.rename(dest)
        (Path(temp)/sidecar.name).rename(sidecar)
    return info


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--node')
    p.add_argument('--video',type=Path)
    p.add_argument('--ticks',nargs=5,type=int,help='New global frames matching 5228 5502 9634 13938 24225')
    p.add_argument('--out',type=Path)
    args = p.parse_args()
    if bool(args.node)!=bool(args.video) or bool(args.node)!=bool(args.ticks):
        p.error('Pass --node, --video and --ticks together')
    path = args.out or OUT/('Continuity-AB.mp4' if args.node else 'Camera-AB.mp4')
    result = render(path,args.node,args.video,args.ticks)
    print(path,result['frames'],result['seconds'],result['sha256'])
