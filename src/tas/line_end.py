"""End clips for the fixed 1.16.1 line. Pure input construction, no live I/O.

Use line.status() and line.play(clip, mode='combat') at the author's desk.
Direction north=True places the two aiming blocks on the north side. Wait to
the south. The pre-kill fountain in this world has a floor at block y59, a
rim at y60 and the top of its central bedrock column at y63.
"""
from math import dist
from start import Tape, aim


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _idle(s):
    _require(s['dimension'] == s['serverDimension'] == 'minecraft:the_end'
             and not s['playing'] and not s['screen'] and not s['held']
             and s['ground'] and not s.get('sneaking') and not s.get('sprinting')
             and max(map(abs, s['velocity'][::2])) < .003,
             'Need a stationary, standing player in the End')


def _stack(s, slot):
    _require(0 <= slot < 9, 'Use a zero-based hotbar slot')
    return next(((k, n) for i, k, n, _ in s['inventory'] if i == slot), ('air', 0))


def _use(t, pos, block=None, hand=None):
    expect = {'targetPos': list(pos)}
    if block:
        expect['target'] = block
    if hand:
        expect['hand'] = hand
    t.row()['expect'] = expect
    return t.key('use')


def arrival(s, slot):
    """Standing throw off the spawn platform, toward the flat north-west lip."""
    _idle(s)
    x, y, z = s['feet']
    _require(abs(x-100) <= 1 and abs(z) <= 1 and y == 49, 'Check the End platform')
    _require(_stack(s, slot)[0] == 'ender_pearl' and s['serverHealth'] > 5,
             'Need a spare pearl and more than five health')
    t = Tape().key(slot).look(105, -43).wait(2)
    t.row()['expect'] = dict(hand='ender_pearl')
    return t.key('use').wait(58)


def shield(s, slot, north=True, cap_only=False):
    """Stand at (.5,61,-2.5) or (.5,61,3.5) on the rim, facing the pillar.

    Place the lower block against the pillar, jump-stack once on the rim,
    then jump again to see and click the top face. Use cap_only=True from
    y62 if the monitor paused before the final click.
    """
    _idle(s)
    block, n = _stack(s, slot)
    _require(block in ('obsidian', 'crying_obsidian') and n >= (1 if cap_only else 3),
             'Need three blocks in the same obsidian stack, or one for the cap')
    sign = -1 if north else 1
    x, y, z = s['feet']
    _require(abs(x-.5) <= .35 and abs(z-(.5+3*sign)) <= .35 and y == 61+cap_only,
             'Center yourself on the rim block before building')
    t = Tape().key(slot)
    if not cap_only:
        t.look(*aim(s['eye'], (.5, 63.55, .5+.5*sign))).wait(2)
        _use(t, (0, 63, 0), 'bedrock', block).wait(2)
        t.look(0, 90).key('+jump').wait(5)
        _use(t, (0, 60, 3*sign), 'bedrock', block).wait(1).key('-jump').wait(7)
    # At jump tick 5 the eyes are 1.249 + 1.62 blocks above the support.
    t.look(*aim((x, 64.869, z), (.5, 64, .5+sign))).key('+jump').wait(5)
    return _use(t, (0, 63, sign), block, block).wait(1).key('-jump').wait(8)


def bed_aim(s, north=True):
    """One ray hits the cap's inward face, then the side of the new mattress.

    Stand to the west at (-1.15,60,.45) for an east explosion, or to the
    east at (2.15,60,.45) for a west explosion. The column shields the player.
    """
    _idle(s)
    x, y, z = s['eye']
    edge = 0 if x < .5 else 1
    face = 0 if north else 1
    _require(s['feet'][1] == 60 and .72 <= abs(x-edge) <= 1.65
             and .16 <= z <= .84, 'Stand inside the west/east basin, feet at y60')
    # Crossing x=edge at y=64.34 clears the bedrock and hits the mattress.
    hit_x = x + (edge-x)*(64.85-y)/(64.34-y)
    _require(abs(hit_x-x) > abs(z-face)+.02, 'Move closer to the cap side in z')
    return aim(s['eye'], (hit_x, 64.85, face))


def place(s, slot, north=True, rest=4):
    """Place only. Check the paused hit on (0,64,0) before detonating."""
    bed, _ = _stack(s, slot)
    _require(bed.endswith('_bed'), 'Select a bed')
    t = Tape().key(slot).look(*bed_aim(s, north)).wait(2)
    return _use(t, (0, 64, -1 if north else 1), hand=bed).wait(rest)


def boom(s, delay=0, rest=1):
    """Trigger a pre-aimed bed, preserving the current pitch and yaw."""
    _idle(s)
    hit = s['hit']
    _require(hit.get('pos') == [0, 64, 0] and hit['block'].endswith('_bed'),
             'Check crosshair on the bed foot before detonation')
    return _use(Tape().wait(delay), hit['pos'], hit['block']).wait(rest)


def cycle(s, slots, times, north=True):
    """Author a fixed sequence of bed explosions at relative ticks, e.g.
    cycle(s,[4,5,6,7],[7,18,29,40]). Replace the times after observing the head.
    Every click checks its target. The monitor can pause before a wrong use.
    """
    _require(len(slots) == len(times) > 0 and len(slots) == len(set(slots)),
             'One distinct hotbar slot per explosion')
    _require(times[0] >= 7 and all(b-a >= 10 for a, b in zip(times, times[1:])),
             'Allow seven ticks to start and at least ten ticks between explosions')
    t = Tape().look(*bed_aim(s, north))
    for slot, tick in zip(slots, times):
        bed, _ = _stack(s, slot)
        _require(bed.endswith('_bed'), 'Select a bed')
        t.wait(tick-7-t.t).key(slot).wait(2)
        _use(t, (0, 64, -1 if north else 1), hand=bed).wait(5)
        _use(t, (0, 64, 0), bed)
    return t.wait(2)


def window(s, ticks=4):
    """Local linear extrapolation. Return (tick, distance, damage ceiling).

    Explosions use the base of the head, not its hitbox center. Cover, healing,
    invulnerability and changes of direction can all reduce actual damage.
    """
    d = s['dragon']
    center = (1.5 if s['feet'][0] < .5 else -.5, 64.5, .5)
    out = []
    for i in range(ticks+1):
        p = [v+i*dv for v, dv in zip(d['head'], d['headDelta'])]
        distance = dist(p, center)
        impact = max(0., 1-distance/10)
        damage = int(35*impact*(1+impact)+1) if distance <= 10 else 0
        out.append((i, round(distance, 2), damage))
    return out


def report(s):
    """Print a compact snapshot, including the damage cooldown and incoming head."""
    d = s.get('dragon')
    if d is None:
        print(s['global'], 'no loaded dragon, killed', s.get('dragonKilled'))
        return s
    print(s['global'], s['dragonPhase'], d['phase'], 'hp', d['health'],
          'regen', d['regen'], 'healing', d['healing'], 'player', s['serverHealth'])
    for key in ('body', 'target', 'head', 'headDelta', 'clientHead'):
        if key in d:
            print(key, *(round(v, 2) for v in d[key]), end='  ')
    print('\nblast', window(s), 'hit', s['hit'])
    return s


def head_aim(s, lead=0):
    """Look at the visible head for a grounded axe follow-up. Verify hit first."""
    d = s['dragon']
    p = d.get('clientHead', d['headCenter'])
    return aim(s['eye'], [v+lead*dv for v, dv in zip(p, d['headDelta'])])
