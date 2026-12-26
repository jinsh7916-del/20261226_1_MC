"""Run a new C04 test copy. Never point at a natural-spawn session."""
import sys
from cast import OUT, TABLE, extract, compare, clip, save, pack, send, show, json, readlog, join, chunk, ROOT
from desk import ask, launch

POUR=TABLE['stages'][1]['five_pour_reference']
WATCH=[[47,56,69],[-32,56,91],[-165,82,59],[-164,82,59],
       POUR['water'], *POUR['lava_sources'], *POUR['cast_order'],
       [167,51,-319],*[ [x,y,-320] for x in (167,168) for y in (51,52,53) ]]


def inspect(folder):
    states=readlog(folder/'states.jsonl')
    hist=readlog(ROOT/TABLE['clips']['c04']['source']/'states.jsonl')
    ref={s['tick']-207:s for s in hist}
    first={}
    change=[]
    for i,s in enumerate(states):
        if i<235:
            for k in ('hand','inventory','feet','velocity','selected','yaw','pitch','ground'):
                if k not in first and s[k]!=ref[i][k]:
                    first[k]=dict(t=i, expected=ref[i][k],actual=s[k])
        if s['dimension']=='minecraft:overworld':
            for j,(pos,block) in enumerate(s.get('watch',[])):
                before=states[i-1]['watch'][j][1] if i>0 else ''
                if block!=before:
                    change.append(dict(t=i,pos=pos,before=before,after=block))
    save(folder/'cast-watch.json',dict(first=first,changes=change))
    print('cast',first)
    print('water',[(q['t'],q['pos']) for q in change if 'minecraft:obsidian' in q['after']])
    print('ignition',[(q['t'],q['pos']) for q in change if 'minecraft:nether_portal' in q['after']])


def begin(label):
    folder=launch(case='C04',label=label)
    print(folder,flush=True)
    (OUT/f'{label}.txt').write_text(folder.name,encoding='utf8')
    show(ask(folder,'watch',points=WATCH))
    return folder


def test(label,negative=False,stop=False):
    f=begin(label)
    prefix=extract()
    s=send(f,'pour',prefix)
    inspect(f)
    print(s['watch'])
    if not all('minecraft:nether_portal' in row[1] for row in s['watch'][-6:]):
        print('Not lit. Kept paused for inspection.')
        return
    send(f,'no-jump' if negative else 'c04',clip(negative))
    compare(f,prefix['length'],negative)
    if stop:
        pack(f,label+'.json')
        ask(f,'stop')
    else:
        send(f,'enter',chunk(110))


def replay(label,filename,resume=False):
    tape=json.loads((OUT/filename).read_bytes())
    f=begin(label)
    save(f/'cast-sections.json',tape['sections'])
    send(f,'replay',dict(length=tape['length'],commands=tape['commands']))
    clip_t=next(s['t'] for s in tape['sections'] if s['name']=='c04')
    inspect(f)
    compare(f,clip_t)
    if not resume:
        ask(f,'save')
        ask(f,'stop')


def combined(label,normal=False,corner=False):
    """Single uninterrupted input submission. Only the explicit C37 row requests supplies."""
    import return_route
    a=json.loads((OUT/'double-cage.json').read_bytes())
    if normal:
        from cast_route import nether
        a['commands']=join(return_route.interval(a,0,378),nether(corner=corner))['commands']
        if corner:
            a['sections']=[s for s in a['sections'] if s['t']<3255]+[
                dict(t=3255,name='C37-east-corner',length=85)]
    b=json.loads((ROOT/'tas/return/trade.json').read_bytes())
    # 234518 cast-end1 had seven mined netherrack left at C37. The eighth
    # was never picked up, so the top support failed. Use three of the
    # polished bricks obtained by opening the bastion instead, on all takes.
    rows={r['t']:r for r in b['commands']}
    rows[200]['ops'].append(['click_slot',9,4,'SWAP'])
    for t in (364,393):
        assert rows[t]['ops']==[['tap','key.hotbar.8']]
        rows[t]['ops']=[['tap','key.hotbar.5']]
    offset=a['length']+6
    tape=join(a,dict(length=6,commands=[dict(t=0,handoff='C37')]),b)
    sections=a['sections']+[dict(name='development-C37',t=a['length'],length=6)]+[
        dict(step,t=offset+step['t']) for step in b['sections']]
    data=dict(label='Development only, old C04 partial fixture, no mob combat or barter',
        setup='C04',handoff=dict(t=a['length'],items=dict(ender_pearl=13,blaze_powder=12)),
        sections=sections,**tape)
    save(OUT/('c04-end-corner.json' if corner else 'c04-end-neutral.json' if normal else 'c04-end.json'),data)
    f=begin(label)
    save(f/'c04-end.json',data)
    try:
        s=send(f,'c04-end',tape)
        save(f/'cast-end.json',s)
        inspect(f)
        compare(f,235)
        report=return_route.compare(f,offset+532)
        print('West',report['firstDeviation'],report['finalMask'],report['activePortal'])
        print('In End',s['dimension']=='minecraft:the_end',s['feet'],flush=True)
        ask(f,'save')
    finally:
        if not (f/'result.json').exists():
            ask(f,'stop')


if __name__=='__main__':
    if len(sys.argv)==2:
        test(sys.argv[1],False,False)
    elif sys.argv[2]=='combined':
        combined(sys.argv[1])
    elif sys.argv[2]=='neutral':
        combined(sys.argv[1],True)
    elif sys.argv[2]=='corner':
        combined(sys.argv[1],True,True)
    elif sys.argv[2]=='negative':
        test(sys.argv[1],True,True)
    else:
        replay(sys.argv[1],sys.argv[2],len(sys.argv)>3 and sys.argv[3]=='resume')
