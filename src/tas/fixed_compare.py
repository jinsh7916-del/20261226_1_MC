"""Offline fixed-world comparison. No connection to the player or running JVM.

    python -B -X utf8 src/tas/fixed_compare.py --history --out tas/fixed/history.json
    python -B -X utf8 src/tas/fixed_compare.py REF_DIR RUN_DIR
    python -B -X utf8 src/tas/fixed_compare.py --batch BATCH_DIR --out comparisons.json

All prefixes are lengths. For N accepted inputs, the client input-pre samples
are t=0..N-1. A possible rejected row at t=N is reported separately. Server
samples are boundaries, t=0 before input and t=1..N after each accepted tick.
"""
import argparse
from base64 import b64encode
from collections import Counter
from hashlib import sha256
import json
from math import dist
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / 'runs/tas-step1'
MAIN_SHA = 'ba4458eaa3654d10e7965983ce0e798d7468e6254d2957a5fbd146eb933818c3'
HISTORY = ['20261223-235335-630037-full-1', '20261223-235535-880928-full-2',
           '20261223-235841-020039-full-3', '20261223-235843-692213-full-4',
           '20261223-235917-140705-full-5']
MARKS = ('beds', 'water', 'C04', 'nether', 'east', 'westCage', 'C37', 'assisted',
         'throwInput', 'thrown', 'landed', 'returned', 'end')
SPECIES = ('villager', 'cat', 'sheep', 'piglin')


def read(path):
    return json.loads(path.read_bytes())


def checked(row, t, path):
    if row['t'] != t:
        raise ValueError(f'{path} expected t={t}, got {row["t"]}')
    return row


def fields(r):
    """Legacy nearby state is a multiset. Ignore runtime IDs even for hits."""
    entities = r['entities']
    mobs = sorted([e['type'], e['feet'], e['velocity']] for e in entities if 'health' in e)
    drops = sorted([e['item'], e['count'], e['feet'], e['velocity']] for e in entities if 'item' in e)
    hit = {k: v for k, v in r['hit'].items() if k != 'id'}
    return dict(clock=[r['serverTick'], r['serverTime']], worldTime=r['worldTime'],
                mobs=mobs, drops=drops, inventory=sorted(r['inventory']),
                hit=hit, gameplayHit=None if r['screen'] else hit,
                target={k: v for k, v in hit.items() if k != 'point'},
                motion=[r['feet'], r['velocity']], feet=r['feet'], velocity=r['velocity'],
                ground=r['ground'], collision=[r['collision'], r['verticalCollision']],
                screen=r['screen'], container=[r['handler'], r['slots'], r['cursor']],
                dimension=r['dimension'], view=[r['yaw'], r['pitch']], held=r['held'],
                hand=[r['selected'], r['hand'], r['count']])


def server_fields(r):
    result = {k: v for k, v in r.items() if k not in ('t', 'ms', 'focused', 'framesRecorded', 'hashes')}
    if 'mobs' in r:
        # Separate physical paths from identity-sensitive comparisons. Unlike
        # the active update order, nearby entities form an unordered multiset.
        result['mobs'] = sorted(r['mobs'], key=lambda m: (m[0], m[1]))
        result['mobPhysics'] = sorted([m[0], m[2], m[3]] for m in result['mobs'])
        result['dropPhysics'] = sorted(d[:4] for d in r['drops'])
        for kind in SPECIES:
            group = [m for m in result['mobs'] if m[0].split(':')[-1] == kind]
            result['mobs.'+kind] = group
            result['path.'+kind] = sorted([m[2], m[3]] for m in group)
            result['behavior.'+kind] = {m[1]: r['behavior'].get(m[1]) for m in group}
            result['contacts.'+kind] = [c for c in r['contacts'] if c[0].split(':')[-1] == kind]
    if isinstance(r.get('streams'), dict):
        result['pearl'] = r['streams'].get('pearl')
    if 'lifecycle' in r:
        # Keep one identity's local history in temporal order. Raw callbacks
        # across different entities are compared separately via lifecycle.jsonl.
        events = result['lifecycle'] = sorted(r['lifecycle'], key=lambda e: e[3])
        for kind in SPECIES:
            result['lifecycle.'+kind] = [e for e in events if e[2].split(':')[-1] == kind]
    return result


def sample_difference(t, a, b):
    """Keep a differing element even when a large value must be abbreviated."""
    result = dict(t=t, reference=a, observed=b)
    if isinstance(a, list) and isinstance(b, list) and max(len(a), len(b)) > 20:
        i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        result.update(firstIndex=i, sizes=[len(a), len(b)], reference=a[i:i+3], observed=b[i:i+3])
    if isinstance(a, dict) and isinstance(b, dict) and max(len(a), len(b)) > 20:
        keys = [k for k in sorted(a.keys() | b.keys()) if k not in a or k not in b or a[k] != b[k]]
        result.update(changedKeys=len(keys), sizes=[len(a), len(b)],
                      reference={k: a[k] for k in keys[:3] if k in a},
                      observed={k: b[k] for k in keys[:3] if k in b})
    return result


def diff_states(left, right, samples, extract, tape=None, start=0):
    first, different, last = {}, Counter(), {}
    episodes = []
    coverage = {k: dict(reference=0, observed=0, both=0) for k in SPECIES}
    with left.open('rb') as a, right.open('rb') as b:
        for t in range(start, start+samples):
            x = extract(checked(json.loads(a.readline()), t, left))
            y = extract(checked(json.loads(b.readline()), t, right))
            if extract is server_fields:
                for kind, counts in coverage.items():
                    here = bool(x.get('mobs.'+kind))
                    there = bool(y.get('mobs.'+kind))
                    counts['reference'] += here
                    counts['observed'] += there
                    counts['both'] += here and there
            if tape and x['motion'] != y['motion']:
                if not episodes or episodes[-1]['last'] != t-1:
                    episodes.append(dict(start=t, section=section(tape, t), reference=x['motion'],
                                         observed=y['motion'], maxDistance=None))
                episode = episodes[-1]
                episode['last'] = t
                if x['dimension'] == y['dimension']:
                    d = dist(x['feet'], y['feet'])
                    if episode['maxDistance'] is None or d > episode['maxDistance']:
                        episode.update(maxDistance=d, maxTick=t)
            for k in dict.fromkeys((*x, *y)):
                different.setdefault(k, 0)
                if k in x and k in y and x[k] == y[k]:
                    continue
                if k not in first:
                    first[k] = sample_difference(t, x.get(k), y.get(k))
                different[k] += 1
                last[k] = t
    report = dict(start=start, samples=samples, first=first,
                  prefix={k: first[k]['t']-start if k in first else samples for k in different},
                  different=dict(different), last=last)
    if extract is server_fields:
        report['speciesTicks'] = coverage
    if tape:
        for e in episodes:
            e['rejoined'] = e['last']+1 if e['last']+1 < start+samples else None
        report['motionEpisodes'] = episodes
    return report


def verify_detail(line, digest, path):
    data = line.rstrip().partition(b',"data":')[2][:-1]
    if b64encode(sha256(data).digest()).decode().rstrip('=') != digest:
        raise ValueError(f'{path} digest mismatch')


def detail_at(folder, name, t, digest):
    """Resolve a change-only ServerTrace record even if it dates from warmup."""
    with (folder/(name+'.jsonl')).open('rb') as f:
        for line in f:
            record = json.loads(line)
            if record['t'] > t:
                break
            if record['sha256'] == digest:
                verify_detail(line, digest, f.name)
                return record['data']
    raise ValueError(f'{folder} {name} missing detail at t={t}')


def chunk(packed):
    """1.16.1 BlockPos.asLong(chunkX, level, chunkZ), signed X and Z."""
    def signed26(v):
        return ((v+(1 << 25)) & ((1 << 26)-1))-(1 << 25)
    return [signed26(packed >> 38), signed26(packed >> 12), packed & 4095]


def add_details(report, a, b):
    for k in ('order', 'chunks'):
        d = report['first'].get(k)
        if not d or not all((p/(k+'.jsonl')).is_file() for p in (a, b)):
            continue
        x = detail_at(a, k, d['t'], d['reference'])
        y = detail_at(b, k, d['t'], d['observed'])
        if k == 'order':
            d['detail'] = sample_difference(d['t'], x, y)
        else:
            d['detail'] = {}
            for dim in sorted(x.keys() | y.keys()):
                rx, ry = set(x.get(dim, [])), set(y.get(dim, []))
                if rx != ry:
                    d['detail'][dim] = dict(counts=[len(rx), len(ry)],
                                            referenceOnly=[chunk(i) for i in sorted(rx-ry)],
                                            observedOnly=[chunk(i) for i in sorted(ry-rx)])


def callbacks(folder, n):
    """Sparse callback stream, distinct from the entity update sequence."""
    result = {}
    with (folder/'lifecycle.jsonl').open('rb') as f:
        for line in f:
            row = json.loads(line)
            t = row['t']
            if t > n:
                break
            verify_detail(line, row['sha256'], f.name)
            if t in result:
                raise ValueError(f'{folder} duplicate lifecycle t={t}')
            result[t] = [event[:5] for event in row['data']]
    return result


def diff_callbacks(left, right, start, samples):
    changes = [t for t in range(start, start+samples) if left.get(t) != right.get(t)]
    first, last = {}, {}
    if changes:
        t = changes[0]
        first['callbackOrder'] = sample_difference(t, left.get(t, []), right.get(t, []))
        last['callbackOrder'] = changes[-1]
    return dict(start=start, samples=samples, first=first, last=last,
                prefix=dict(callbackOrder=changes[0]-start if changes else samples),
                different=dict(callbackOrder=len(changes)),
                orderOnly=sum(sorted(left.get(t, [])) == sorted(right.get(t, [])) for t in changes))


def diff_inputs(left, right, n):
    """Compare the actual rows byte for byte, including whitespace and newlines."""
    first = None
    ha, hb = sha256(), sha256()
    with left.open('rb') as a, right.open('rb') as b:
        for t in range(n):
            x, y = a.readline(), b.readline()
            checked(json.loads(x), t, left)
            checked(json.loads(y), t, right)
            ha.update(x)
            hb.update(y)
            if first is None and x != y:
                first = t
    return dict(commonTicks=n, firstDifference=first, equalPrefix=n if first is None else first,
                referenceSHA256=ha.hexdigest(), observedSHA256=hb.hexdigest())


def compare(reference, observed):
    a, b = Path(reference), Path(observed)
    na, nb = [read(p/'result.json')['ticks'] for p in (a, b)]
    n = min(na, nb)
    server = warmup = arrival = None
    if all((p/'warmup.jsonl').is_file() and (p/'warmup.jsonl').stat().st_size for p in (a, b)):
        warmup = diff_states(a/'warmup.jsonl', b/'warmup.jsonl', 34, server_fields, start=-34)
        add_details(warmup, a, b)
    if all((p/'server.jsonl').is_file() for p in (a, b)):
        server = diff_states(a/'server.jsonl', b/'server.jsonl', n+1, server_fields)
        add_details(server, a, b)
    if all((p/'lifecycle.jsonl').is_file() for p in (a, b)):
        x, y = callbacks(a, n), callbacks(b, n)
        arrival = dict(server=diff_callbacks(x, y, 0, n+1),
                       warmup=diff_callbacks(x, y, -34, 34) if warmup else None)
    tape = read(b/'fixed.json') if (b/'fixed.json').is_file() else None
    return dict(reference=a.name, observed=b.name, referenceTicks=na, observedTicks=nb,
                inputs=diff_inputs(a/'inputs.jsonl', b/'inputs.jsonl', n),
                client=diff_states(a/'states.jsonl', b/'states.jsonl', n, fields, tape),
                server=server, warmup=warmup, arrival=arrival)


def section(tape, t):
    return next((s for s in tape.get('sections', []) if s['t'] <= t < s['t']+s['length']), None)


def update_digest(digest, values):
    for k, value in values.items():
        if k not in digest:
            digest[k] = sha256()
        digest[k].update((json.dumps(value, separators=(',', ':'), sort_keys=True)+'\n').encode())


def server_summary(path, n):
    """Count only consecutive, same-UUID observations as movement evidence."""
    species = {k: dict(entities=[], samples=0, moved=0, changedBehavior=0, contactTicks=[],
                       contacts=0, pushVelocityChanged=0, aiDisabled=0, withPath=0,
                       sensorEvents=0, withTarget=0) for k in SPECIES}
    digest, raw, previous = {}, sha256(), {}
    overview = dict(samples=n+1, species=species)
    with path.open('rb') as f:
        for t in range(n+1):
            line = f.readline()
            raw.update(line)
            r = checked(json.loads(line), t, path)
            if t == 0:
                overview['start'] = {k: r[k] for k in ('clock', 'dimension', 'motion', 'mobs', 'drops',
                                                       'order', 'chunks', 'rng', 'streams') if k in r}
            update_digest(digest, r['hashes'] if 'hashes' in r else server_fields(r))
            current = {}
            for m in r.get('mobs', []):
                kind, uid = m[0].split(':')[-1], m[1]
                if kind not in species:
                    continue
                s = species[kind]
                s['samples'] += 1
                s.setdefault('first', t)
                s['last'] = t
                if uid not in s['entities']:
                    s['entities'].append(uid)
                behavior = r['behavior'].get(uid)
                if behavior and len(behavior) >= 7:
                    s['withTarget'] += bool(behavior[0])
                    s['withPath'] += behavior[2] is not None
                    s['sensorEvents'] += len(behavior[5])
                    s['aiDisabled'] += bool(behavior[6])
                current[uid] = m, behavior
                if uid in previous:
                    prev, old_behavior = previous[uid]
                    if prev[2] != m[2]:
                        s['moved'] += 1
                        s.setdefault('firstMove', dict(t=t, before=prev, after=m))
                    if old_behavior != behavior:
                        s['changedBehavior'] += 1
                        s.setdefault('firstBehaviorChange', dict(t=t, uuid=uid, before=old_behavior,
                                                               after=behavior))
            previous = current
            for c in r.get('contacts', []):
                kind = c[0].split(':')[-1]
                if kind in species:
                    s = species[kind]
                    s['contacts'] += 1
                    s['pushVelocityChanged'] += c[2] != c[3]
                    if not s['contactTicks'] or s['contactTicks'][-1] != t:
                        s['contactTicks'].append(t)
                    s.setdefault('firstContact', dict(t=t, event=c))
            if r.get('projectiles'):
                overview.setdefault('firstProjectile', dict(t=t, projectiles=r['projectiles']))
            if isinstance(r.get('streams'), dict) and r['streams'].get('pearl'):
                overview.setdefault('pearl', dict(t=t, throw=r['streams']['pearl']))
        if f.readline():
            raise ValueError(f'{path} more than {n+1} boundaries')
    overview.update(sha256=raw.hexdigest(), fieldSHA256={k: h.hexdigest() for k, h in digest.items()})
    return overview


def summarize(folder):
    """Read immutable evidence, verify journal alignment and enrich verify_run milestones."""
    folder = Path(folder)
    result = read(folder/'result.json')
    n = result['ticks']
    tape = read(folder/'fixed.json')
    commands = {c['t']: c for c in tape['commands']}
    v = read(folder/'verification.json') if (folder/'verification.json').exists() else {}
    marks = v.get('milestones', {}).copy()
    stats = dict(run=folder.name, ticks=n, planned=tape['length'], reason=result['reason'],
                 passed=v.get('passed', False), verified=bool(v), singleSubmission=v.get('singleSubmission'),
                 tapeSHA256=sha256((folder/'fixed.json').read_bytes()).hexdigest(),
                 endDimension=result.get('state', {}).get('dimension'), milestones=marks,
                 rejectedPreStates=0, firstInputMismatch=None)
    digest, states_digest, input_digest = {}, sha256(), sha256()
    with (folder/'inputs.jsonl').open('rb') as inputs, (folder/'states.jsonl').open('rb') as states:
        for t in range(n):
            line = inputs.readline()
            input_digest.update(line)
            cmd = checked(json.loads(line), t, 'inputs')
            if cmd != commands.get(t, dict(t=t)) and stats['firstInputMismatch'] is None:
                stats['firstInputMismatch'] = t
            line = states.readline()
            states_digest.update(line)
            r = checked(json.loads(line), t, 'states')
            if t == 0:
                stats.update(serverStart=r['serverTime'], serverTick=r['serverTick'], clientStart=r['worldTime'])
            update_digest(digest, fields(r))
            if r['hand'] == 'ender_pearl' and ['tap', 'key.use'] in cmd.get('ops', []):
                marks.setdefault('throwInput', t)
            if 'landed' in marks and t == marks['landed']:
                stats['landing'] = r['feet']
            if 'landing' in stats and r['dimension'] == 'minecraft:the_nether' and r['feet'][1] < stats['landing'][1]:
                stats.setdefault('belowLanding', dict(t=t, feet=r['feet']))
        trailing = states.readline()
        if trailing:
            states_digest.update(trailing)
            rejected = checked(json.loads(trailing), n, 'rejected')
            stats.update(rejectedPreStates=1, rejected=dict(state=rejected, command=commands.get(n),
                                                           section=section(tape, n)))
        if inputs.readline() or states.readline():
            raise ValueError(f'{folder} excess journal rows')
    stats.update(clientSHA256={k: h.hexdigest() for k, h in digest.items()},
                 statesSHA256=states_digest.hexdigest(), inputsSHA256=input_digest.hexdigest())
    if v and any(stats[k] != v[k] for k in ('ticks', 'statesSHA256', 'inputsSHA256', 'firstInputMismatch',
                                           'rejectedPreStates')):
        raise ValueError(f'{folder} journals differ from verification')
    if (folder/'server.jsonl').exists():
        stats['server'] = server_summary(folder/'server.jsonl', n)
    return stats


def totals(rows):
    return dict(attempts=len(rows), passed=sum(bool(r.get('passed')) for r in rows),
                reached={k: sum(k in r.get('milestones', {}) for r in rows) for k in MARKS})


def history():
    paths = [RUNS/p for p in HISTORY]
    pair = compare(paths[2], paths[4])
    expected = dict(drops=131, inventory=209, hit=507, feet=672, velocity=672, motion=672, mobs=3223)
    if (pair['inputs']['equalPrefix'] != 5725 or pair['client']['samples'] != 5725 or
            any(pair['client']['first'][k]['t'] != t for k, t in expected.items())):
        raise ValueError('Historical 3 vs 5 regression failed')
    rows = [summarize(p) for p in paths]
    if any(r['tapeSHA256'] != MAIN_SHA for r in rows):
        raise ValueError('Historical tape changed')
    return dict(reference=HISTORY[0], regression=pair, trials=rows, totals=totals(rows))


def batch(path):
    path = Path(path)
    summary = read(path/'summary.json' if path.is_dir() else path)
    groups = {}
    for r in summary['trials']:
        groups.setdefault(r['group'], []).append(r)
    output = dict(tape=summary['tape'], batch=summary['batch'], formal=summary['formal'], groups={})
    for group, trials in groups.items():
        ref = next((r.get('run') for r in trials if r['index'] == 1), None)
        rows = []
        for trial in trials:
            row = dict(run=trial.get('run'), group=group, index=trial['index'], reason=trial.get('reason'))
            rows.append(row)
            try:
                if not row['run']:
                    raise ValueError('No run directory')
                p = RUNS/row['run']
                row.update(summarize(p))
                row['passed'] = bool(row['passed'] and trial['passed'] and summary['formal'])
                if 'server' not in row:
                    raise ValueError('Missing server.jsonl')
                if row['server']['sha256'] != trial['hashes']['server.jsonl']:
                    raise ValueError('Server journal differs from batch record')
                if summary['tape'] == 'main':
                    row['vsHistory'] = compare(RUNS/HISTORY[0], p)
                if trial['index'] != 1:
                    if not ref:
                        raise ValueError('No group leader')
                    row['vsFirst'] = compare(RUNS/ref, p)
            except (ValueError, OSError, KeyError) as e:
                row['analysisError'] = str(e)
        output['groups'][group] = dict(reference=ref, trials=rows, totals=totals(rows))
    return output


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folders', nargs='*', type=Path)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--history', action='store_true')
    mode.add_argument('--batch', type=Path)
    cli.add_argument('--out', type=Path)
    args = cli.parse_args()
    if args.history:
        report = history()
    elif args.batch:
        report = batch(args.batch)
    elif len(args.folders) == 2:
        report = compare(*args.folders)
    elif len(args.folders) == 1:
        report = summarize(args.folders[0])
    else:
        cli.error('Specify one or two run directories, --history or --batch')
    encoded = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(encoded+'\n', encoding='utf8')
        print(args.out)
    else:
        print(encoded)
