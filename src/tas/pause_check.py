"""Independent hold tests while in the air, after releasing water and near live piglins."""
from main import SPAWN
from edit import edit
from desk import *


def probe(point):
    f=launch(checkpoint=SPAWN/'checkpoints'/point,label='hold-'+point)
    try:
        if point=='dam':
            data=edit(read(ROOT/'tas/main.json'),6162,6171,cut=True)
            data['commands'].append(dict(t=7,ops=[['hold','key.jump',True]]))
            ask(f,'play',length=9,commands=data['commands'])
        else: ask(f,'play',length=25)
        def measure():
            s=ask(f,'save')
            if point=='dam':
                s['flow']=[r for r in ask(f,'scan',x=167,y=52,z=-320,radius=6)['blocks'] if r[3]=='water']
            return s
        a=measure()
        time.sleep(61)
        b=measure()
        ask(f,'play',length=12,commands=[dict(t=0,ops=[['hold','key.jump',False]])])
        c=measure()
        keys=['t','serverTick','serverTime','worldTime','framesRecorded','feet','velocity','held','entities','inventory','flow']
        different=[k for k in keys if a.get(k)!=b.get(k)]
        changed=[k for k in keys if b.get(k)!=c.get(k)]
        active=(not a['ground'] and a['velocity'][1]>0 and a['flow'] and 'flow' in changed and 'feet' in changed
                if point=='dam' else any(e['type']=='piglin' for e in a['entities']) and 'entities' in changed)
        info=dict(heldMs=b['ms']-a['ms'],during=different,after=changed,
                  passed=bool(active and not different and b['ms']-a['ms']>=60000),before=a,paused=b,resumed=c)
        print(f,info['heldMs'],different,changed,info['passed'],flush=True)
        write(f/'hold.json',info)
    finally:
        if not (f/'result.json').exists(): ask(f,'stop')

if __name__=='__main__': probe(sys.argv[1])
