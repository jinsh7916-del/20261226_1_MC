"""Propose revised clips using the original clear's global [a,b) input ticks.

No game access. Feed the result of clip(a,b) to line.play or line_fight.action
in the new branch. Compare idle positions at old 5323 and 5524, then at 6364
before the first water check. All look changes use the original 12 degree pitch.
"""
import json
import math
import runpy
from copy import deepcopy
from functools import lru_cache
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[2]/'tas/line/R3-First-Clear.inputs.json'
APPROACH = 8521

# Skirt the west end of the hill via the flat strip between the oak and slope.
# The second corner curves away from the x169 wall until the approach stops.
YAW = {
    5183: 135.3881206559375,
    5209: 90.0054931640625,
    5237: 165.323168511875,
    5293: 165.44401812125,
    5479: 143.08108337,
    5494: 126.672742711875,
    5503: 126.738660680625,
}
RELEASE = {5299: 5314, 5505: 5514}
OMIT = ((5313, 5323), (5515, 5524))


@lru_cache(maxsize=1)
def _original():
    tape = json.loads(SOURCE.read_bytes())
    rows = tape['commands']
    if tape['sourceStart'] != 0 or len(rows) != tape['length'] or any(
            row['t'] != i or row.keys()-{'t', 'look', 'ops', 'expect'} for i,row in enumerate(rows)):
        raise ValueError('Expected the unmodified per-tick clear export')
    return rows


def clip(a, b, *, water_skip=0, patch=None):
    """Return a fresh relative input clip. Arguments and patch keys use old ticks.

    water_skip removes that many idle ticks just before old t6511. Use this
    only after checking the actual water in the new branch. To begin walking
    from a paused, dry landing, clip(6511,b) needs no additional adjustment.
    """
    if not (0 <= a < b <= APPROACH and 0 <= water_skip <= 147):
        raise ValueError('Expected an opening interval and water_skip in 0..147')
    rows = _original()
    commands = []
    t = 0
    for i in range(a,b):
        if any(lo <= i < hi for lo,hi in OMIT) or 6511-water_skip <= i < 6511:
            continue
        r = {} if i in RELEASE.values() else rows[RELEASE.get(i,i)]
        if i in YAW:
            r = dict(r, look=[YAW[i],12])
        if patch and i in patch:
            r = patch[i] or {}
        if r.keys()-{'t'}:
            commands.append(dict(r,t=t))
        t += 1
    if not t:
        raise ValueError('This entire interval was omitted')
    return dict(length=t,commands=deepcopy(commands))


def sweep():
    """Alternative to clip(5323,5524). Sprint-jump the whole lakeshore.

    From the stationary end of clip(5183,5323), pass x188.41 at z-291.68
    and x182.03 at z-306.39. The two one-block climbs each have one extra
    tick on the ground for vanilla jump cooldown. Keep the original stop
    at (170.3001, 63, -319.8501) for eating and the approach to the shaft.
    """
    old = _original()
    turns = {0: 156.5406491340625, 100: 156.51318331375,
             116: 130.86568206, 150: 130.8931478803125}
    rows = [dict(t=t, look=[yaw,12]) for t,yaw in turns.items()]
    rows[0]['ops'] = old[5323]['ops']
    rows.append(dict(t=156,ops=old[5468]['ops']))
    return dict(length=166,commands=deepcopy(rows))


def water_gate(scan):
    """Check the intended drop at old 6364 using a read-only scan.

    Pass ask(live(),'scan',x=167,y=50,z=-316,radius=3). A normal nearbyBlocks
    list omits the lower landing. The first pour drains to the north, so
    water in the old cast itself need not delay the southbound step.
    """
    blocks = {(x,y,z):k for x,y,z,k,_ in scan['blocks']}
    floor = [(167,48,-316),(166,48,-315),(167,48,-315)]
    if [blocks.get(p) for p in floor] != ['obsidian','gold_block','gold_block']:
        raise ValueError('Check the landing floor and two gold blocks')
    column = [blocks.get((167,y,-316),'air') for y in range(49,53)]
    if any(k not in ('water','air','cave_air') for k in column):
        raise ValueError('Unexpected obstruction in the south drop')
    return 'water' not in column


def predict(state, tape, floor):
    """Trace just the two detours, stopping on the first obstacle.

    Assumes normal-speed sprinting, full blocks, no liquids or moving entities.
    floor(x,z) returns the highest support under a 0.6-wide footprint.
    Only forward/sprint/jump holds and look changes are supported.
    """
    from line_motion import _forward
    rows = {row['t']:row for row in tape['commands']}
    x,y,z = state['feet']
    vx,vy,vz = state['velocity']
    ground, sprint = state['ground'], state['sprinting']
    keys = set(state['held'])
    yaw = state['yaw']
    next_jump = 0
    for i in range(tape['length']):
        row = rows.get(i,{})
        if 'look' in row:
            yaw = row['look'][0]
        for op,key,down in row.get('ops',[]):
            if op!='hold' or key not in ('key.forward','key.sprint','key.jump'):
                raise ValueError('Unsupported input')
            (keys.add if down else keys.discard)(key)
        vx,vy,vz = (v if abs(v)>=.003 else 0. for v in (vx,vy,vz))
        move = 'key.forward' in keys
        run = move and 'key.sprint' in keys
        ax,az = _forward(yaw)
        speed = 0.
        if move:
            if ground and 'key.jump' in keys and i>=next_jump:
                next_jump = i+10
                vy = .41999998688697815
                if run:
                    speed += .2
            speed += ((.127400009 if run else .0980000034) if ground
                      else (.02548 if sprint else .0196))
        sprint = run
        drag = .546000063419342 if ground else .9100000262260437
        vx += ax*speed
        vz += az*speed
        support = floor(x,z)
        ground = y+vy < support
        if ground:
            y,vy = support,0.
        else:
            y += vy
        x += vx
        z += vz
        if floor(x,z) > y:
            raise ValueError(f'Obstruction at relative state {i+1}, attempted {(x,y,z)}')
        vx *= drag
        vy = (vy-.08)*.9800000190734863
        vz *= drag
    return dict(feet=[x,y,z],velocity=[vx,vy,vz],ground=ground,sprinting=sprint,
                held=sorted(keys),yaw=yaw)


def check():
    """Reproduce the offline fit against the selected first-clear run."""
    root = SOURCE.parents[2]
    index = json.loads(SOURCE.with_name('R3-First-Clear.index.json').read_bytes())
    segment = next(q for q in index['segments'] if q['node']=='approach')
    run = root/'runs/tas-step1'/segment['run']
    world = run/'instance/saves/R3Lab'
    name = runpy.run_path(str(root/'tools/survey/source.py'))['name']
    with (run/'states.jsonl').open('rb') as src:
        states = {s['global']:s for s in map(json.loads,src)
                  if s['global'] in (5183,5323,5479,5524)}

    @lru_cache(maxsize=None)
    def column(x,z):
        for y in range(72,58,-1):
            k = name(0,x,y,z,world)
            if k in ('grass_block','dirt','oak_leaves','oak_log','stone','gravel','sand'):
                return y+1
            if k in ('water','lava'):
                raise ValueError(f'Fluid near ({x}, {y}, {z})')
        raise ValueError(f'Check support near ({x}, {z})')

    def floor(x,z):
        return max(column(math.floor(x+i),math.floor(z+j))
                   for i in (-.3,.3) for j in (-.3,.3))

    middle = predict(states[5183],clip(5183,5323),floor)
    for label,result,goal in (
            ('hill',middle,5323),
            ('corner',predict(states[5479],clip(5479,5524),floor),5524),
            ('lakeshore',predict(middle,sweep(),floor),5524)):
        delta = math.dist(result['feet'],states[goal]['feet'])
        print(label, result['feet'], 'distance to old stop', round(delta,7))
        if delta>.001 or not result['ground'] or result['held']:
            raise ValueError('Check route against the baseline')


if __name__ == '__main__':
    check()
