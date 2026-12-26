"""Keep the vanilla poem on its own UI clock, outside the input timeline."""
import argparse
import csv
import json
from pathlib import Path
import subprocess
import tempfile
import time

import line
import line_audit
import line_video as video
from desk import FF, ask, ensure_ffmpeg, folder_path, read, require, sha, write

FRAMES = 600
END = 'minecraft:the_end'
OVERWORLD = 'minecraft:overworld'


def check_index(rows, local):
    """All 30 seconds must belong to the *same* paused world boundary."""
    size = None
    for i in range(FRAMES):
        r = next(rows, None)
        require(r and int(r['frame']) == i and int(r['tick']) == local
                and int(r['ms']) == (i+1)*50, 'Bad credits clock at frame '+str(i))
        wh = int(r['width']), int(r['height'])
        if i == 0:
            size = wh
        require(wh == size, 'Resized credits window')
    require(next(rows, None) is None, 'Extra credits frames')
    return size


def check_motion(path):
    """Decode all frames and reject a frozen tail, including a repeated first screen."""
    ensure_ffmpeg()
    pixels = subprocess.run([FF, '-nostdin', '-v', 'error', '-xerror', '-threads', '2',
        '-i', path, '-map', '0:v:0', '-vf', 'scale=200:112,format=gray',
        '-fps_mode', 'passthrough', '-frames:v', str(FRAMES+1), '-f', 'rawvideo', 'pipe:1'],
        check=True, stdout=subprocess.PIPE).stdout
    stride = 200*112
    require(len(pixels) == FRAMES*stride, 'Wrong credits video length')
    samples = {pixels[i*stride:(i+1)*stride] for i in range(400,FRAMES,10)}
    require(len(samples) > 1, 'Frozen credits video')
    return len(samples)


def check_record(f, *, closed):
    record = read(f/'credits.json')
    cfg = read(f/'line-run.json')
    s = record['state']
    local, tick = record['local'], record['global']
    require(record['run'] == f.name and record['video'] == 'credits/window.mp4'
            and record['index'] == 'credits/frames.csv' and record['fps'] == 20
            and record['frames'] == FRAMES and s['creditsFrames'] == FRAMES
            and s['creditsReady'] and not s['creditsClosed'] and not s['playing']
            and s['screen'] == 'CreditsScreen' and not s['held'] and s['cursor'][1] == 0
            and s['serverDimension'] == s['dimension'] == END and s['serverHealth'] > 0
            and s['mode'] == 'SURVIVAL' and s['difficulty'] == 'NORMAL'
            and tick == cfg['base']+local == s['global'] and local > 0
            and s['t'] == s['creditsTick'] == local and s['framesRecorded'] == local+1
            and s['serverTime'] == tick+70 and s['serverTick'] == cfg['warmup']+local,
            'Invalid End poem boundary '+f.name)
    with (f/'events.jsonl').open('rb') as log:
        events = [e for e in map(json.loads, log) if e['event'].startswith('credits_')
                  or e['event'] == 'request' and e['q']['op'] == 'credits_close']
    expected = ['credits_begin', 'credits_complete']
    if closed:
        expected += ['request', 'credits_escape']
    require([e['event'] for e in events] == expected
            and all(e['t'] == local and e.get('global', tick) == tick for e in events)
            and events[1]['frames'] == FRAMES, 'Missing or out-of-order credits events')
    before = events[0]['state']
    require(all(before[k] == s[k] for k in ('screen','t','global','serverTime','serverTick',
            'serverDimension','serverFeet','serverInv','serverHealth','serverFood','framesRecorded'))
            and before['creditsFrames'] == 0, 'World changed during the poem')
    raw, index = f/record['video'], f/record['index']
    with index.open(encoding='ascii', newline='') as rows:
        size = check_index(csv.DictReader(rows), local)
    distinct = check_motion(raw)
    return dict(run=f.name, local=local, globalTick=tick, size=size, fps=20, frames=[0,FRAMES],
                outputFrames=[tick+1,tick+1+FRAMES], firstFrameMs=(tick+1)*50,
                distinctTailSamples=distinct, raw=str(raw), rawSHA256=sha(raw),
                frameIndex=str(index), frameIndexSHA256=sha(index),
                receipt=str(f/'credits.json'), receiptSHA256=sha(f/'credits.json'),
                events=str(f/'events.jsonl'), escapeAfterRecording=closed)


def close_screen():
    """Only the explicitly requested, completed vanilla CreditsScreen may receive Escape."""
    f = line.live()
    deadline = time.monotonic()+120
    while True:
        s = ask(f)
        require(s['screen'] == 'CreditsScreen' and not s['playing'], 'Not at the End poem')
        if s.get('creditsReady'):
            break
        require(time.monotonic() < deadline, 'Still recording, leave the client open')
        time.sleep(.25)
    tail = check_record(f, closed=False)
    require(tail['globalTick'] == s['global'] and line.live() == f, 'Active branch changed')
    require(ask(f,'credits_close')['accepted'], 'Escape was not accepted')
    returned = ask(f)
    require(returned['global'] == s['global'] and returned['creditsClosed']
            and returned['serverDimension'] == OVERWORLD, 'Check respawn with line.cmd status')
    print('Recorded', FRAMES, 'End poem frames at global', s['global'])
    print('Respawned. Run line.cmd step 20, check the landing, then save a new checkpoint.')


def verify(name):
    audit = line_audit.audit(name)
    require(audit['complete'], 'Selected chain has no verified dragon kill and return')
    candidates = []
    for part in audit['segments']:
        f = folder_path(part['run'])
        # A JVM can have unused work after an older selected checkpoint.
        if (f/'credits.json').exists():
            receipt = read(f/'credits.json')
            if part['start'] < receipt['global'] < part['stop']:
                candidates.append((part,f))
    require(len(candidates) == 1, 'Select a chain saved after the verified return from the poem')
    part, f = candidates[0]
    tail = check_record(f, closed=True)
    tick = tail['globalTick']
    require(part['start']+tail['local'] == tick and audit['milestones']['end']['t'] < tick,
            'Poem does not belong to this selected run')
    with (f/'states.jsonl').open('rb') as records:
        # UI frames have no world inputs. At the same t, after Escape, the next
        # submitted world input should observe the vanilla Overworld respawn.
        state = next((json.loads(raw) for i,raw in enumerate(records) if i == tail['local']),None)
    require(state and state['global'] == tick and state['creditsClosed'] and state['creditsReady']
            and state['serverDimension'] == OVERWORLD, 'Missing post-poem respawn')
    return audit,tail


def export(name, dest):
    """Reuse the regular chain join and decoder, then append only its own UI frames."""
    dest = Path(dest)
    require(dest.suffix.lower() == '.mp4', 'Supply a new .mp4 filename')
    tape, index = dest.with_suffix('.inputs.json'), dest.with_suffix('.index.json')
    outputs = (tape,index,dest)
    require(not any(p.exists() for p in outputs), 'Choose a fresh output name')
    audit,tail = verify(name)
    end = tail['globalTick']
    parts = list(video._parts(audit['segments'],0,end))
    commands = []
    sizes = {video._check(p,commands) for p in parts}
    require(sizes == {tail['size']} and len(commands) == end and parts[-1]['run'] == tail['run']
            and sum(b-a for a,b in (p['frames'] for p in parts)) == end+1, 'World and UI seam mismatch')
    count = end+1+FRAMES
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        out = Path(tmp)/dest.name
        video._encode(parts+[tail],tail['size'],out,count)
        write(Path(tmp)/tape.name,dict(length=end,sourceStart=0,commands=commands))
        info = dict(title='同局回档 TAS · 终末之诗',node=audit['name'],start=0,end=end,
                    savedThrough=audit['ticks'],decoded=count,fps=20,durationMs=count*50,
                    width=tail['size'][0],height=tail['size'][1],segments=parts,credits=tail,
                    ranges='Half-open frame ranges. World input [0,end), frames [0,end+1). '
                           'After that only the native End poem UI advances. No world inputs or respawn footage.',
                    milestones=audit['milestones'],video=dest.name,sha256=sha(out),
                    inputs=tape.name,inputsSHA256=sha(Path(tmp)/tape.name))
        write(Path(tmp)/index.name,info)
        for target in outputs:
            (Path(tmp)/target.name).rename(target)
    return info


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest='action',required=True)
    sub.add_parser('close',help='Wait for recording, verify the clip, then press Escape')
    sub.add_parser('verify').add_argument('--node',default='head')
    output = sub.add_parser('export')
    output.add_argument('dest',type=Path)
    output.add_argument('--node',default='head')
    args = cli.parse_args()
    if args.action == 'close':
        close_screen()
    elif args.action == 'verify':
        report,tail = verify(args.node)
        print(json.dumps(dict(node=report['name'],complete=report['complete'],credits=tail),indent=2))
    else:
        info = export(args.node,args.dest)
        print(info['node'],args.dest,info['decoded'],'frames',info['sha256'])
