"""C04 fixed tape and authoring desk. Run with -B -X utf8 from project root.

The old laboratory is used only as a pre-measurement fixture. Never use
the fixture setup to join the natural-spawn tape. All post-start actions
come from rows in this tape, including mining the Nether building supply.
"""
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'tas/cast'
OUT.mkdir(parents=True, exist_ok=True)
TABLE = json.loads((ROOT/'TABLE/MC-R3-Step1-TAS.json').read_bytes())
CLIP = TABLE['clips']['c04']
DEMO = ROOT / CLIP['source']


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2)+'\n', encoding='utf8')


def readlog(path):
    return [json.loads(l) for l in path.read_bytes().splitlines()]


def extract():
    # Use recorded input events ONLY. The original trajectory is never passed
    # to the new client. Ack delays can change across the two tick schedulers.
    for name, digest in CLIP['source_sha256'].items():
        if hashlib.sha256((DEMO/name).read_bytes()).hexdigest() != digest:
            raise ValueError('Historical evidence changed ' + name)
    events = readlog(DEMO/'events.jsonl')
    first = next(r['tick'] for r in events if r['event']=='start')
    stop = CLIP['source_samples_inclusive'][0]
    tape = {}
    for e in events:
        t = e['tick']-first
        if not first <= e['tick'] < stop or e['event'] not in ('aim','tap','key'):
            continue
        row = tape.setdefault(t, dict(t=t))
        if e['event']=='aim':
            assert 'ops' not in row
            row['look'] = [e['yaw'],e['pitch']]
        else:
            row.setdefault('ops',[]).append(['tap',e['key']] if e['event']=='tap'
                else ['hold',e['key'],e['down']])
    return dict(length=stop-first,commands=list(tape.values()))


def clip(negative=False):
    rows = json.loads(json.dumps(CLIP['commands']))
    if negative:
        # Mutate a single press; keep the redundant release and every other op.
        rows[0]['ops'].remove(['hold','key.jump',True])
    return dict(length=CLIP['length'],commands=rows)


def compare(folder, offset, negative=False):
    states = readlog(folder/'states.jsonl')
    fields = TABLE['semantics']['reference_pre_fields']
    fail = {}
    deltas = []
    for expected in CLIP['reference_pre']:
        t = expected[0]
        s = states[t+offset]
        assert s['t']==t+offset
        actual = [t, *s['feet'], *s['velocity'], int(s['ground']), s['yaw'], s['pitch'],
                  s['selected'],s['screen'],s['eyes'],s['mask'],s['portal']]
        diff = {}
        for i, (name, a, b) in enumerate(zip(fields,expected,actual)):
            err = abs(a-b) if isinstance(a,(float,int)) else int(a!=b)
            if i==8:
                err=abs((b-a+180)%360-180)
            if err > (1e-4 if i in (8,9) else 1e-8):
                diff[name]=dict(expected=a,actual=b,error=err)
                fail.setdefault(name, t)
        if diff:
            deltas.append(dict(t=t,absolute=t+offset,difference=diff))
    final = states[offset+32]
    result = dict(source=CLIP['source'],offset=offset,negative=negative,
        expectedTicks=33,firstDeviation=deltas[0] if deltas else None,
        firstPerField=fail,differingTicks=len(deltas),endFeet=final['feet'],
        entryInventory=states[offset]['inventory'],inventoryMatches=(
            states[offset]['inventory']==CLIP['entry_observed']['inventory']),
        tolerances=dict(angles=1e-4,other=1e-8),deltas=deltas)
    save(folder/'cast-compare.json',result)
    print({k:v for k,v in result.items() if k!='deltas'})
    return result


def join(*parts):
    tape=[]
    offset=0
    for p in parts:
        for row in p['commands']:
            assert 0 <= row['t'] < p['length']
            tape.append(dict(row,t=offset+row['t']))
        offset+=p['length']
    return dict(length=offset,commands=tape)


def chunk(length, *rows):
    """Format (tick, yaw|None, pitch|None, '+forward', '-attack', 'use', ...)."""
    changes={}
    for t,yaw,pitch,*keys in rows:
        assert 0<=t<length,(t,length)
        row=changes.setdefault(t,dict(t=t))
        if yaw is not None:
            assert 'look' not in row
            row['look']=[yaw,pitch]
        for key in keys:
            op=['hold','key.'+key[1:],key[0]=='+'] if key[0] in ('-','+') else ['tap','key.'+key]
            row.setdefault('ops',[]).append(op)
    return dict(length=length,commands=[changes[t] for t in sorted(changes)])


def show(s):
    print(s['t'], s['dimension'], 'feet',s['feet'], 'v', s['velocity'], 'ground',s['ground'],
          'hit',s['hit'],'hand',s['hand'], s['inventory'],flush=True)


def send(folder, name, data):
    import desk
    # Save each draft before submitting its inputs, including any failed takes.
    path=folder/'cast-drafts'
    path.mkdir(exist_ok=True)
    pre=desk.ask(folder)
    save(path/f"{pre['t']:06d}-{name}.json",data)
    s=desk.ask(folder,'play',**data)
    show(s)
    assert s['t']==pre['t']+data['length']
    return s


def pack(folder, filename):
    sections=[]
    tape=[]
    t=0
    for path in sorted((folder/'cast-drafts').glob('*.json')):
        tick, name=path.stem.split('-',1)
        assert int(tick)==t
        data=json.loads(path.read_bytes())
        manifest=folder/'cast-sections.json'
        if name=='replay' and manifest.exists():
            spans=json.loads(manifest.read_bytes())
            assert t==0 and sum(s['length'] for s in spans)==data['length']
            sections.extend(spans)
        else:
            sections.append(dict(t=t,name=name,length=data['length']))
        tape.append(data)
        t+=data['length']
    total=join(*tape)
    save(OUT/filename,dict(label='Development only, original R3 C04 fixture, peaceful',
        source=folder.name, sections=sections,**total))
    return total


if __name__=='__main__':
    save(OUT/'five-original.json',extract())
    save(OUT/'c04.json',clip())
    save(OUT/'c04-no-jump.json',clip(True))
