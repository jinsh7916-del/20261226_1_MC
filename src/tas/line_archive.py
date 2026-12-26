"""Freeze a verified clear and all ancestors independently of the movable head."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import zipfile
import line
import line_credits
from desk import ROOT, RUNS, read, require, sha


def files(report, movie):
    yield from (p for p in line.BIRTH.rglob('*') if p.is_file())
    for node in report['nodes']:
        yield from (p for p in line.node(node['name']).rglob('*') if p.is_file())
    for seg in report['segments']:
        run=RUNS/seg['run']
        for name in ('window.mp4','frames.csv','inputs.jsonl','states.jsonl','events.jsonl',
                     'plan.json','control.json','restore-check.json','ready.json','line-run.json',
                     'run.json','result.json','r3-client-dev.jar','client.log'):
            yield run/name
        if report['name'].startswith('v2-'):
            yield from run.glob('monitor*.json*')
        if (run/'credits.json').exists():
            yield run/'credits.json'
            yield run/'credits/window.mp4'
            yield run/'credits/frames.csv'
    yield movie
    yield movie.with_suffix('.index.json')
    yield movie.with_suffix('.inputs.json')
    if report['name'].startswith('v2-'):
        # Diagnostic evidence lives outside the film's inheritance graph.
        # These raw experiments never contribute frames to the actual movie.
        from v2_camera_check import EXPERIMENTS
        for trial in (*EXPERIMENTS.values(),'20261226-164240-652482-line-rod6'):
            folder=RUNS/trial
            if any(trial==p['run'] for p in report['segments']):continue
            for f in folder.glob('*'):
                if f.is_file() and (f.name.startswith('monitor') or f.name in {
                        'window.mp4','frames.csv','inputs.jsonl','states.jsonl','events.jsonl',
                        'line-run.json','run.json','result.json','restore-check.json'}):
                    yield f
        yield ROOT/'tas/line/R3-First-Clear.inputs.json'
        for extra in dict.fromkeys(('README.md','REPORT.md','VERIFY.md','monitor-experiment.md','camera-experiments.json',
                      'inspection.jpg','timeline.jpg','comparison.jpg',
                      'original.json','clear.metrics.json',report['name']+'.metrics.json',
                      report['name']+'.camera.json','Camera-AB.mp4','Continuity-AB.mp4',
                      'Camera-AB.index.json','Continuity-AB.index.json','clear.camera.json',
                      'v2-open2.audit.json','v2-open2.camera.json','v2-open2.metrics.json')):
            p=movie.parent/extra
            if p.is_file():yield p
        # Preserve only the figures indexed in each completed review. An earlier
        # test export in the same directory must never stand in for this movie.
        for name in dict.fromkeys((report['name'],'clear','v2-open2','v2-roof')):
            review=movie.parent/(name+'.review')/'review.json'
            if review.is_file() and read(review)['sha256']==sha(line.node(name)/'checkpoint.json'):
                yield review
                pages=set(read(review)['files'])
                yield from (p for p in review.parent.glob('*.jpg') if p.name in pages)
        for label in ('video-review','R3-First-Clear.video-review'):
            review=movie.parent/(label+'.json')
            if review.is_file() and (label!='video-review' or read(review)['sha256']==sha(movie)):
                yield review
                wanted=set(read(review)['evidence'])
                yield from (p for p in (movie.parent/label).glob('*')
                            if p.is_file() and label+'/'+p.name in wanted)
        for extra in ('tools/survey/source.py','TABLE/MC-Survey-Report.py',
                      'runs/survey/20261223-164854-468453/survey.json','src/runner/deps.lock.json',
                      'tests/test_line_video.py','tests/test_monitor.py','tests/MonitorReplay.java'):
            p=ROOT/extra
            if p.is_file():yield p
        yield from (ROOT/'src/runner').glob('*.py')
    for p in ('line.cmd','tas.cmd','tas/line/REPORT.md','tas/line/README.md','tas/line/credits.md',
              'tas/monitor/README.md','tas/monitor/smooth-guards.json','tas/line/draft.json'):
        yield ROOT/p
    yield from (ROOT/'src/tas').glob('*.py')
    yield from (p for p in (ROOT/'src/fabric-client').rglob('*') if p.is_file() and p.suffix in ('.java','.json'))


def freeze(name, movie, dest):
    require(not dest.exists() and dest.suffix=='.zip','choose a new .zip output')
    name=line.resolve(name)
    proof,tail=line_credits.verify(name)
    idx=read(movie.with_suffix('.index.json'))
    require(idx['node']==name and idx['end']==tail['globalTick'] and idx['credits']==dict(tail,size=list(tail['size']))
            and idx['sha256']==sha(movie) and idx['inputsSHA256']==sha(movie.with_suffix('.inputs.json'))
            and idx['decoded']==idx['end']+1+line_credits.FRAMES,'wrong export')
    require(len(idx['segments'])==len(proof['segments']),'missing segment')
    for p,q in zip(idx['segments'],proof['segments']):
        require(all(p[k]==q[k] for k in q) and p['rawSHA256']==sha(RUNS/q['run']/'window.mp4')
                and p['journalSHA256']==sha(RUNS/q['run']/'inputs.jsonl'),'changed recording')
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        out=Path(tmp)/dest.name
        hashes={}
        with zipfile.ZipFile(out,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=2) as z:
            for path in files(proof,movie):
                key=path.relative_to(ROOT).as_posix()
                require(key not in hashes,'duplicate archive path')
                hashes[key]=sha(path)
                z.write(path,key,compress_type=zipfile.ZIP_STORED if path.suffix in ('.mp4','.jar','.mca') else None)
            ref=dict(name=name,stop=proof['ticks'],sha256=sha(line.node(name)/'checkpoint.json'))
            prefix='tas/continuity/' if name.startswith('v2-') else 'tas/line/'
            for key,data in [(prefix+'selected.json',ref),(prefix+'clear-audit.json',proof)]:
                content=(json.dumps(data,indent=2,ensure_ascii=False)+'\n').encode()
                hashes[key]=hashlib.sha256(content).hexdigest()
                z.writestr(key,content)
            z.writestr('SHA256SUMS',''.join(f'{h}  {k}\n' for k,h in hashes.items()))
        with zipfile.ZipFile(out) as z:
            for path,expected in hashes.items():
                with z.open(path) as f:
                    digest=hashlib.sha256()
                    for chunk in iter(lambda:f.read(1024*1024),b''):
                        digest.update(chunk)
                require(digest.hexdigest()==expected,'failed archive check '+path)
        out.rename(dest)
    print(name,len(proof['nodes']),'checkpoints',len(proof['segments']),'segments',len(hashes),'files',dest)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('node')
    cli.add_argument('movie',type=Path)
    cli.add_argument('output',type=Path)
    args=cli.parse_args()
    freeze(args.node,args.movie.resolve(),args.output.resolve())
