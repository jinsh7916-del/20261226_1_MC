"""Freeze a complete tape before launch. No state is read to select inputs."""
from desk import *
from replay import tape, stream
from start_replay import clean_slots, village
from start import Tape
from edit import edit

SPAWN=RUNS/'20261223-233055-996345-spawn'
OUT=ROOT/'tas'
CP=SPAWN/'checkpoints/birth'

def compile_a():
    original=tape(SPAWN,10038)
    sections=read(OUT/'start/opening.json')['sections']
    for p in sorted((SPAWN/'drafts').glob('*.json')):
        tick,tag=p.stem.split('-',1)
        sections.append(dict(t=int(tick),length=read(p)['length'],name=tag))
    original.update(sections=sections,mode='authoring',source=SPAWN.name)
    write(OUT/'authored-A.json',original)
    a=village(clean_slots(original))
    # Trial 7: if spare cobble is already in slot 25 all mined drops stack
    # there and a bed steals slot 0. Seed slot 0 with two cobble after ascent.
    guard=Tape().wait(3682).key('inventory').wait(2)
    for slot,button,kind in [(25,0,'SWAP'),(37,0,'PICKUP'),(36,1,'PICKUP'),(36,1,'PICKUP'),(37,0,'PICKUP')]:
        guard.click(slot,button,kind,0)
    guard.wait(2).close()
    # main-fixed2: a stray stick occupied slot 1. Vanilla then moved the
    # crafted sticks into that stack, leaving an empty wooden pick handle.
    clean=dict(t=550,ops=[['click_slot',i,1,'THROW'] for i in (36,37,38)])
    a['commands']=sorted(a['commands']+list(guard.rows.values())+[clean],key=lambda r:r['t'])
    a['mode']='A'
    a['sections']=[dict(r,t=r['t']+40*(r['t']>=4170)+66*(r['t']>=4771)) for r in sections]
    a['sections']+= [dict(t=4170,name='first-bed-collect',length=40),dict(t=4811,name='third-bed-collect',length=66)]
    a['sections'].sort(key=lambda r:r['t'])
    write(OUT/'main-A.json',a)
    return a

def join(a,b):
    rows=a['commands']+[dict(r,t=a['length']+r['t']) for r in b['commands']]
    sections=a['sections']+[dict(r,t=a['length']+r['t']) for r in b['sections']]
    n=a['length']+b['length']
    require(len(rows)==len({r['t'] for r in rows}) and all(0<=r['t']<n for r in rows),'duplicate or invalid input')
    require(all(x['t']+x['length']==y['t'] for x,y in zip(sections,sections[1:]+[{'t':n}])),'section gaps')
    return dict(format='r3.tas.v1',game='1.16.1',seed=1764513580,mode='fixed with disclosed C37 development supply',
                checkpoint=str(CP.relative_to(ROOT)),split=a['length'],length=n,commands=rows,sections=sections)

def run(data,label):
    f=launch(label=label,checkpoint=CP)
    write(f/'fixed.json',data)
    try:
        r=ask(f,'play',length=data['length'],commands=data['commands'])
        print('End state',r['t'],r['dimension'],r['feet'],r['inventory'],flush=True)
        ask(f,'save')
    finally:
        if not (f/'result.json').exists(): ask(f,'stop')
    return f

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('op',choices=['compile','run'])
    cli.add_argument('--file',type=Path)
    cli.add_argument('--label',default='full')
    args=cli.parse_args()
    if args.op=='compile':
        write(args.file or OUT/'candidate.json',join(compile_a(),read(OUT/'return/natural.json')))
    else:
        path=args.file or OUT/'main.json'
        f=run(read(path),args.label)
        if path.resolve() in (OUT/'main.json',OUT/'shore.json'):
            from verify_run import audit
            report=audit(f,f/'fixed.json',True)
            print('Verification',f/'verification.json',report['passed'],flush=True)
            if not report['passed'] or not report['singleSubmission']: sys.exit(1)
