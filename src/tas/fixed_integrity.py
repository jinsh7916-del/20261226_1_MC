"""Read-only cross-check of a closed fixed-world batch. Never launches Minecraft or decodes video."""
import argparse
from base64 import b64encode
from collections import Counter
import csv
from hashlib import sha256
import inspect
from itertools import chain, repeat, zip_longest
import json
from pathlib import Path
import sys

from desk import ROOT, RUNS, ROUTE, TABLE, MOD, launch, read, require, sha
from fixed_batch import BATCHES, BIRTH, originals, trial_plan
from replay import stream
from verify_run import source, items

FILES = set(('run.json plan.json fixed.json client.log events.jsonl ready.json result.json '
             'inputs.jsonl states.jsonl server.jsonl frames.csv window.mp4 verification.json '
             'warmup.jsonl order.jsonl chunks.jsonl control.json lifecycle.jsonl').split())
RECEIPT = 'development-handoff.json'
WORLD = 'instance/saves/R3Lab'
SUPPLY = dict(ender_pearl=13,blaze_powder=12,obsidian=3)


def source_guards():
    """Static guard checks only. They are deliberately separate from measured group behavior."""
    entry = (ROOT/'tas.cmd').read_text('utf8')
    desk = ''.join(inspect.getsource(launch).split())
    java = ''.join((ROOT/'src/fabric-client/java/r3/FixedWorld.java').read_text('utf8').split())
    return dict(defaultReplay='main.py run' in entry and 'r3.fixed' not in entry,
                optIn=inspect.signature(launch).parameters['fixed'].default is None and
                      "iffixedisnotNone:args.insert(1,'-Dr3.fixed='+fixed)" in desk,
                defaultOff='System.getProperty("r3.fixed","")' in java and 'if(MODE.isEmpty())return;' in java,
                restoreOnly='"restore".equals(System.getProperty("tas.source"))' in java
                            and 'dir.resolve("fixed-run.json")' in java,
                takeover='returnactive&&!MODE.equals("A");' in java,
                random='returnactive&&MODE.equals("C");' in java)


def settings(group, control, ready):
    warm = 0 if group=='A' else 34
    return (control['group']==group and control['warmup']==warm
            and control['serverTick']==ready['serverTick'] and control['age']==ready['serverTime']
            and control['clientFeet']==ready['feet'] and control['clientTime']==ready['worldTime']
            and control['networkBarrier']==dict(A='none',B='warmup',C='every_tick')[group]
            and control['chunkWorker']==('serial' if group=='C' else 'vanilla')
            and (group=='A' or (control['client3x3'] and control['positionSynced']
                 and control['serverTick']==34 and control['age']==70 and control['serverFeet']==ready['feet'])))


def details(path, start, end, lifecycle=False):
    """Resolve change-only records and verify hashes on the original Gson payload bytes."""
    current = None
    tick = start
    with path.open('rb') as f:
        for line in f:
            record = json.loads(line)
            t = record['t']
            raw = line.rstrip().partition(b',"data":')[2][:-1]
            digest = b64encode(sha256(raw).digest()).decode().rstrip('=')
            require(tick<=t<=end and digest==record['sha256'],f'{path.name} invalid change at t={t}')
            yield from repeat([] if lifecycle else current,t-tick)
            current = sorted(record['data'],key=lambda e:e[3]) if lifecycle else digest
            yield current
            tick = t+1
    yield from repeat([] if lifecycle else current,end+1-tick)


def server(folder, group, ready, ticks, control):
    start = -control['warmup']
    rows = chain(stream(folder/'warmup.jsonl'),stream(folder/'server.jsonl'))
    changes = [details(folder/(k+'.jsonl'),start,ticks,k=='lifecycle') for k in ('order','chunks','lifecycle')]
    for t,r,order,chunks,life in zip_longest(range(start,ticks+1),rows,*changes):
        require(r is not None and t is not None and r['t']==t and
                r['clock']==[ready['serverTick']+t,ready['serverTime']+t],f'server clock t={t}')
        require(order and chunks and (r['order'],r['chunks'],r['lifecycle'])==(order,chunks,life),
                f'server sidecar t={t}')
        require(all(bool(r['rng'][key])==(group=='C') for key in ('player','overworld','the_nether','the_end'))
                and (group=='C' or not (set(r['streams'])-{'pearl'})),f'RNG mode t={t}')
        if t==0:
            require(r['motion'][0]==control['serverFeet'] and not r['inventory']
                    and r['dimension']=='minecraft:overworld','server t0')
    return True


def requests(events, data, result):
    n = result['ticks']
    requests = [e for e in events if e['event']=='request']
    sequence = [(0,'play')]+([(n,'save'),(n,'stop')] if result['reason']=='stop' else [])
    if [(e['t'],e['q']['op']) for e in requests]!=sequence:
        return False
    q = requests[0]['q']
    return (set(q)=={'id','op','length','commands'} and q['length']==data['length']
            and q['commands']==data['commands'] and events[0]['event']=='boot_restore'
            and events[-1]['event']=='finish' and events[-1]['result']==result
            and not any(e['event']=='fixture_only' or e.get('interrupted') for e in events))


def journal(folder, data, ready, result, v, h):
    n = result['ticks']
    expected = {r['t']:r for r in data['commands']}
    held, saved = {}, {}
    require(0<=n<=data['length'] and v['pendingInput']==expected.get(n),'bad input count or pending command')
    rejected = int(n<data['length'] and result['reason'].startswith('error_') and n in expected)
    require(rejected==v['rejectedPreStates'],'lost or extra rejection row')
    for t,s,q in zip_longest(range(n+rejected),stream(folder/'states.jsonl'),stream(folder/'inputs.jsonl')):
        require(t is not None and s and s['t']==t and s['held']==list(held),f'client t={t}')
        require(s['serverTick']==ready['serverTick']+t and s['serverTime']==ready['serverTime']+t
                and s['framesRecorded']==t+1 and s['mode']=='SURVIVAL' and s['difficulty']=='PEACEFUL',
                f'client clock or mode t={t}')
        if t in (h,h+5):
            saved[t] = s
        if t==n:
            require(q is None,'rejected input executed')
            continue
        require(q==expected.get(t,dict(t=t)),f'input mismatch t={t}')
        for op in q.get('ops',[]):
            if op[0]=='hold':
                if op[2]:
                    held[op[1]] = True
                else:
                    held.pop(op[1],None)
    end = result['state']
    require(end['t']==n and end['serverTick']==ready['serverTick']+n and end['serverTime']==ready['serverTime']+n
            and result['released'] and not end['held'] and end['framesRecorded']==n+1, 'final state')
    saved[n] = end
    return saved


def handoff(folder, events, saved, n, h, v):
    seen = [e for e in events if e['event'].startswith('development_handoff')]
    if n<=h:
        return (not seen and not (folder/RECEIPT).exists() and 'assisted' not in v['milestones']
                and not v['checks']['handoff'] and 'development' not in v)
    receipt = read(folder/RECEIPT)
    return ([(e['event'],e['t']) for e in seen]==[('development_handoff',h),('development_handoff_complete',h)]
            and seen[0]['details']==receipt and receipt['t']==h and receipt['before']==saved[h]
            and receipt['obsidianBefore']==2 and v['milestones']['assisted']==h
            and receipt['commands']==[f'give @s minecraft:{item} {count}' for item,count in SUPPLY.items()]
            and all(v['checks'][key] for key in ('handoff','supply','receipt')) and v['development']==SUPPLY
            and items(saved[min(h+5,n)])==items(saved[h])+Counter(SUPPLY))


def video(folder, n, info, digest):
    if not (info['sha256']==digest and info['bytes']==(folder/'window.mp4').stat().st_size
            and info['decoded']==info['frames']==info['expected']==n+1 and info['complete']):
        return False
    with (folder/'frames.csv').open(encoding='ascii') as f:
        return all(r and i is not None and i==int(r['tick'])==int(r['frame']) and int(r['ms'])==i*50
                   and (int(r['width']),int(r['height']))==(800,450)
                   for i,r in zip_longest(range(n+1),csv.DictReader(f)))


def saved_world(folder, v):
    world = folder/WORLD
    level = source.nbt(world/'level.dat')['Data']
    inv = Counter()
    for stack in level['Player'].get('Inventory',[]):
        inv[stack['id'].split(':')[-1]] += stack['Count']
    return ((world/'r3.marker').read_text('ascii')==folder.name and level['WorldGenSettings']['seed']==1764513580
            and inv==v['savedInventory']
            and (v['dimension']==level['Player']['Dimension'])==v['checks']['savedDim'])


def trial(batch, row, config, data, freeze):
    who = row.get('run','')
    checks = {}
    result = dict(run=who,group=row.get('group'),pid=row.get('pid'),ticks=row.get('ticks'),
                  routePassed=row.get('passed'),reason=row.get('reason'),checks=checks)
    try:
        f = (RUNS/who).resolve(strict=True)
        require(f.parent==RUNS and f.name==who and '-fixed-' in who,'invalid run directory')
        checks['row'] = (row==read(f/'fixed-run.json') and row['batch']==batch.name
                         and row['freeze']==(batch/'freeze.json').relative_to(ROOT).as_posix()
                         and row['freezeSHA256']==freeze and row['formal']==config['formal']
                         and row['tape']==config['tape'] and row['birthFiles']==config['inputs']['files'])
        files = FILES | ({RECEIPT} if (f/RECEIPT).exists() else set())
        checks['paths'] = row['paths']=={k:(f/k).relative_to(ROOT).as_posix() for k in files|{WORLD,'fixed-run.json'}}
        hashes = {k:sha(f/k) for k in files}
        checks['hashes'] = hashes==row['hashes']
        result['fileCount'] = len(hashes)
        run,plan,ctrl,ready,done,v = [read(f/(k+'.json')) for k in ('run','plan','control','ready','result','verification')]
        env = config['environment']
        checks['instance'] = (run['source']=='restore' and Path(run['checkpoint']).resolve()==BIRTH
            and run['seed']==1764513580 and run['game']=='Java 1.16.1' and run['pid']==row['pid']
            and not plan['prepare'] and plan['mode']==plan['task']=='restore'
            and run['mod']==v['mod']==sha(f/MOD.name)==env['mod'] and run['route']==env['route']
            and run['table']==env['table'] and sha(f/'instance/options.txt')==config['settings']['options']
            and hashes['fixed.json']==config['submitted'] and hashes['plan.json']==config['settings']['plan'])
        checks['mode'] = row['property']=='-Dr3.fixed='+row['group'] and settings(row['group'],ctrl,ready)
        result['t0'] = [ready['serverTick'],ready['serverTime']]
        checks['t0'] = (ready['t']==0 and ready['framesRecorded']==1 and not ready['held'] and not ready['inventory']
                        and ready['dimension']=='minecraft:overworld' and ready['feet']==[169.5,69,-138.5])
        n,h = done['ticks'],config['inputs']['handoff']
        checks['verification'] = (v['source']==who and row['ticks']==n==v['ticks']
            and row['reason']==done['reason']==v['stopReason'] and row['milestones']==v['milestones']
            and row['serverStart']==ready['serverTime']==v['serverStart'] and v['serverEnd']==v['serverStart']+n
            and v['statesSHA256']==hashes['states.jsonl'] and v['inputsSHA256']==hashes['inputs.jsonl']
            and row['rejectedPreStates']==v['rejectedPreStates'] and v['firstInputMismatch'] is None
            and row['failures']==[k for k,ok in v['checks'].items() if not ok]
            and v['passed']==all(v['checks'].values()) and row['passed']==(config['formal'] and v['passed']
                and v['singleSubmission'] and row['inputPrefix'] and 'end' in v['milestones']
                and row.get('exitCode')==0 and 'error' not in row))
        events = list(stream(f/'events.jsonl'))
        checks['onePlay'] = v['singleSubmission'] and row['singleSubmission'] and requests(events,data,done)
        saved = journal(f,data,ready,done,v,h)
        checks['journal'] = row['inputPrefix'] and v['checks']['clock'] and v['checks']['inputJournal']==(n==data['length'])
        result['rejectedPreStates'] = v['rejectedPreStates']
        checks['C37'] = handoff(f,events,saved,n,h,v)
        result['supplyAt'] = v['milestones'].get('assisted')
        checks['server'] = (row['serverAudit']['passed'] and row['serverAudit']['rows']==n+1
                            and server(f,row['group'],ready,n,ctrl))
        checks['savedWorld'] = saved_world(f,v)
        checks['video'] = row['videoComplete'] and video(f,n,v['video'],hashes['window.mp4'])
        result['verifiedFrames'] = v['video']['decoded']
    except Exception as exc:
        result['error'] = repr(exc)
    result['evidencePassed'] = 'error' not in result and all(checks.values())
    return result


def audit_batch(path):
    batch = (path.parent if path.name=='summary.json' else path).resolve(strict=True)
    require(batch.parent==BATCHES,'use an existing runs/fixed-world batch directory')
    summary = read(batch/'summary.json')
    require('originalsUnchanged' in summary and 'environmentUnchanged' in summary,
            'batch not closed, refusing to read trial files')
    config, data = read(batch/'freeze.json'),read(batch/'fixed.json')
    freeze = sha(batch/'freeze.json')
    tape, rows = config['tape'],summary['trials']
    guards = source_guards()
    checks = dict(sourceGuards=all(guards.values()),closed=summary['environmentUnchanged'] and summary['originalsUnchanged'],
                  freeze=freeze==summary['freezeSHA256'] and summary['batch']==batch.name
                         and config['formal']==summary['formal'] and tape==summary['tape'],
                  originals=config['inputs']==originals(tape),submitted=sha(batch/'fixed.json')==config['submitted'])
    expected = read(ROOT/'tas'/(tape+'.json'))
    if config['formal']:
        checks['tape'] = expected==data and config['submitted']==config['inputs']['sha256']
    else:
        checks['tape'] = (data.get('debugOnly') and 0<data['length']<expected['length']
                          and data['commands']==[r for r in expected['commands'] if r['t']<data['length']])
    env,argv = config['environment'],config['settings']['argv']
    checks['settings'] = (env['table']==sha(TABLE) and env['route']==sha(ROUTE) and
        [s for s in argv if s.startswith('-Dr3.fixed=')]==['-Dr3.fixed={group}']
        and {'-Dtas.enabled=true','-Dtas.source=restore','-Dr3.dir={run}'}.issubset(argv))
    checks['scripts'] = all(sha(ROOT/'src'/('tas' if k in {'fixed_batch.py','desk.py','verify_run.py','replay.py'}
                                   else 'runner')/k)==digest for k,digest in env['scripts'].items())
    checks['order'] = (trial_plan(summary['order'])==config['order']
                       ==[dict(group=r['group'],index=r['index']) for r in rows])
    checks['uniqueRuns'] = len(set(r.get('run') for r in rows))==len(rows)
    checks['uniqueJVMs'] = all(r.get('pid') for r in rows) and len(set(r.get('pid') for r in rows))==len(rows)
    trials = [trial(batch,r,config,data,freeze) for r in rows]
    return dict(batch=batch.name,tape=tape,formal=config['formal'],freezeSHA256=freeze,
                summarySHA256=sha(batch/'summary.json'),checks=checks,staticSourceChecks=guards,
                videoMethod='Original verify_run decode counts, MP4 SHA-256 and frames.csv checked offline',
                evidencePassed=all(checks.values()) and all(t['evidencePassed'] for t in trials),
                routeWins=sum(t['routePassed'] is True for t in trials),trials=trials)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--batch',type=Path,required=True)
    cli.add_argument('--out',type=Path,required=True,help='new file, existing files are never replaced')
    args = cli.parse_args()
    report = audit_batch(args.batch)
    with args.out.open('x',encoding='utf8') as out:
        json.dump(report,out,ensure_ascii=False,indent=2)
        out.write('\n')
    print(report['batch'],'evidencePassed',report['evidencePassed'],'routeWins',report['routeWins'])
    sys.exit(0 if report['evidencePassed'] else 1)
