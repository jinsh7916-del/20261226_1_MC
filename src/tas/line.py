"""Serial, same-world TAS authoring. A new run starts only on a verified copy."""
import argparse, csv, json, re, sys, time, os, uuid, shutil
from pathlib import Path
from desk import ROOT, RUNS, read, write, sha, require, launch, ask, folder_path
from fixed_batch import BIRTH, originals, manifest, wait_ready, shutdown
from start import Tape, show
from edit import edit

HOME = ROOT/'tas/line'
STORE = RUNS/'line-store'
LIVE = HOME/'active.json'
HEAD = HOME/'selected.json'
DRAFT = HOME/'draft.json'
def atomic(path, data):
    tmp=path.with_name(uuid.uuid4().hex+'.tmp')
    write(tmp,data)
    os.replace(tmp,path)

def node(name):
    require(re.fullmatch(r'[A-Za-z0-9_-]{1,64}',name) and name not in ('birth','head'),'bad checkpoint name')
    return STORE/name

def resolve(name):
    return read(HEAD)['name'] if name=='head' else name

def meta(name):
    if name=='birth':
        return dict(name='birth',stop=0,state=read(BIRTH/'checkpoint.json')['state'])
    m=read(node(name)/'checkpoint.json')
    require(m['name']==name and m['state']['global']==m['stop'],'mismatched node')
    return m

def close_pos(a,b):
    return max(abs(x-y) for x,y in zip(a,b))<1e-5

def summary(s):
    print('global',s['global'],'age',s['serverTime'],s['dimension'],s['difficulty'],
          'hp',s.get('serverHealth',s['health']),'food',s.get('serverFood',s['food']),s.get('alarm',''))
    show(s)
    print('near',[(e['type'],[round(x,1) for x in e['feet']],e.get('health')) for e in s['entities'] if e['type']!='item'],flush=True)
    return s

def validate(s):
    require(s['mode']=='SURVIVAL' and s['difficulty']=='NORMAL' and s['serverHealth']>0
            and s['serverTime']==s['global']+70 and s['framesRecorded']==s['t']+1
            and not s['playing'] and not s['screen'] and not s['held'] and s['cursor'][1]==0
            and s['dimension']==s['serverDimension'] and close_pos(s['feet'],s['serverFeet'])
            and s['inventory']==s['serverInv'],'not a synchronized, paused survival boundary')

def compare(f,m,s):
    checks={'clock': s['global']==m['stop'] and s['t']==0 and s['serverTick']==(34 if m['name']=='birth' else 0)}
    if m['name']=='birth':
        checks.update(empty=not s['inventory'],spawn=close_pos(s['feet'],m['state']['feet']))
    else:
        ref=m['state']
        checks.update({k:ref.get(k)==s.get(k) for k in ['dimension','serverInv','serverHealth',
                      'serverFood','serverSelected','serverTime','watch']})
        checks['position']=close_pos(s['feet'],ref['feet'])
        checks['look']=all(abs((s[k]-ref[k]+180)%360-180)<.01 for k in ('yaw','pitch'))
    write(f/'restore-check.json',dict(node=m['name'],checks=checks,actual=s))
    validate(s)
    require(all(checks.values()),str(checks))

def host(name,camera='restore'):
    import msvcrt
    HOME.mkdir(exist_ok=True)
    STORE.mkdir(exist_ok=True)
    with (STORE/'line.lock').open('a+b') as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        origin=originals('smooth')
        if not DRAFT.exists():
            clip=read(ROOT/'tas/smooth.json')
            n=origin['handoff']
            write(DRAFT,dict(source=origin['sha256'],length=n,commands=[r for r in clip['commands'] if r['t']<n]))
        while True:
            name=resolve(name)
            m=meta(name)
            birth=name=='birth'
            cp=BIRTH if birth else node(name)
            base=m['stop']
            view=m['state'].get('camera')
            run=dict(parent=name,base=base,sourceSHA256=sha(cp/'checkpoint.json'),camera=camera,
                     birth=birth,seed=1764513580,difficulty='NORMAL',rng='vanilla',warmup=34 if birth else 0)
            def enroll(f,args):
                args[1:1]=['-Dr3.fixed=line','-Dtas.base='+str(base),'-Dtas.birth='+str(birth).lower()]
                if camera=='raw': args.insert(1,'-Dtas.rawView=true')
                elif view and not birth:
                    require(view['global']==base,'stale camera sample')
                    args.insert(1,'-Dtas.lens='+','.join(str(view[k]) for k in ('fovPrev','fov','eyePrev','eye')))
                opts=f/'instance/options.txt'
                opts.write_text(opts.read_text().replace('maxFps:90','maxFps:260'),encoding='ascii')
                write(f/'line-run.json',run)
                atomic(LIVE,dict(run=f.name,safe=name,ready=False))
            f,proc=launch(label='line-'+name,checkpoint=cp,before_start=enroll,wait=False,return_process=True)
            try:
                wait_ready(f,proc,150)
                points=[p for p,_ in m['state'].get('watch',[])]
                s=ask(f,'watch',points=points,process=proc)
                summary(s)
                compare(f,m,s)
                atomic(LIVE,dict(run=f.name,safe=name,ready=True))
                print('READY',f.name,flush=True)
                while proc.poll() is None:
                    time.sleep(.2)
            except Exception as ex:
                atomic(LIVE,dict(run=f.name,safe=name,ready=False,error=str(ex)))
                raise
            finally:
                shutdown(f,proc,{})
            atomic(LIVE,dict(run=f.name,safe=read(LIVE)['safe'],ready=False,closed=True))
            if not (f/'result.json').exists() or read(f/'result.json')['reason']!='stop' or not (f/'switch.json').exists():
                break
            request=read(f/'switch.json')
            name=request['name']
            camera=request.get('camera','restore')

def live():
    x=read(LIVE)
    f=folder_path(x['run'])
    require(not x.get('closed') and not (f/'result.json').exists(),'instance closed, use line.cmd open head')
    require(x['ready'] and (f/'line-run.json').is_file(),'waiting for verified login')
    return f

def status():
    return ask(live())

def switch(name,camera='restore'):
    name=resolve(name)
    meta(name)
    f=live()
    require(not ask(f)['playing'],'pause before switching')
    atomic(f/'switch.json',dict(name=name,camera=camera))
    ask(f,'stop')
    for _ in range(1600):
        a=read(LIVE)
        if a['run']!=f.name:
            require(not a.get('error'),str(a.get('error')))
            require(a['safe']==name,'wrong branch')
            if a['ready']:
                return summary(status())
            require(not any((RUNS/a['run']/'instance/crash-reports').glob('crash-*.txt')),'game crashed, see client.log')
            require(not (RUNS/a['run']/'result.json').exists(),'startup failed, see client.log')
        time.sleep(.1)
    raise TimeoutError('Check line host')


def play(tape,mode='auto',**kwargs):
    f=live()
    data=tape.data() if isinstance(tape,Tape) else tape
    require(data['length']>0 and all(set(r)<= {'t','ops','look','expect'} for r in data['commands']),
            'unsupported input or handoff')
    s=ask(f,'play',length=data['length'],commands=data['commands'],monitor=mode,
          safeCheckpoint=read(LIVE)['safe'],timeout=1200,**kwargs)
    return summary(s)

def section(a,b,path=DRAFT,patch=None):
    c=edit(read(path),a,b,cut=True)
    if patch:
        rows={r['t']+a:r for r in c['commands']}
        for t,r in patch.items():
            require(a<=t<b,'patch outside interval')
            if r is None: rows.pop(t,None)
            else: rows[t]=dict(r,t=t-a)
        c['commands']=[rows[t] for t in sorted(rows)]
    return c

def run(a,b,patch=None,mode='auto',**kwargs):
    return play(section(a,b,patch=patch),mode,**kwargs)

def disk(cp,s):
    import struct
    sys.path.insert(0,str(ROOT/'tools/survey'))
    import source
    d=source.nbt(cp/'world/level.dat')['Data']
    p=d['Player']
    stacks=sorted([[{100:36,101:37,102:38,103:39,-106:40,150:40}.get(st['Slot'],st['Slot']),
                    st['id'].split(':')[-1],st['Count'],st.get('tag',{}).get('Damage',0)] for st in p.get('Inventory',[])])
    require(d['Time']==s['serverTime'] and d['Difficulty']==2 and d['WorldGenSettings']['seed']==1764513580
        and p['playerGameType']==0 and p['Dimension']==s['dimension'] and close_pos(p['Pos'],s['feet'])
        and struct.pack('>f',p['Health'])==struct.pack('>f',s['serverHealth'])
        and p['foodLevel']==s['serverFood'] and stacks==s['serverInv']
        and p['SelectedItemSlot']==s['serverSelected'],f"disk player mismatch {stacks} {p['Pos']}")
    dim={'minecraft:overworld':0,'minecraft:the_nether':-1,'minecraft:the_end':1}[s['dimension']]
    for pos,block in s.get('watch',[]):
        # The historical survey maps any nonzero ID to DIM-1.
        actual=source.name(0,*pos,cp/'world/DIM1') if dim==1 else source.name(dim,*pos,cp/'world')
        require('minecraft:'+actual+'}' in block,f'disk block mismatch {pos} {actual} {block}')
    return dict(dim=p['Dimension'],health=p['Health'],food=p['foodLevel'],stacks=stacks,
                xp=p['XpTotal'],age=d['Time'],pos=p['Pos'])

def select(name):
    m=meta(name)
    require(name!='birth' and manifest(node(name)/'world')==m['files'],'snapshot changed')
    atomic(HEAD,dict(name=name,stop=m['stop'],sha256=sha(node(name)/'checkpoint.json')))
    print('Selected',name,'global',m['stop'],flush=True)

def save(name,choose=False,points=None,note=''):
    import math
    f=live()
    dest=node(name)
    require(not dest.exists(),'choose a fresh node name')
    parent=read(LIVE)['safe']
    prev=meta(parent)
    s=ask(f)
    validate(s)
    require(s['ground'] and s['global']>prev['stop'],'land first, advance at least one tick')
    if points is None:
        x,y,z=map(math.floor,s['feet'])
        points=[[x,y-1,z],[x,y,z],[x,y+1,z]]
        if s['hit'].get('pos'): points.append(s['hit']['pos'])
    ask(f,'watch',points=points)
    start=ask(f,'save')
    validate(start)
    tmp=STORE/('.pending-'+uuid.uuid4().hex)
    world=f/'instance/saves/R3Lab'
    shutil.copytree(world,tmp/'world',ignore=shutil.ignore_patterns('session.lock','r3.marker'))
    files=manifest(tmp/'world')
    require(files=={p.relative_to(world).as_posix():sha(p) for p in world.rglob('*')
                    if p.is_file() and p.name not in ('session.lock','r3.marker')},'world changed during copy')
    persisted=disk(tmp,start)
    base=read(f/'line-run.json')['base']
    rows=[json.loads(line) for line in (f/'inputs.jsonl').read_bytes().splitlines()]
    require(len(rows)==start['t'] and all(r['t']==i and 'handoff' not in r for i,r in enumerate(rows)),'journal gap')
    first=prev['stop']-base
    require(0<=first<len(rows),'invalid boundary')
    write(tmp/'inputs.json',dict(length=len(rows)-first,sourceStart=prev['stop'],
          commands=[dict(r,t=r['t']-first) for r in rows[first:]]))
    after=ask(f)
    require(all(after[k]==start[k]==s[k] for k in ('t','serverTick','serverTime','global','serverInv','framesRecorded'))
            and after['framesRecorded']==len((f/'frames.csv').read_bytes().splitlines())-1,'advanced while saving')
    m=dict(name=name,parent=parent,source=f.name,run=f.name,base=base,start=prev['stop'],stop=start['global'],
           state=start,files=files,disk=persisted,note=note,keys='released',frames=[first,len(rows)],
           parentSHA256=sha((BIRTH if parent=='birth' else node(parent))/'checkpoint.json'),
           inputsSHA256=sha(tmp/'inputs.json'),config=read(f/'line-run.json'))
    write(tmp/'checkpoint.json',m)
    tmp.rename(dest)
    atomic(LIVE,dict(run=f.name,safe=name,ready=True))
    print('Saved',name,m['start'],m['stop'],persisted,flush=True)
    if choose: select(name)
    return m


def history(name,verify=False):
    chain=[]
    while name!='birth':
        require(name not in [m['name'] for m in chain],'parent loop')
        m=meta(name)
        chain.append(m)
        cp=node(name)
        name=m['parent']
        prev=BIRTH if name=='birth' else node(name)
        require(m['start']==meta(name)['stop'] and m['stop']>m['start'] and sha(prev/'checkpoint.json')==m['parentSHA256'],
                'broken parent link')
        if verify:
            require(manifest(cp/'world')==m['files'] and sha(cp/'inputs.json')==m['inputsSHA256'],'changed save')
            validate(m['state'])
            require(disk(cp,m['state'])==m['disk'],'disk changed')
    return chain[::-1]

def segments(name,verify=False):
    out=[]
    for m in history(name,verify):
        if out and out[-1]['run']==m['run']:
            require(out[-1]['node']==m['parent'],'wrong in-session parent')
            out.pop()
        f=folder_path(m['run'])
        line=read(f/'line-run.json')
        require(m['base']==line['base']==(out[-1]['stop'] if out else 0)
                and line['parent']==(out[-1]['node'] if out else 'birth')
                and all(read(f/'restore-check.json')['checks'].values()),'broken recording boundary')
        out.append(dict(run=m['run'],node=m['name'],start=m['base'],stop=m['stop']))
    return out

def locate(name,tick):
    """Frame t is from the incoming edge. Input t is from the outgoing edge."""
    import subprocess
    from desk import FF, ensure_ffmpeg
    chain=history(name)
    require(chain and 0<=tick<=chain[-1]['stop'],'tick outside selected ancestry')
    visual=next(m for m in chain if tick<=m['stop'])
    after=next((m for m in chain if tick<m['stop']),None)
    restore=after['parent'] if after else name
    f=folder_path(visual['run'])
    frame=tick-visual['base']
    info=dict(node=name,tick=tick,restore=restore,fromTick=meta(restore)['stop'],
              open='.\\line.cmd open '+restore,raw=str(f/'window.mp4'),frame=frame)
    if after:
        rel=tick-after['start']
        src=node(after['name'])/'inputs.json'
        require(sha(src)==after['inputsSHA256'],'changed draft')
        rows=read(src)['commands']
        info.update(draft=str(src),offset=rel,nearby=[dict(r,t=r['t']+after['start'])
                    for r in rows[max(0,rel-8):rel+9] if r['t']==rel or 'look' in r or 'ops' in r])
        if rel:
            info['tryPrefix']=f'.\\line.cmd play "{src}" --to {rel}'
    if (f/'result.json').exists():
        ensure_ffmpeg()
        dest=HOME/'frames'/f"{visual['run']}-t{tick}.png"
        dest.parent.mkdir(exist_ok=True)
        if not dest.exists():
            subprocess.run([FF,'-nostdin','-n','-v','error','-ss',f'{frame/20:.2f}',
                           '-i',info['raw'],'-frames:v','1','-update','1',dest],check=True)
        require(dest.is_file() and dest.stat().st_size,'missing video frame')
        info['image']=str(dest)
    return info

def cli():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('op',choices=['open','switch','select','status','pause','stop','show','step','play','draft',
                                'save','history','export','verify','scan','clear','locate'])
    p.add_argument('arg',nargs='?')
    p.add_argument('end',nargs='?',type=int)
    p.add_argument('--node',default='head')
    p.add_argument('--start',type=int,default=0)
    p.add_argument('--to',type=int)
    p.add_argument('--pick',action='store_true')
    p.add_argument('--note',default='')
    p.add_argument('--mode',default='auto')
    p.add_argument('--camera',choices=['restore','raw'],default='restore')
    p.add_argument('--pause-health',type=float,default=0)
    p.add_argument('--period',type=int,default=0)
    p.add_argument('--points',type=json.loads)
    a=p.parse_args()
    op,v=a.op,a.arg
    if op=='open': host(v or 'head',a.camera)
    elif op=='locate': print(json.dumps(locate(resolve(a.node),int(v)),ensure_ascii=False,indent=2))
    elif op=='switch': switch(v or 'head',a.camera)
    elif op=='select': select(v)
    elif op=='save': save(v,a.pick,a.points,a.note)
    elif op=='history':
        for m in history(resolve(v or 'head')):
            if a.to is None or m['stop']<=a.to: print(m['name'],m['start'],m['stop'],m['run'],m['note'])
    elif op=='verify': print(segments(resolve(v or 'head'),True))
    elif op=='export':
        from line_video import export
        print(export(segments(resolve(a.node),True),Path(v),a.start,a.to))
    elif op=='show': summary(meta(resolve(v or 'head'))['state'])
    elif op=='scan':
        from author import Session
        Session(live()).inspect(int(v or 4))
    elif op in ['step','draft','play']:
        kwargs={}
        if op=='step': data=Tape().wait(int(v or 1)).data()
        elif op=='draft': data=section(int(v),a.end)
        else:
            data=read(v)
            kwargs={k:data[k] for k in ('until','waypoint') if k in data}
            data=edit(data,a.start,a.to if a.to!=None else data['length'],cut=True)
        require(0<=a.pause_health<=20,'invalid health threshold')
        result=play(data,a.mode,period=a.period,pauseHealth=a.pause_health,**kwargs)
        if result.get('alarm'): sys.exit(2)
    else: summary(ask(live(),op))

if __name__=='__main__': cli()

