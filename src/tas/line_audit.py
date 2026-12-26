"""Offline audit of one selected same-world prefix. Never issue a game request."""
import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

import line
from desk import ROOT, folder_path, read, require, sha
from fixed_batch import BIRTH, MANIFEST, manifest
sys.path.insert(0, str(ROOT/'tools/survey'))
import source

OW, NETHER, END = ('minecraft:'+k for k in ('overworld', 'the_nether', 'the_end'))
CHESTS = {(OW, (244,71,-222)): 'C02', (OW, (165,51,-321)): 'C04',
          (NETHER, (-165,82,59)): 'C37'}


def stock(s):
    items = Counter()
    for _, item, n, _ in s['serverInv']:
        items[item] += n
    return items


def at(s, run):
    return dict(t=s['global'], run=run, frame=s['t'], dimension=s['serverDimension'],
                feet=s['serverFeet'], health=s['serverHealth'], food=s['serverFood'])


class Progress:
    """First observations and simultaneous bag totals, never sums across retries."""
    def __init__(self):
        self.marks, self.changes, self.alarms = {}, [], []
        self.last, self.peak = {}, Counter()

    def observe(self, s, run):
        def mark(name, **extra):
            if name not in self.marks:
                self.marks[name] = dict(at(s, run), **extra)

        dim = s['serverDimension']
        if dim == NETHER:
            mark('nether')
        elif dim == OW and 'nether' in self.marks:
            mark('returned')
        elif dim == END:
            mark('end')
            if any(e['type']=='ender_dragon' and e.get('health', 1) <= 0 for e in s['entities']):
                mark('dragonZeroHP')
            if any(b[-1]=='end_portal' for b in s['nearbyBlocks']):
                mark('exitPortal')
        if s['screen'] == 'CreditsScreen' and 'end' in self.marks:
            mark('creditsScreen')
        if s['screen']=='GenericContainerScreen' and s['hit'].get('block')=='chest':
            pos = tuple(s['hit']['pos'])
            key = CHESTS.get((dim, pos))
            if key:
                mark(key, chest=pos)
        if dim == OW and s['portal']==9 and s['mask']==4095:
            mark('activeEndPortal')
        if dim == NETHER:
            for e in s['entities']:
                if e['type']=='piglin' and 'gold_ingot' in (e.get('main'), e.get('off')):
                    mark('piglinHoldingGold', entityFeet=e['feet'])
                if e['type']=='blaze':
                    mark('nearBlaze', entityFeet=e['feet'])
        counts = stock(s)
        beds = sum(n for k,n in counts.items() if k.endswith('_bed'))
        power = counts['blaze_powder'] + 2*counts['blaze_rod']
        for key, item, n in (
            ('firstLog','spruce_log',1), ('sixLogs','spruce_log',6),
            ('craftingTable','crafting_table',1), ('woodenPick','wooden_pickaxe',1),
            ('sixOre','iron_ore',6), ('dualFurnace','furnace',2), ('sixIngots','iron_ingot',6),
            ('ironPick','iron_pickaxe',1), ('bucket','bucket',1), ('water','water_bucket',1),
            ('spark','flint_and_steel',1), ('threeGoldBlocks','gold_block',3),
            ('rod','blaze_rod',1), ('pearl','ender_pearl',1), ('thirteenPearls','ender_pearl',13),
            ('tenObsidian','obsidian',10), ('twelveEyes','ender_eye',12)):
            if counts[item] >= n:
                mark(key, count=counts[item])
        if counts['iron_pickaxe'] and counts['bucket']:
            mark('ironTools')
        if counts['bread'] >= 7 and counts['apple'] >= 8:
            mark('villageFood')
        if 'C04' in self.marks and counts['fire_charge'] and counts['obsidian']>=2:
            mark('C04FireAndObsidian')
        if beds >= 4:
            mark('fourBeds', count=beds)
        if beds >= 5:
            mark('fiveBeds', count=beds)
        if power >= 12:
            mark('twelvePowderEquivalent', rods=counts['blaze_rod'], powder=counts['blaze_powder'])
        if dim==NETHER and power>=12 and counts['ender_pearl']>=13 and counts['obsidian']>=10:
            mark('lowABudget', inventory=counts)
        self.peak |= counts
        # During GUI edits stacks can leave the player's inventory temporarily.
        if not s['screen'] and not s['cursor'][1]:
            resources = {k:counts[k] for k in ('gold_block','gold_ingot','obsidian','string',
                        'blaze_rod','blaze_powder','ender_pearl','ender_eye')}
            resources['beds'] = beds
            if resources != self.last:
                self.changes.append(dict(at(s, run), inventory=resources))
                self.last = resources


def same_boundary(a, b, label, watch=False):
    fields = ['serverInv','serverHealth','serverFood','serverSelected','serverTime','serverDimension']
    if watch:
        fields.append('watch')
    require(all(a.get(k)==b.get(k) for k in fields) and line.close_pos(a['serverFeet'],b['serverFeet'])
            and all(abs((a[k]-b[k]+180)%360-180)<.01 for k in ('yaw','pitch')),
            'State discontinuity at '+label)


def verify_origin(f, parent, base):
    birth = parent=='birth'
    cp = BIRTH if birth else line.node(parent)
    warm = 34 if birth else 0
    run, cfg, control, plan, check = (read(f/(k+'.json')) for k in
        ('run','line-run','control','plan','restore-check'))
    require(run['source']=='restore' and Path(run['checkpoint']).resolve()==cp.resolve()
            and run['game']=='Java 1.16.1' and run['mod']==sha(f/'r3-client-dev.jar')
            and cfg['parent']==parent and cfg['sourceSHA256']==sha(cp/'checkpoint.json')
            and cfg['birth']==birth and cfg['base']==base and cfg['difficulty']=='NORMAL'
            and cfg['seed']==run['seed']==1764513580 and cfg['rng']=='vanilla'
            and cfg['warmup']==warm==control['warmup']==control['serverTick']
            and control['group']=='line' and control['age']==base+70 and control['positionSynced']
            and control['client3x3'] and not plan['prepare'] and plan['mode']=='restore'
            and not (f/'handoff.json').exists() and not (f/'development-handoff.json').exists(),
            'Invalid game or source config at '+f.name)
    s = check['actual']
    line.validate(s)
    require(check['node']==parent and s['t']==0 and s['global']==base and s['serverTick']==warm,
            'Bad restore boundary '+parent)
    same_boundary(read(f/'ready.json'),s,f.name)
    ref = read(cp/'checkpoint.json')['state']
    if birth:
        require(not s['serverInv'] and s['serverDimension']==OW and line.close_pos(s['feet'],ref['feet']),
                'Missing empty natural spawn')
    else:
        same_boundary(ref,s,parent,watch=True)
    return cfg, s


def verify_events(f, limit, base, progress):
    """Use only submitted ticks up to the selected save, even in a longer JVM."""
    submitted = []
    saves = set()
    playing = None
    with (f/'events.jsonl').open('rb') as events:
        for raw in events:
            e = json.loads(raw)
            t, kind = e['t'], e['event']
            require(t <= limit and kind not in ('development_handoff','development_handoff_complete',
                    'fixture_only'), f'Unexpected event {f.name} t{t}')
            if kind=='request':
                q = e['q']
                if q['op'] in ('play','run'):
                    playing = (t,q)
                elif q['op']=='save':
                    saves.add(t)
                    if t==limit:
                        break
            elif kind=='alarm':
                progress.alarms.append(dict(t=base+t, run=f.name, frame=t, reason=e['reason']))
            elif kind=='paused':
                require(playing is not None, 'Unpaired pause '+f.name)
                first,q = playing
                require(first==len(submitted) and first<=t<=first+q.get('length',limit),
                        f'Unaccounted play ticks at {f.name} t{t}')
                rows = {r['t']:r for r in q.get('commands', [])}
                submitted.extend(dict(rows.get(i-first,{}),t=i) for i in range(first,t))
                playing = None
    require(limit in saves and len(submitted)==limit, 'Incomplete request history '+f.name)
    return submitted, saves


def verify_node(m, cfg, submitted, saves):
    a, b = m['start']-cfg['base'], m['stop']-cfg['base']
    cp = line.node(m['name'])
    clip = read(cp/'inputs.json')
    require(m['source']==m['run'] and m['config']==cfg and m['base']==cfg['base']
            and m['frames']==[a,b] and b in saves and m['state']['t']==b
            and m['state']['serverTick']==cfg['warmup']+b and m['keys']=='released'
            and clip['length']==len(clip['commands'])==b-a and clip['sourceStart']==m['start']
            and clip['commands']==[dict(r,t=i) for i,r in enumerate(submitted[a:b])],
            'Inconsistent saved input interval '+m['name'])
    return dict(name=m['name'], parent=m['parent'], sha256=sha(cp/'checkpoint.json'),
                parentSHA256=m['parentSHA256'], start=m['start'], stop=m['stop'], note=m['note'],
                inputs=str(cp/'inputs.json'), inputsSHA256=m['inputsSHA256'], frames=[a,b],
                inventory=stock(m['state']), **at(m['state'],m['run']))


def verify_run(seg, nodes, progress):
    f = folder_path(seg['run'])
    base, limit = seg['start'], seg['stop']-seg['start']
    cfg, initial = verify_origin(f,nodes[0]['parent'],base)
    submitted, saves = verify_events(f,limit,base,progress)
    reports = [verify_node(m,cfg,submitted,saves) for m in nodes]
    boundaries = {m['stop']-base:m['state'] for m in nodes}
    boundaries[0] = initial
    with (f/'inputs.jsonl').open('rb') as journal, (f/'states.jsonl').open('rb') as states, \
            (f/'frames.csv').open(encoding='ascii',newline='') as frames:
        index = csv.DictReader(frames)
        for i in range(limit+1):
            frame = next(index,None)
            label = f'{f.name} t{i} global {i+base}'
            require(frame and int(frame['frame'])==int(frame['tick'])==i and int(frame['ms'])==50*i,
                    'Missing frame index '+label)
            if i==limit:
                s = boundaries[i]
            else:
                row, s = json.loads(next(journal,b'null')), json.loads(next(states,b'null'))
                require(row and s and row==submitted[i] and set(row)<={'t','ops','look','expect'}
                        and all(op[0] in ('hold','tap','close_screen','click_slot') for op in row.get('ops',[])),
                        'Input journal differs from request '+label)
                if i in boundaries:
                    same_boundary(boundaries[i],s,label)
            require(s['t']==i and s['global']==base+i and s['serverTick']==cfg['warmup']+i
                    and s['serverTime']==70+base+i and s['framesRecorded']==i+1
                    and s['mode']=='SURVIVAL' and s['difficulty']=='NORMAL' and s['serverHealth']>0,
                    'Survival clock or frame mismatch '+label)
            if not base or i:
                progress.observe(s,f.name)
    return reports


def audit(name='head'):
    selected = read(line.HEAD) if name=='head' else None
    if selected:
        name = selected['name']
        require(selected['sha256']==sha(line.node(name)/'checkpoint.json')
                and selected['stop']==line.meta(name)['stop'], 'Changed selected checkpoint')
    require(sha(BIRTH/'checkpoint.json')==MANIFEST and manifest(BIRTH/'world')==read(BIRTH/'checkpoint.json')['files'],
            'Original birth changed')
    chain, parts = line.history(name,True), line.segments(name)
    require(chain and len({p['run'] for p in parts})==len(parts), 'Empty chain or reused JVM')
    progress = Progress()
    records = []
    for part in parts:
        nodes = [m for m in chain if m['run']==part['run']]
        records.extend(verify_run(part,nodes,progress))
    final = chain[-1]['state']
    nbt = source.nbt(line.node(name)/'world/level.dat')['Data']
    fight = nbt.get('DragonFight',{})
    # Before the first End visit vanilla's placeholder DragonKilled can already be true.
    marks = progress.marks
    kill = bool('end' in marks and fight.get('DragonKilled') and fight.get('ExitPortalLocation')
                and ('dragonZeroHP' in marks or 'exitPortal' in marks))
    credits = bool('end' in marks and ('creditsScreen' in marks or nbt['Player'].get('seenCredits')))
    complete = kill and credits
    return dict(name=name, chainVerified=True, complete=complete, passed=complete, dragonConfirmed=kill,
                creditsConfirmed=credits, ticks=final['global'], expectedFrames=final['global']+1,
                frameIndexVerified=True, videoDecoded=False, seed=1764513580, difficulty='NORMAL',
                birthSHA256=MANIFEST, nodes=records, segments=parts, milestones=marks,
                alarms=progress.alarms, peakInventory=progress.peak, resourceHistory=progress.changes,
                final=records[-1], note='Selected prefix only. Milestones use server inventory and '
                'observed interactions. Per-item peaks need not coincide. Video decode is checked on export.')


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('name',nargs='?',default='head')
    cli.add_argument('--out',type=Path)
    cli.add_argument('--require-clear',action='store_true')
    args = cli.parse_args()
    report = audit(args.name)
    if args.out:
        require(args.out.suffix.lower()=='.json' and not args.out.exists(),'Choose a new JSON output')
        args.out.parent.mkdir(parents=True,exist_ok=True)
        with args.out.open('x',encoding='utf8') as out:
            json.dump(report,out,indent=2,ensure_ascii=False)
            out.write('\n')
        print({k:report[k] for k in ('name','ticks','chainVerified','complete')},
              {k:v['t'] for k,v in report['milestones'].items()})
    else:
        print(json.dumps(report,indent=2,ensure_ascii=False))
    if args.require_clear and not report['complete']:
        sys.exit(2)
