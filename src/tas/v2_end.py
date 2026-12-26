"""Observation-driven bed clips for the 1.16.1 fountain. No game I/O here.

Stage one bed on the column and put the reserve beds in the hotbar. Stand
still in the west basin (-1.08, 60, .44). On landing, if an apple is available:

    import v2_end as V
    step = lambda tape: action(tape, False, hp=6)  # line_fight.action
    s = step(V.apple(s))
    s = V.fight(s, step)
    # Inspect the stop reason and dragon health before moving.
    s = step(V.retreat(s))

Pass a paused snapshot and a callback that returns the next paused snapshot.
Running this file directly only compares clips against archived clear inputs.
"""
from math import dist, floor
import json
import line_end as E
from start import ROOT, Tape


def _basin(s):
    E._idle(s)
    x, y, z = s['feet']
    if (s.get('alarm') or abs(abs(x-.5)-1.58) > .23 or y != 60
            or abs(z-.5) > .18 or dist(s['feet'], s['serverFeet']) > .03):
        raise ValueError('Check alarm and position in the shielded basin')
    pillar = {(a+floor(x), b+60, c+floor(z)) for a,b,c,k in s['nearbyBlocks']
              if k == 'bedrock'}
    if not all((0, h, 0) in pillar for h in (60, 61, 62)):
        raise ValueError('Check the bedrock shielding the player')
    return x < .5


def _slot(s, suffix):
    return next((i for i in range(9) if E._stack(s, i)[0].endswith(suffix)), None)


def apple(s, north=True):
    """Old 36-tick apple and aim clip. Start as phase 3 begins, well above us."""
    west = _basin(s)
    slot = _slot(s, 'golden_apple')
    if (slot is None or s.get('dragonPhase') != 3 or s['dragon']['head'][1] < 79
            or s['hit'].get('pos') != [0, 64, 0]
            or not s['hit'].get('block', '').endswith('_bed')):
        raise ValueError('Need the staged bed under the crosshair and a high landing approach')
    tool = _slot(s, '_axe')
    t = Tape().key(slot).look(90 if west else -90, 55).wait(2)
    t.row()['expect'] = dict(hand=E._stack(s, slot)[0], target='bedrock')
    t.key('+use').wait(33).key('-use')
    if tool is not None:
        t.key(tool)
    return t.look(*E.bed_aim(s, north)).wait(1)


def next_clip(s, radius=3.45, hp=6, north=True):
    """Return (reason, tape). A missing tape means stop and inspect this state.

    Use this tick's server head base. The ceiling ignores cover. A crystal
    may heal one point in the damaging tick. Linear extrapolation misses the
    tight turns of a landing dragon, so sample every tick near a hit.
    """
    d = s.get('dragon')
    if s.get('dragonKilled') or d and (d['deathTicks'] or d['health'] <= 0):
        return 'dragon dead', None
    if not d or s.get('dragonPhase') != 3:
        return 'outside landing phase', None
    if s['serverHealth'] <= hp:
        return 'low player health', None
    try:
        _basin(s)
    except ValueError as e:
        return str(e), None
    hit = s['hit']
    block = hit.get('block', '')
    if hit.get('pos') == [0, 64, -1 if north else 1] and block in ('obsidian', 'crying_obsidian'):
        slot = _slot(s, '_bed')
        if slot is None:
            return 'no reserve bed in hotbar', None
        t = E.place(s, slot, north=north)
        t.rows[2]['expect']['target'] = block
        return 'place', t
    if hit.get('pos') != [0, 64, 0] or not block.endswith('_bed'):
        return 'lost bed or cap target', None
    _, distance, damage = E.window(s, 0)[0]
    lethal = damage >= d['health'] + int(d['healing'])
    if d['regen'] <= 10 and (distance <= radius or lethal):
        return 'burst', E.boom(s)
    # Longer batches only while high above the column or invulnerable.
    # During the final approach monitor each tick even if the head recedes.
    wait = max(1, d['regen']-10, int((d['head'][1]-74)*2))
    return 'watch', Tape().wait(min(wait, 8))


def fight(s, step, *, radius=3.45, hp=6, north=True, max_ticks=650, verbose=True):
    """Play guarded clips through step. Always return the latest observed state."""
    deadline = s['global'] + max_ticks
    while True:
        reason, tape = next_clip(s, radius, hp, north)
        if tape is None:
            break
        ticks = tape.data()['length']
        if s['global'] + ticks > deadline:
            reason = 'observation budget reached'
            break
        prev, s = s, step(tape)
        if s.get('alarm') or s['global'] != prev['global'] + ticks:
            reason = s.get('alarm') or 'interrupted clip'
            break
        if not s.get('dragon') or prev['dragon']['id'] != s['dragon']['id']:
            reason = 'dragon changed or unloaded'
            break
        if reason == 'burst':
            before, after = prev['dragon']['health'], s['dragon']['health']
            if verbose:
                print(prev['global'], 'head distance / ceiling', E.window(prev, 0)[0][1:],
                      'dragon', before, '->', after, 'player', s['serverHealth'], flush=True)
            if after >= before or s['hit'].get('pos') == [0, 64, 0]:
                reason = 'check failed blast'
                break
        if reason == 'place' and not s['hit'].get('block', '').endswith('_bed'):
            reason = 'check failed placement'
            break
        if prev['serverHealth'] - s['serverHealth'] > 1.5:
            reason = 'unexpected player damage'
            break
    if verbose:
        print(s['global'], reason, 'dragon', s.get('dragon', {}).get('health'),
              'player', s.get('serverHealth'), flush=True)
    return s


def retreat(s):
    """Move west after the kill, looking down to avoid staring at endermen."""
    if not _basin(s) or not s.get('dragon') or s['dragon']['health'] > 0:
        raise ValueError('Need a confirmed kill from the west basin')
    t = Tape().look(90, 55)
    axe = _slot(s, '_axe')
    if axe is not None:
        t.key(axe)
    return t.key('+forward', '+jump').wait(27).key('-forward', '-jump').wait(11)


def verify():
    """Replay decisions offline. Compare inputs with the original six hits."""
    base = ROOT / 'tas/line/R3-First-Clear'
    segments = json.loads(base.with_suffix('.index.json').read_bytes())['segments']
    run = next(seg['run'] for seg in segments if seg['node'] == 'clear')
    commands = json.loads(base.with_suffix('.inputs.json').read_bytes())['commands']
    states = {}
    with (ROOT/'runs/tas-step1'/run/'states.jsonl').open(encoding='utf8') as f:
        for line in f:
            r = json.loads(line)
            if 25873 <= r['global'] <= 26381:
                states[r['global']] = dict(r, playing=False)
    bursts = []
    now = 25873

    def replay(tape):
        nonlocal now
        for i in range(tape.data()['length']):
            row = tape.rows.get(i, {})
            old = commands[now]
            for key in ('ops', 'look'):
                assert row.get(key) == old.get(key), (now, key, row, old)
            r = states[now]
            for key, val in row.get('expect', {}).items():
                got = {'targetPos': r['hit'].get('pos'), 'target': r['hit'].get('block')}
                assert got.get(key, r.get(key)) == val, (now, key, val)
            if row.get('expect', {}).get('targetPos') == [0, 64, 0]:
                bursts.append(now)
            now += 1
        return states[now]

    s = replay(apple(states[now]))
    end = fight(s, replay)
    assert bursts == [26109, 26170, 26229, 26289, 26348, 26380]
    assert end['dragon']['health'] == 0 and now == 26381
    assert retreat(end).rows[0]['look'] == [90, 55]
    ready = states[bursts[0]]
    assert next_clip(dict(ready, serverHealth=6))[1] is None
    assert next_clip(dict(ready, hit={}))[1] is None
    assert next_clip(dict(ready, dragon=dict(ready['dragon'], regen=11)))[0] == 'watch'
    assert next_clip(dict(ready, dragonPhase=9))[1] is None
    assert next_clip(dict(ready, alarm='test'))[1] is None
    print('Matched all six recorded blasts and passed pause checks')


if __name__ == '__main__':
    verify()
