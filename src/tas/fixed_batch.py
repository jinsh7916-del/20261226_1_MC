"""Serial birth replays. Freeze before the first JVM. A failed run is never retried."""
import argparse
import datetime
import platform
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

from desk import ROOT, RUNS, ROUTE, TABLE, FF, ask, launch, read, require, sha, write
from build import LOCK, MOD, NAMED, NATIVES, tool, prepare
from replay import stream
from verify_run import audit
from video import ensure_ffmpeg


BIRTH = RUNS / '20261223-233055-996345-spawn/checkpoints/birth'
MANIFEST = '44c5b625c688e99b94fc0bbfcda2e4a94d47f8e66a9114aa4df6c7769efeff2f'
TAPES = {
    'main': ('ba4458eaa3654d10e7965983ce0e798d7468e6254d2957a5fbd146eb933818c3',10884,10149),
    'shore': ('fc66189f9f86341219a3d76343333269b4649b5809f36dd33ad41cb7a758cc25',10937,10202),
    'smooth': ('666694fb81a1b3369f693b34fa6421d16046b17045aea62fb771f7aa188621d9',10770,10035),
}
BATCHES = ROOT / 'runs/fixed-world'


def manifest(folder):
    return {p.relative_to(folder).as_posix():sha(p) for p in folder.rglob('*') if p.is_file()}


def originals(tape):
    """Pin the supplied manifest itself as well as all files named by it."""
    require(sha(BIRTH/'checkpoint.json') == MANIFEST, 'birth manifest changed')
    cp = read(BIRTH/'checkpoint.json')
    require(cp['state']['serverTime']==36 and manifest(BIRTH/'world')==cp['files'], 'birth changed')
    raw = ROOT / 'tas' / (tape+'.json')
    digest, length, handoff = TAPES[tape]
    require(sha(raw)==digest and sha(ROOT/'tas/main.json')==TAPES['main'][0], 'original input changed')
    data = read(raw)
    require(data['length']==length and data['seed']==1764513580 and data['game']=='1.16.1'
            and (ROOT/data['checkpoint']).resolve()==BIRTH
            and [r for r in data['commands'] if 'handoff' in r]==[dict(t=handoff,handoff='C37')],
            'unexpected tape metadata or C37 handoff')
    return dict(birth=MANIFEST, files=cp['files'], age=36, source=str(raw.relative_to(ROOT)),
                sha256=digest, main=TAPES['main'][0], length=length, handoff=handoff)


def trial_plan(order):
    require(re.fullmatch('[ABC]+', order), 'order must contain only A, B or C')
    count = Counter()
    trials = []
    for group in order:
        count[group] += 1
        trials.append(dict(group=group,index=count[group]))
    return trials


def freeze_tape(batch, tape, ticks):
    """Formal inputs remain byte identical. Debug clips only truncate the tail."""
    raw = ROOT / 'tas' / (tape+'.json')
    out = batch/'fixed.json'
    if ticks is None:
        shutil.copyfile(raw,out)
        require(sha(out)==TAPES[tape][0], 'input copy changed')
    else:
        data = read(raw)
        require(0<ticks<data['length'], 'debug prefix out of range')
        data.update(debugOnly=True,length=ticks,commands=[r for r in data['commands'] if r['t']<ticks],
                    sections=[dict(s,length=min(s['length'],ticks-s['t']))
                              for s in data['sections'] if s['t']<ticks])
        write(out,data)
    return out


def runtime():
    ensure_ffmpeg()
    libs = prepare()
    java = Path(tool('java')).resolve(strict=True)
    version = subprocess.check_output([java,'-version'],stderr=subprocess.STDOUT,timeout=12,
                                      encoding='utf8',errors='replace')
    require('version "11.' in version, 'fixed experiments use the project JDK 11')
    tools = [Path(__file__).with_name(p+'.py') for p in ('fixed_batch','desk','verify_run','replay')]
    tools += [ROOT/'src/runner'/p for p in ('build.py','run.py','video.py')]
    return dict(mod=sha(MOD), named=sha(NAMED), route=sha(ROUTE), table=sha(TABLE),
                lock=sha(LOCK), ffmpeg=sha(FF), java=str(java), version=version.strip(),
                javaSha256=sha(java), python=sys.version, os=platform.platform(),
                classpath=[dict(name=p.name,sha256=sha(p)) for p in libs],
                natives=manifest(NATIVES), scripts={p.name:sha(p) for p in tools})


def accepted_prefix(folder, data, ticks):
    rows = {r['t']:r for r in data['commands']}
    n = 0
    for i,r in enumerate(stream(folder/'inputs.jsonl')):
        if i>=data['length'] or r!=rows.get(i,dict(t=i)):
            return False
        n += 1
    return n==ticks


def server_check(folder, result):
    """Check the t0 boundary and every server end sample, including on early rejection."""
    expected = result['ticks']+1
    final = [result['state']['serverTick'],result['state']['serverTime']]
    base = [v-result['ticks'] for v in final]
    ready = read(folder/'ready.json')
    info = dict(expected=expected,rows=0,firstGap=None,firstClockMismatch=None,
                ready=[ready['serverTick'],ready['serverTime']],final=final)
    for i,r in enumerate(stream(folder/'server.jsonl')):
        info['rows'] += 1
        if i==0:
            info['start'] = r.get('clock')
        info['end'] = r.get('clock')
        if info['firstGap'] is None and r.get('t')!=i:
            info['firstGap'] = dict(expected=i,observed=r.get('t'))
        clock = [v+i for v in base]
        if info['firstClockMismatch'] is None and r.get('clock')!=clock:
            info['firstClockMismatch'] = dict(t=i,expected=clock,observed=r.get('clock'))
    info['passed'] = (info['rows']==expected and info['firstGap'] is None
                      and info['firstClockMismatch'] is None and info['ready']==base)
    return info


def wait_ready(folder, proc, seconds):
    until = time.monotonic()+seconds
    while not (folder/'ready.json').is_file():
        if proc.poll() is not None or (folder/'result.json').exists():
            raise RuntimeError('JVM stopped before t0, see client.log')
        if time.monotonic()>=until:
            raise TimeoutError('waiting for t0')
        time.sleep(.05)
    require(read(folder/'ready.json')['t']==0, 'late takeover')


def shutdown(folder, proc, row):
    """Wait through vanilla shutdown before auditing or launching another copy."""
    if proc.poll() is None and not (folder/'result.json').exists():
        (folder/'STOP').touch()
    try:
        row['exitCode'] = proc.wait(timeout=60)
    except subprocess.TimeoutExpired:
        row['forcedShutdown'] = True
        proc.terminate()  # Only the child whose handle this batch owns.
        row['exitCode'] = proc.wait(timeout=20)


def inspect(folder, row, formal):
    result = read(folder/'result.json') if (folder/'result.json').is_file() else {}
    row.update(reason=result.get('reason',row.get('error','no result.json')),ticks=result.get('ticks'),
               passed=False,singleSubmission=False,milestones={})
    try:
        row['serverAudit'] = server_check(folder,result)
    except Exception as exc:
        row['serverAudit'] = dict(passed=False,error=repr(exc))
    if 'state' in result:
        try:
            v = audit(folder,folder/'fixed.json',full=True)
            prefix = accepted_prefix(folder,read(folder/'fixed.json'),v['ticks'])
            row.update(serverStart=v['serverStart'], milestones=v['milestones'], inputPrefix=prefix,
                       singleSubmission=v['singleSubmission'], rejectedPreStates=v['rejectedPreStates'],
                       failures=[k for k,ok in v['checks'].items() if not ok],
                       videoComplete=v['checks']['video'], dimension=v['dimension'],
                       passed=formal and v['passed'] and v['singleSubmission'] and prefix
                              and 'end' in v['milestones'] and row.get('exitCode')==0 and 'error' not in row)
        except Exception as exc:
            row['auditError'] = repr(exc)
    else:
        row['auditError'] = 'no final state for verify_run.audit'
    row['paths'] = {name:(folder/name).relative_to(ROOT).as_posix() for name in (
        'run.json','plan.json','fixed.json','client.log','events.jsonl','ready.json','result.json',
        'inputs.jsonl','states.jsonl','server.jsonl','frames.csv','window.mp4','verification.json',
        'warmup.jsonl','order.jsonl','chunks.jsonl','control.json','lifecycle.jsonl',
        'development-handoff.json','instance/saves/R3Lab','fixed-run.json') if (folder/name).exists()}
    row['paths']['fixed-run.json'] = (folder/'fixed-run.json').relative_to(ROOT).as_posix()
    row['hashes'] = {name:sha(folder/name) for name in row['paths']
                     if name!='fixed-run.json' and (folder/name).is_file()}


def one(batch, config, trial, summary):
    group = trial['group']
    freeze = batch/'freeze.json'
    formal = config['formal']
    row = dict(**trial, batch=batch.name, formal=formal,tape=config['tape'],
               property='-Dr3.fixed='+group, passed=False)
    summary['trials'].append(row)
    label = f"fixed-{config['label']}-{config['tape']}-{group}-{trial['index']}"

    def enroll(folder,args):
        # desk.launch has already checked the complete copy, before adding r3.marker.
        row['run'] = folder.name
        copy = manifest(folder/'instance/saves/R3Lab')
        copy.pop('r3.marker')
        require(copy==config['inputs']['files'], 'trial world differs from birth')
        row['birthFiles'] = copy
        shutil.copyfile(batch/'fixed.json',folder/'fixed.json')
        require(sha(folder/'fixed.json')==config['submitted'] and
                sha(folder/MOD.name)==config['environment']['mod'], 'modified input or mod copy')
        require(row['property'] in args and not read(folder/'plan.json')['prepare'], 'wrong run mode')
        settings = dict(argv=[str(a).replace(str(folder),'{run}').replace(row['property'],'-Dr3.fixed={group}')
                              for a in args],
                        options=sha(folder/'instance/options.txt'),plan=sha(folder/'plan.json'))
        if 'settings' not in config:
            config['settings'] = settings
            write(freeze,config)
            summary['freezeSHA256'] = sha(freeze)
        require(settings==config['settings'] and sha(freeze)==summary['freezeSHA256'], 'settings changed')
        row['freeze'] = freeze.relative_to(ROOT).as_posix()
        row['freezeSHA256'] = summary['freezeSHA256']
        write(folder/'fixed-run.json',row)
        write(batch/'summary.json',summary)

    folder,proc = launch(label=label,checkpoint=BIRTH,wait=False,fixed=group,
                         before_start=enroll,return_process=True)
    row['pid'] = proc.pid
    try:
        wait_ready(folder,proc,config['readyTimeout'])
        data = read(folder/'fixed.json')
        require(sha(folder/'fixed.json')==config['submitted'], 'input changed after launch')
        r = ask(folder,'play',length=data['length'],commands=data['commands'],
                process=proc,timeout=config['playTimeout'])
        require(r['t']==data['length'], 'play interrupted')
        ask(folder,'save',process=proc)
        ask(folder,'stop',process=proc)
    except (Exception, KeyboardInterrupt) as exc:
        row['error'] = repr(exc)
        row['interrupted'] = isinstance(exc,KeyboardInterrupt)
        row['timedOut'] = isinstance(exc,TimeoutError)
    finally:
        shutdown(folder,proc,row)
        inspect(folder,row,formal)
        write(folder/'fixed-run.json',row)
        write(batch/'summary.json',summary)
    print(folder.name,row['ticks'],row['reason'],'passed',row['passed'],row.get('auditError',''),flush=True)
    return row


def run(args):
    require(re.fullmatch('[A-Za-z0-9_-]+',args.label), 'invalid label')
    require(args.ready_timeout>0 and args.play_timeout>0, 'timeouts must be positive')
    config = dict(tape=args.tape,label=args.label,formal=args.debug_ticks is None,order=trial_plan(args.order),
                  readyTimeout=args.ready_timeout,playTimeout=args.play_timeout,
                  inputs=originals(args.tape),environment=runtime())
    batch = BATCHES/(datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f-')+args.label)
    batch.mkdir(parents=True)
    print('Batch',batch,flush=True)
    config['submitted'] = sha(freeze_tape(batch,args.tape,args.debug_ticks))
    summary = dict(batch=batch.name,tape=args.tape,formal=config['formal'],order=args.order,trials=[])
    try:
        for trial in config['order']:
            require(originals(args.tape)==config['inputs'] and runtime()==config['environment'],
                    'environment or source changed after freeze')
            row = one(batch,config,trial,summary)
            if (row.get('interrupted') or row.get('forcedShutdown') or row.get('timedOut')
                    or row['reason']=='emergency' or row.get('ticks') is None):
                summary['halted'] = row['reason']
                break
    except BaseException as exc:
        summary['halted'] = repr(exc)
        raise
    finally:
        write(batch/'summary.json',summary)
        summary['originalsUnchanged'] = originals(args.tape)==config['inputs']
        summary['environmentUnchanged'] = runtime()==config['environment']
        write(batch/'summary.json',summary)
    # A faithfully documented route failure is a valid experimental outcome.
    return int('halted' in summary or not summary['environmentUnchanged'] or
               any('auditError' in r or not r['singleSubmission'] or not r['inputPrefix']
                   or not r['serverAudit']['passed']
                   for r in summary['trials']))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--tape',choices=TAPES,default='main')
    cli.add_argument('--order',default='AABBCCCCC',help='one launch per character, in order')
    cli.add_argument('--debug-ticks',type=int,help='prefix only, never counted as a formal trial')
    cli.add_argument('--label',default='fixed')
    cli.add_argument('--ready-timeout',type=int,default=150)
    cli.add_argument('--play-timeout',type=int,default=900)
    args = cli.parse_args()
    BATCHES.mkdir(exist_ok=True,parents=True)
    # Windows releases the file lock even after abnormal termination.
    import msvcrt
    with (BATCHES/'serial.lock').open('a+b') as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        sys.exit(run(args))
