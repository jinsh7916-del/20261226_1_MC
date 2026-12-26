"""Short, monitored actions. Only issue normal inputs at the current pause."""
from line_route import *
from line_motion import walk_to
import math

def near(s,types=None):
    print(s['global'], s.get('alarm',''),s['serverHealth'], s['serverFood'],
          *[round(x,3) for x in s['feet']],s['ground'],s['hand'],s['held'],s['hit'].get('pos',s['hit'].get('entity')),
          'rods',count(s,'blaze_rod'))
    for e in s['entities']:
        if types and e['type'] not in types:continue
        if not types and e['type'] in ('experience_orb','small_fireball','zombified_piglin'):continue
        print(e['id'],e.get('item',e['type']),e.get('health',e.get('count')),*(round(i,2) for i in e['feet']))
    return s

def action(tape,verbose=True,hp=4,mode='combat',**kw):
    data=tape.data() if isinstance(tape,Tape) else tape
    require(all(set(r)<={'t','look','ops','expect'} for r in data['commands']),'unsupported row')
    s=ask(live(),'play',commands=data['commands'],length=data['length'],monitor=mode,pauseHealth=hp,
          safeCheckpoint=read(LIVE)['safe'],timeout=180,**kw)
    return near(s) if verbose else s

def close_in(s,xyz,delta=1):
    return math.dist(s['feet'],xyz)<delta

def approach(delay=2):
    require(read(LIVE)['safe']=='approach' and status()['t']==0,'need fresh approach')
    action(Tape().wait(delay),False)
    s=action(section(8244,8341),False,mode='auto')
    if not close_in(s,[54.57,60,77.63],.15) or s.get('alarm'):return near(s)
    t=Tape().look(114,15).key('-sneak','-back','+forward','+sprint',3).wait(2).key('jump').wait(12).key('-forward','-sprint').wait(10)
    return action(t)

def target(s,id):
    return next((e for e in s['entities'] if e['id']==id),None)

def track(s,id,h=.75,lead=1):
    e=target(s,id)
    return aim(s['eye'],[x+v*lead+o for x,v,o in zip(e['feet'],e['velocity'],(0,h,0))])

def use_face(pos,delta,key=1,delay=4):
    pt=[a+.5+b*.5 for a,b in zip(pos,delta)]
    s=status()
    a=Tape().key(key).look(*aim(s['eye'],pt)).wait(2).key('use').wait(delay)
    a.rows[2]['expect']={'targetPos':pos}
    return action(a,False)

def eat(slot=35,swap=7):
    s=status()
    if s['serverFood']==20: return s
    require(any(i==slot and k in ['bread','apple'] for i,k,n,d in s['inventory']),'check food slot')
    a=Tape().key('inventory').wait(2).swap(slot,swap).close().key(swap).wait(1)
    a.key('+use').wait(33).key('-use').wait(1).key('inventory').wait(2).swap(slot,swap).close().key(s['selected']).wait(2)
    return action(a)


def crossing(delay=3):
    require(read(LIVE)['safe']=='approach' and status()['t']==0,'need fresh approach')
    action(Tape().wait(delay),False)
    s=action(section(8244,8322),False,mode='auto')
    if not close_in(s,[55.64,60,77.63],.08) or s.get('alarm') or s['serverHealth']<20: return near(s)
    a=Tape().look(109,15).key('-sneak','-back','+forward','+sprint',3).wait(5).key('jump').wait(16).key('-forward','-sprint').wait(7)
    s=action(a,False)
    if not close_in(s,[49.756,58,75.63],.16) or s['serverHealth']<17: return near(s)
    return action(Tape().walk(142,15,rest=10))

def cover():
    s=status()
    require(close_in(s,[48,54,73.38],.16),'check landing')
    ops=[([49,55,74],[-1,0,0]),([45,55,74],[1,0,0]),([46,55,74],[1,0,0]),
         ([49,56,72],[0,0,1]),([49,56,73],[-1,0,0]),([45,56,72],[0,0,1]),
         ([45,56,73],[1,0,0]),([46,56,73],[1,0,0])]
    for pos,d in ops:
        n=count(s,'cobblestone')
        s=use_face(pos,d,delay=2)
        if s.get('alarm') or count(s,'cobblestone')!=n-1:
            print('check',pos,d,s['hit'])
            break
    return near(s)


def axe(s,entity,delay=0,hit=26):
    """One deliberate cut. Never swing through a different raycast."""
    require(s['hand']=='stone_axe' and not s['held'],'select axe first')
    if delay:
        s=action(Tape().wait(delay),False)
    e=target(s,entity)
    if not e or e.get('health',0)<=0 or s.get('alarm'): return s
    p=e['feet']
    h=max(.15,min(1.3,s['eye'][1]-p[1]))
    s=action(Tape().look(*track(s,entity,h)).wait(2),False)
    if s.get('alarm') or s['hit'].get('id')!=entity:return s
    return action(Tape().key('attack').wait(hit),False)

def cut(s,entity,swings=3):
    for i in range(swings):
        e=target(s,entity)
        if not e or e.get('health',0)<=0 or s.get('alarm'):break
        old=e['health']
        s=axe(s,entity,hit=24 if i+1<swings else 15)
        print(s['global'],s['serverHealth'],entity,(target(s,entity) or {}).get('health'),count(s,'blaze_rod'),s.get('alarm'))
        if (target(s,entity) or {}).get('health')==old:break
    return s


def close_blazes(s):
    return sorted([e for e in s['entities'] if e['type']=='blaze' and e['health']>0 and
                   math.dist(e['feet'],s['eye'])<3.35], key=lambda e: math.dist(e['feet'],s['eye']))

def trap(s,n=320):
    """Hold the underground opening. Stop before the final swing, or on injury."""
    require(s['hand']=='stone_axe' and not s['held'],'select stone axe')
    limit=s['global']+n
    hp=s['serverHealth']
    while s['global']<limit:
        if s.get('alarm') or s['serverHealth']<hp-2:break
        targets=[e for e in close_blazes(s) if 53.4<=e['feet'][1]<55.1]
        if targets:
            e=targets[0]
            if e['health']<=9:break
            before=s['global']
            s=axe(s,e['id'],hit=24)
            if s.get('alarm'):break
            if s['global']-before>4:continue
        s=action(Tape().wait(13),False,hp=max(3,hp-3))
    return s

