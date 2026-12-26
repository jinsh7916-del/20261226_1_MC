"""Join only played prefixes of a chosen same-world checkpoint chain.

At boundary b the parent's frame b is retained. The restored JVM supplies input
b and frame b+1. Frame 0 from that JVM remains available in the original MP4.
"""
import csv
import json
import re
import subprocess
import tempfile
from pathlib import Path

import desk
from desk import FF, ensure_ffmpeg, read, require, sha, write


def _parts(segments, start, end):
    seen = set()
    cursor = 0
    for i, segment in enumerate(segments):
        run, a, b = segment['run'], segment['start'], segment['stop']
        require(type(a) is int and type(b) is int and a == cursor <= b,
                f'Gap or overlap at {run} (expected {cursor}, found {a}..{b})')
        require(run not in seen, 'Collapse checkpoints of the same JVM first')
        seen.add(run)
        cursor = b
        # Ranges below are half open, including the frame range.
        first, limit = max(start, a + int(i > 0)), min(end, b) + 1
        lo, hi = max(start, a), min(end, b)
        if first >= limit and lo >= hi:
            continue
        yield dict(node=segment['node'], run=run, start=a, stop=b,
                   frames=[first-a, limit-a], outputFrames=[first-start, limit-start],
                   inputs=[lo-a, hi-a], outputInputs=[lo-start, hi-start],
                   firstFrameMs=(first-start)*50)
    require(0 <= start <= end <= cursor, f'Clip outside chain 0..{cursor}')


def _check(part, commands):
    name = part['run']
    folder = (desk.RUNS/name).resolve()
    require(folder.parent == desk.RUNS.resolve() and folder.name == name, 'Invalid run path')
    require((folder/'result.json').exists(), f'Close {name} before export to flush its video')
    require(not read(folder/'plan.json')['prepare'] and not (folder/'handoff.json').exists()
            and not (folder/'development-handoff.json').exists(), 'Development run')
    stop = part['stop'] - part['start']
    require(read(folder/'result.json')['ticks'] >= stop, f'Short run {name}')
    with (folder/'frames.csv').open(encoding='ascii', newline='') as f:
        rows = csv.DictReader(f)
        for i in range(stop+1):
            row = next(rows, None)
            require(row and int(row['frame']) == int(row['tick']) == i and int(row['ms']) == i*50,
                    f'Invalid frame index {name} at {i}')
            wh = int(row['width']), int(row['height'])
            if not i:
                size = wh
            require(size == wh, f'Resized window {name}')
    with (folder/'inputs.jsonl').open('rb') as f:
        for i in range(stop):
            raw = next(f, None)
            require(raw, f'Missing input {name} at {i}')
            row = json.loads(raw)
            require(row['t'] == i and 'handoff' not in row, f'Invalid input {name} at {i}')
            if part['inputs'][0] <= i < part['inputs'][1]:
                commands.append(dict(row, t=len(commands)))
    video = folder/'window.mp4'
    part.update(raw=str(video), rawSHA256=sha(video), journal=str(folder/'inputs.jsonl'),
                journalSHA256=sha(folder/'inputs.jsonl'), frameIndex=str(folder/'frames.csv'))
    return size


def _count(args, expected, progress, **kw):
    result = subprocess.run([FF, '-nostdin', '-v', 'error', '-xerror', '-progress',
                             progress, *args], check=True, **kw)
    log = result.stderr if progress == 'pipe:2' else result.stdout
    counts = re.findall(rb'(?m)^frame=(\d+)', log)
    require(counts and int(counts[-1]) == expected, f'Expected {expected} frames, got {counts[-1:]}')


def _encode(parts, size, out, frames):
    # A single encoder with one decoder at a time keeps memory use independent
    # of the number of retries. The OS pipe carries decoded frames in order.
    w, h = (n + n % 2 for n in size)
    cmd = [FF, '-nostdin', '-v', 'error', '-xerror', '-n', '-f', 'rawvideo',
           '-pix_fmt', 'yuv420p', '-video_size', f'{w}x{h}', '-framerate', '20', '-i', 'pipe:0',
           '-an', '-c:v', 'libx264', '-threads', '4', '-preset', 'veryfast', '-crf', '15',
           '-fps_mode', 'passthrough', '-movflags', '+faststart',
           '-metadata', 'title=MC R3 | 同局回档 TAS',
           '-metadata', 'comment=Played checkpoint branches joined at saves. Silent, 20 fps.', out]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as enc:
        for p in parts:
            a, b = p['frames']
            if b > a:
                _count(['-threads', '2', '-i', p['raw'], '-map', '0:v:0',
                        '-vf', f'trim=start_frame={a}:end_frame={b}', '-frames:v', str(b-a),
                        '-fps_mode', 'passthrough', '-pix_fmt', 'yuv420p', '-f', 'rawvideo', 'pipe:1'],
                       b-a, 'pipe:2', stdout=enc.stdin, stderr=subprocess.PIPE)
        enc.stdin.close()
        require(enc.wait() == 0, 'Encoder failed')
    _count(['-threads', '3', '-i', out, '-map', '0:v:0', '-fps_mode', 'passthrough',
            '-f', 'null', '-'], frames, 'pipe:1', stdout=subprocess.PIPE)


def export(segments, dest: Path, start=0, end=None):
    """Export inputs [start, end) and actual frames [start, end], on a global clock."""
    dest = Path(dest)
    segments = list(segments)
    require(segments and dest.suffix.lower() == '.mp4', 'Supply a chain and a new .mp4 filename')
    if end is None:
        end = segments[-1]['stop']
    require(type(start) is int and type(end) is int, 'Integer ticks required')
    parts = list(_parts(segments, start, end))
    tape = dest.with_suffix('.inputs.json')
    index = dest.with_suffix('.index.json')
    for path in (dest, tape, index):
        require(not path.exists(), f'Choose a new output name, {path} exists')
    commands = []
    sizes = {_check(part, commands) for part in parts}
    require(len(sizes) == 1 and len(commands) == end-start, 'Inconsistent source dimensions or inputs')
    size = sizes.pop()
    frames = end-start+1
    require(sum(b-a for a,b in (p['frames'] for p in parts)) == frames, 'Frame gap')
    ensure_ffmpeg()
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        out = Path(tmp)/dest.name
        _encode(parts, size, out, frames)
        write(Path(tmp)/tape.name, dict(length=end-start, sourceStart=start, commands=commands))
        info = dict(title='同局回档 TAS', start=start, end=end, decoded=frames, fps=20,
                    durationMs=frames*50, width=size[0], height=size[1],
                    ranges='Each pair is [first, limit). Output frame i shows global tick start+i. '
                           'The parent contributes the shared frame at each save.',
                    segments=parts, video=dest.name, sha256=sha(out),
                    inputs=tape.name, inputsSHA256=sha(Path(tmp)/tape.name))
        write(Path(tmp)/index.name, info)
        for path in (tape, index, dest):
            (Path(tmp)/path.name).rename(path)
    return info
