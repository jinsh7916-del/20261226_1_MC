"""Single-player TAS console. Each launch owns a fresh game directory."""
import argparse, datetime, json, os, re, shutil, subprocess, sys, time, uuid
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"src/runner"))
from run import plan_for, copy_fixture, command, write, ROUTE, ROUTE_HASH, verify
from build import prepare, build, MOD, sha, require
from video import FF, ensure_ffmpeg
RUNS=ROOT/"runs/tas-step1"
TABLE=ROOT/"TABLE/MC-R3-Step1-TAS.json"

def read(p):
    return json.loads(Path(p).read_bytes())

def folder_path(folder):
    f=Path(folder).resolve()
    if not f.is_dir(): f=(RUNS/folder).resolve(strict=True)
    require(f.parent==RUNS and (f/'plan.json').exists(),'Not a TAS instance')
    return f

def ask(folder,op='status',*,process=None,timeout=None,**kw):
    folder=folder_path(folder)
    if (folder/'result.json').exists():
        raise RuntimeError('Session has finished: '+read(folder/'result.json')['reason'])
    uid=uuid.uuid4().hex
    tmp=folder/(uid+'.sending')
    write(tmp,dict(id=uid,op=op,**kw))
    try:
        tmp.rename(folder/'request.json')
    except FileExistsError:
        tmp.unlink()
        raise RuntimeError('Another command is pending')
    p=folder/(uid+'.reply.json')
    start=time.monotonic()
    while not p.is_file():
        if (folder/'result.json').is_file(): raise RuntimeError(read(folder/'result.json')['reason'])
        if process is not None and process.poll() is not None:
            raise RuntimeError(f'JVM exited with code {process.returncode} during {op}')
        if ((timeout is not None and time.monotonic()-start>timeout) or
                (op!='play' and time.monotonic()-start>60)): raise TimeoutError(folder)
        time.sleep(.012)
    r=read(p)
    p.unlink()
    if 'error' in r: raise ValueError(r['error'])
    if op=='stop':
        for _ in range(400):
            tail=(folder/'client.log').read_bytes().partition(b'Stopping server')[2]
            if (folder/'result.json').exists() and tail.count(b'All chunks are saved')>=3:
                break
            time.sleep(.05)
        else: raise TimeoutError('Check client.log for vanilla shutdown: '+str(folder))
    return r

def launch(case='natural',label='author',plan=None,checkpoint=None,focus=False,wait=True,handoff=None,
           *,fixed=None,before_start=None,return_process=False):
    require(re.fullmatch(r'[A-Za-z0-9_-]+',label),'bad label')
    if fixed is not None:
        require(fixed in ('A','B','C') and checkpoint and not handoff and
                Path(checkpoint).resolve()==RUNS/'20261223-233055-996345-spawn/checkpoints/birth',
                'fixed-world trials require the original birth checkpoint')
    ensure_ffmpeg()
    require(sha(ROUTE)==ROUTE_HASH,'route changed')
    libs=[MOD,*prepare()]
    require(MOD.is_file(),'Build first with tas.cmd build')
    folder=RUNS/(datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f-')+label)
    folder.mkdir(parents=True)
    print('TAS',folder,flush=True)
    source='restore' if checkpoint else 'natural' if case=='natural' else 'fixture'
    require(handoff is None or (source=='restore' and handoff==[
        '/give @s minecraft:ender_pearl 13','/give @s minecraft:blaze_powder 12']),
        'development handoff only allows the two declared encounter outputs')
    instance=folder/'instance'
    save=instance/'saves/R3Lab'
    if source=='fixture':
        copy_fixture(folder)
        if plan is None: plan=plan_for(case,read(ROUTE))
    else:
        plan=plan_for('observe',read(ROUTE))
        plan.update(prepare=[],settleTicks=1,task=source,mode=source)
        if checkpoint:
            cp=Path(checkpoint).resolve(strict=True)
            require(cp.is_relative_to(RUNS) and (cp/'checkpoint.json').exists(),'not a checkpoint')
            manifest=read(cp/'checkpoint.json')
            if handoff:
                s=manifest['state']
                x,y,z=s['feet']
                require(s['dimension']=='minecraft:the_nether' and abs(x+164.5)<2 and abs(y-82)<1
                        and abs(z-58.5)<2 and s['ground'],'not the C37 handoff')
                source='fixture'
                case='C37-development'
                plan.update(prepare=handoff,start=s['feet'],dimension=s['dimension'],settleTicks=15)
                write(folder/'handoff.json',dict(before=s,commands=handoff,
                      reason='Excluded blaze encounters and piglin barter. Development only, before t=0.'))
            shutil.copytree(cp/'world',save)
            require({p.relative_to(save).as_posix():sha(p) for p in save.rglob('*') if p.is_file()}
                    ==manifest['files'],'checkpoint changed')
        else: save.mkdir(parents=True)
    (save/'r3.marker').write_text(folder.name,encoding='ascii')
    (instance/'options.txt').write_text('\n'.join([
        'version:2567','autoJump:false','enableVsync:false','pauseOnLostFocus:false',
        'snooperEnabled:false','fullscreen:false','realmsNotifications:false','hideServerAddress:true',
        'renderDistance:5','maxFps:260' if fixed else 'maxFps:90','guiScale:2','graphicsMode:0','mipmapLevels:0','gamma:1.0',
        'tutorialStep:none','soundCategory_master:0.0','chatOpacity:0.0','chatHeightUnfocused:0.0',
        'lang:en_us','bobView:false','resourcePacks:[]','incompatibleResourcePacks:[]','']),encoding='ascii')
    write(folder/'plan.json',plan)
    shutil.copyfile(MOD,folder/MOD.name)
    args=command(folder,libs)
    args[1:1]=['-Dtas.enabled=true',f'-Dtas.source={source}',f'-Dtas.ffmpeg={FF}',f'-Dtas.focusPause={str(focus).lower()}']
    if fixed is not None: args.insert(1,'-Dr3.fixed='+fixed)
    args[-3]='800'; args[-1]='450'
    if before_start is not None: before_start(folder,args)
    with (folder/'client.log').open('wb') as log:
        proc=subprocess.Popen(args,cwd=instance,stdout=log,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL)
    write(folder/'run.json',dict(pid=proc.pid,source=source,case=case,checkpoint=str(checkpoint or ''),
          seed=1764513580,game='Java 1.16.1',mod=sha(folder/MOD.name),route=sha(ROUTE),table=sha(TABLE),
          focusPause=focus,recording='GL_BACK 20 fps, one frame per logical tick + t=0, silent'))
    if wait:
        while not (folder/'ready.json').exists():
            if proc.poll()!=None or (folder/'result.json').exists():
                raise RuntimeError((folder/'client.log').read_text('utf8',errors='replace')[-3000:])
            time.sleep(.1)
    return (folder,proc) if return_process else folder

def save(folder,name):
    folder=folder_path(folder)
    require(re.fullmatch(r'[a-zA-Z0-9_-]+',name),'bad checkpoint')
    dest=folder/'checkpoints'/name
    dest.mkdir(parents=True)
    s=ask(folder,'save')
    shutil.copytree(folder/'instance/saves/R3Lab',dest/'world',ignore=shutil.ignore_patterns('session.lock','r3.marker'))
    files={p.relative_to(dest/'world').as_posix():sha(p) for p in (dest/'world').rglob('*') if p.is_file()}
    require(ask(folder)['t']==s['t'],'game advanced during save')
    write(dest/'checkpoint.json',dict(source=folder.name,state=s,files=files))
    return dest

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('op')
    cli.add_argument('target',nargs='?')
    cli.add_argument('arg',nargs='?')
    cli.add_argument('--label',default='author')
    cli.add_argument('--focus',action='store_true')
    cli.add_argument('--period',type=int)
    cli.add_argument('--until',help='JSON object or @filename, all state fields must match')
    args=cli.parse_args()
    if args.op=='build': build()
    elif args.op in ('launch','restore'):
        f=launch(args.target or 'natural',args.label,checkpoint=args.target if args.op=='restore' else None,focus=args.focus)
        print(read(f/'ready.json'))
    elif args.op=='save': print(save(args.target,args.arg))
    else:
        f=folder_path(args.target)
        op=args.op
        if op=='play':
            clip=read(TABLE)['clips'][args.arg] if args.arg in ('c04','west') else read(args.arg)
            d=dict(length=clip['length'],commands=clip['commands'])
        elif op in ('step','to'):
            n=int(args.arg or 1)
            if op=='to': n-=ask(f)['t']
            d=dict(length=n)
            op='play'
        elif op=='scan' and args.arg and ',' in args.arg and not args.arg.startswith('{'):
            x,y,z,radius=map(int,args.arg.split(','))
            d=dict(x=x,y=y,z=z,radius=radius)
        else: d=read(args.arg[1:]) if args.arg and args.arg.startswith('@') else json.loads(args.arg or '{}')
        if args.period is not None: d['period']=args.period
        if args.until: d['until']=read(args.until[1:]) if args.until.startswith('@') else json.loads(args.until)
        print(json.dumps(ask(f,op,**d),ensure_ascii=False))
