"""Optional smooth draft edits. References here are source ticks, not new global ticks."""
from line import *
from start import aim, toward
from author import Session
from math import floor, hypot, atan2, degrees

def travel(a,b,*,patch=None,guards=True,mode='auto',**kw):
    c=section(a,b,patch=patch)
    rows={r['t']+a:r for r in c['commands']}
    if guards:
        for g in read(ROOT/'tas/monitor/smooth-guards.json'):
            t=g['t']
            if a<=t<b:
                rows.setdefault(t,dict(t=t-a))['expect']=g['expect']
    c['commands']=[rows[t] for t in sorted(rows)]
    return play(c,mode,**kw)

def spruce():
    rows={r['t']:r for r in read(DRAFT)['commands']}
    return travel(0,530,patch={8:dict(rows[8],look=[-118,12]),30:rows[33],33:None,
                 38:dict(rows[43],look=[-171.85,12]),43:None,44:rows[49],49:None})

def craft():
    return travel(530,642,patch={530:dict(look=[90,0])})

def first_bed():
    step=Tape().look(-159.7,12).key('+forward').wait(3).look(-177,12).key('+jump')
    step.wait(2).look(-172.84461677206318,12).wait(4).key('-forward','-jump')
    patch={4069+r['t']:r for r in step.data()['commands']}
    patch[4087]=None
    return travel(3976,4137,patch=patch)

def iron():
    s=status()
    slots={i:k for i,k,n,d in s['slots']}
    require(s['screen']=='CraftingScreen' and s['cursor'][1]==0,'check bench')
    if slots.get(43)=='iron_pickaxe': return travel(3546,3565)
    require(slots.get(36)=='iron_pickaxe' and slots.get(43)=='stick','check pickaxe slot')
    ops={3546:dict(ops=[['click_slot',36,6,'SWAP']],expect=dict(slot=[36,'iron_pickaxe'])),
         3547:dict(ops=[['click_slot',36,1,'THROW']],expect=dict(slot=[36,'stick']))}
    return travel(3546,3565,patch=ops,guards=False)

def inspect(rad=4,dy=-1,n=4):
    q=Session(live())
    q.inspect(rad,dy,n)
    return q


def rest_save(name,note='',points=None,ticks=22,choose=True):
    """Only add recorded idle ticks after release for vanilla's position packet."""
    s=status()
    require(not s['held'] and not s['playing'] and not s['screen'] and not s.get('alarm'),'inspect first')
    for i in range(ticks):
        if (s['ground'] and abs(s['velocity'][0])+abs(s['velocity'][2])<.003
            and close_pos(s['serverFeet'],s['feet']) and s['inventory']==s['serverInv']):break
        s=ask(live(),'play',length=1,safeCheckpoint=read(LIVE)['safe'])
        require(not s.get('alarm'),'check monitor')
    return save(name,choose,points,note)

def count(s,name):
    return sum(n for i,item,n,d in s['inventory'] if item==name)

def food(item='bread',amount=1,swap=7):
    s=status()
    slot=next(i for i,k,n,d in s['inventory'] if k==item and n>=amount)
    a=Tape()
    if slot>=9: a.key('inventory').wait(3).swap(slot,swap).close()
    a.key(swap if slot>=9 else slot).wait(2).key('+use').wait(33*amount).key('-use').wait(3)
    if slot>=9: a.key('inventory').wait(3).swap(slot,swap).close()
    a.key(s['selected']).wait(2)
    return play(a)

