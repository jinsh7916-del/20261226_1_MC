"""Real input helpers for the second line. Never select over the original head."""
import io
from contextlib import redirect_stdout
from line_fight import *
from v2_opening import clip, sweep, water_gate, _original

V2 = ROOT/'tas/continuity'

def oldclip(a,b,omit=(),patch=None):
    rows=_original()
    require(0<=a<b<=len(rows),'bad source interval')
    cmds=[]
    t=0
    for i in range(a,b):
        if any(lo<=i<hi for lo,hi in omit):continue
        r=(patch or {}).get(i,rows[i])
        if r and r.keys()-{'t'}:cmds.append(dict(r,t=t))
        t+=1
    require(t>0,'empty input')
    return dict(length=t,commands=cmds)

def brief(s):
    print(s['global'],s['serverHealth'],s['serverFood'],s['hand'],
          *[round(v,4) for v in s['feet']],s.get('alarm',''),s['held'],s['screen'],flush=True)
    return s

def go(tape,mode='auto',hp=4,**kw):
    s=brief(action(tape,False,hp,mode,**kw))
    require(not s.get('alarm'),'check monitor')
    return s

def old(a,b,omit=(),patch=None,**kw):
    return go(oldclip(a,b,omit,patch),**kw)

def keep(name,note='',points=None):
    name='v2-'+name
    require(read(LIVE)['safe']=='birth' or read(LIVE)['safe'].startswith('v2-'),'not a v2 branch')
    with redirect_stdout(io.StringIO()):
        m=rest_save(name,note,points,choose=False)
    atomic(V2/'selected.json',dict(name=name,stop=m['stop'],sha256=sha(node(name)/'checkpoint.json')))
    print(name,m['stop'],flush=True)
    return m['state']

def match(name,s,dist=.055):
    ref=meta(name)['state']
    require(close_in(s,ref['feet'],dist) and ref['dimension']==s['dimension'],
            str((name,ref['feet'],s['feet'])))
    return s

def begin(start='birth',end='beds'):
    names='birth logs bench pit iron surface window c02 beds'.split()
    a=meta(start)['stop']
    for name in names[names.index(start)+1:names.index(end)+1]:
        b=meta(name)['stop']
        s=match(name,go(clip(a,b)))
        keep(name)
        a=b

def shore():
    go(clip(5137,5323))
    go(sweep())
    s=go(clip(5524,5580))
    if close_in(s,[170.36147,63,-319.67996],.005):
        s=go(Tape().walk(144.11,1,rest=8))
    match('shore',s)
    keep('shore','West of hill and continuous sprint along bank')

def cast():
    match('c04',go(clip(5580,5864)))
    keep('c04')
    go(clip(5864,6364))
    for i in range(36):
        scan=ask(live(),'scan',x=167,y=50,z=-316,radius=3)
        sides=any(b=='water' and abs(x-167)<=1 and z in (-317,-316) and y>=49
                  for x,y,z,b,_ in scan['blocks'])
        if water_gate(scan) and not sides:break
        require(i<35,'inspect flow')
        action(Tape().wait(5),False,4,'auto')
    s=go(clip(6511,6550))
    require(close_in(s,[167.50749,49,-315.38290],.04),'inspect landing')
    s=go(clip(6550,6593))
    for j in range(21):
        if not s['water']:break
        s=action(Tape().wait(4),False,4,'auto')
    require(not s['water'] and close_in(s,[167.50749,49,-315.7],.04),'water drift')
    s=go(clip(6651,6802))
    require(count(s,'gold_block')==2,'lower gold')
    s=match('gold',go(clip(6802,7142)))
    require(count(s,'gold_block')==3,'upper gold')
    keep('gold',f'Drain checked after {i*5} and {4*j} ticks',[x for x,_ in meta('gold')['state']['watch']])
    match('nether',go(clip(7142,7289)))
    keep('nether')
    match('approach',go(clip(7289,8521)))
    keep('approach')
