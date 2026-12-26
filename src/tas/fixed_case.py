"""Offline evidence for the R3 village failure. Does not import or invoke the launcher."""
import argparse
from collections import Counter
import json
from math import floor
from pathlib import Path
import sys
from uuid import UUID

from fixed_compare import RUNS, ROOT, HISTORY, SPECIES, read, detail_at, chunk
sys.path.insert(0, str(ROOT/'tools/survey'))
import source

BIRTH = RUNS/'20261223-233055-996345-spawn/checkpoints/birth/world'
MASK = (1 << 64)-1
CHECKS = (0,1,131,208,211,530,543,550,551,576,596,597,632,3537,3541,3544,3545,3558,
          4051,4052,4053,4064,4065,4070,4082,4136,4157,4158,4382,4445,4449,4450)


def stream_id(name):
    h = 0xcbf29ce484222325 ^ 1764513580
    for c in name:
        h = ((h ^ ord(c)) * 0x100000001b3) & MASK
    h = ((h ^ (h >> 30)) * 0xbf58476d1ce4e5b9) & MASK
    h = ((h ^ (h >> 27)) * 0x94d049bb133111eb) & MASK
    return format(h ^ (h >> 31), 'x')


def validate_birth(row):
    """Match the loaded UUID to the real birth chunk, independently of JVM entity numbers."""
    totals = Counter()
    matches = []
    for kind,dim,animal,uid,seq,feet,velocity,age,rng in row['lifecycle']:
        if kind!='load' or animal not in SPECIES or dim!='overworld':
            continue
        x,_,z = feet
        region = source.chunk(0,floor(x/16),floor(z/16),BIRTH)
        saved = next((e for e in region['Entities'] if 'UUID' in e and
                      str(UUID(bytes=bytes(e['UUID'])))==uid), None)
        expected = stream_id(f'minecraft:overworld/minecraft:{animal}/nbt/{uid}/{seq}')
        found = bool(saved and saved['id']=='minecraft:'+animal and saved['Pos']==feet)
        matched = rng.split(':')[0]==expected
        senses = '/sensor='+stream_id(expected+'/sensor')+':'
        totals[animal] += 1
        matches.append(dict(type=animal,uuid=uid,feet=feet,exactBirth=found,sourceId=expected,
                            sourceMatch=matched,sensorBeforeTick=senses in rng,load=rng))
    return dict(counts=totals,matched=sum(m['sourceMatch'] and m['exactBirth'] for m in matches),
                records=matches)


def chunk_summary(folder,row):
    groups = {}
    for dim,data in detail_at(folder,'chunks',row['t'],row['chunks']).items():
        groups[dim] = dict(levelCounts=Counter(chunk(val)[2] for val in data), total=len(data))
        if 'minecraft:'+dim == row['dimension']:
            x,_,z=row['motion'][0]
            groups[dim]['aroundPlayer'] = [chunk(v) for v in data if
                    abs(chunk(v)[0]-floor(x/16))<=1 and abs(chunk(v)[1]-floor(z/16))<=1]
    return groups


def client_key(row):
    return {k:row[k] for k in ('feet','velocity','ground','hand','selected','hit','screen','inventory','breaking')}


def at(folder,name,points):
    result={}
    with (folder/(name+'.jsonl')).open('rb') as journal:
        for line in journal:
            row=json.loads(line)
            if row['t'] in points:
                result[row['t']]=row
            if row['t']>=max(points):
                break
    return result


def opening(folder):
    warm=at(folder,'warmup',[-34])[-34]
    server=at(folder,'server',CHECKS)
    initial=server[0]
    drops=[]
    for t in (131,530,551):
        if t not in server:
            continue
        row=server[t]
        for e in row['lifecycle']:
            if e[0]!='load' or e[2]!='item':
                continue
            name=next((d[0] for d in row['drops'] if d[4]==e[3]),None)
            pos=[floor(x) for x in e[5]]
            drops.append(dict(t=t,uuid=e[3],item=name,feet=e[5],velocity=e[6],rng=e[8],
                              blockPos=pos,birth=source.name(0,*pos,BIRTH),
                              saved=source.name(0,*pos,folder/'instance/saves/R3Lab'),
                              dropStream=row['streams'].get('minecraft:overworld/drop')))
    return dict(run=folder.name,control=read(folder/'control.json'),birth=validate_birth(warm),
                t0Chunks=chunk_summary(folder,initial),t0OrderCount=len(detail_at(folder,'order',0,initial['order'])),
                firstSpawns=drops)


def main_case(folder):
    active=at(folder,'states',CHECKS)
    hist=at(RUNS/HISTORY[0],'states',CHECKS)
    server=at(folder,'server',CHECKS)
    inputs=at(folder,'inputs',CHECKS)
    tape=read(folder/'fixed.json')
    commands={c['t']:c for c in tape['commands']}
    evidence=[]
    for t,cur in active.items():
        r=server[t]
        items=[d for d in r['drops'] if d[0] in ('stick','spruce_log')]
        evidence.append(dict(t=t,section=next(s['name'] for s in tape['sections'] if s['t']<=t<s['t']+s['length']),
                             planned=commands.get(t,{'t':t}),accepted=inputs.get(t),historical=client_key(hist[t]),
                             client=client_key(cur),serverInteractions=r['interactions'],serverDrops=items,
                             contacts=r['contacts'],serverInventory=r['inventory']))
    return dict(reference=HISTORY[0],candidate=folder.name,samples=evidence)


def approach(folder):
    """Separate C37 pushes and a missed pad before throwing from post-throw landing differences."""
    v=read(folder/'verification.json')
    sample=dict(run=folder.name,marks=v['milestones'],stop=v['stopReason'],
                pad=v['checks'].get('pad'),contacts=[],server=[],client=[])
    focus={10132,10139,10144,10149,10205,10282,10283,10291,10292,10309,10310,10321,
           v['milestones'].get('landed'),v['ticks']}
    with (folder/'server.jsonl').open('rb') as journal:
        for line in journal:
            r=json.loads(line)
            t=r['t']
            if t<9900:
                continue
            for push in r['contacts']:
                if push[0]=='piglin':
                    sample['contacts'].append(dict(t=t,push=push))
            if t in focus:
                sample['server'].append({k:r[k] for k in ('t','motion','interactions','projectiles')})
            if r['streams'].get('pearl'):
                sample.setdefault('pearl',dict(t=t,throw=r['streams']['pearl']))
    with (folder/'states.jsonl').open('rb') as journal:
        for line in journal:
            row=json.loads(line)
            t=row['t']
            if t in focus:
                sample['client'].append(dict(t=t,**client_key(row)))
            if 10282<=t<=10309 and row['feet'][1]<82:
                sample.setdefault('belowPadBeforeThrow',t)
            if 'landed' in v['milestones'] and t>v['milestones']['landed'] and (
                    row['dimension']=='minecraft:the_nether' and row['feet'][1]<v['landing'][1]):
                sample.setdefault('belowLanding',t)
    return sample


def report(batch):
    data=read(batch/'summary.json')
    if not data['formal']:
        raise ValueError('formal evidence required')
    c=[RUNS/r['run'] for r in data['trials'] if r['group']=='C']
    result=dict(batch=batch.name,tape=data['tape'],openings=[opening(f) for f in c])
    if data['tape']=='main':
        result['failure']=main_case(c[0])
        result['C37']=[approach(RUNS/r['run']) for r in data['trials'] if 'C37' in r['milestones']]
    return result


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('batch',type=Path)
    cli.add_argument('--out',type=Path,required=True)
    args=cli.parse_args()
    args.out.write_text(json.dumps(report(args.batch),indent=2,ensure_ascii=False)+'\n',encoding='utf8')
