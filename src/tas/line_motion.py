"""Offline suggestions for line.run(...,patch=...) and line.play(...).

The patch keys are ticks on the original smooth tape. The flat-ground
calculator only proposes normal forward input and two yaw angles. It never
reads a game directory or changes the world. Check the resulting feet in play.
"""
from math import acos, atan2, cos, degrees, dist, hypot, pi, sin
from struct import pack, unpack


def _walk(yaw, sprint=False):
    ops = [['hold', 'key.forward', True]]
    if sprint:
        ops.append(['hold', 'key.sprint', True])
    return dict(look=[yaw, 12], ops=ops)


def _stop(*keys):
    return dict(ops=[['hold', 'key.' + k, False] for k in ('forward', *keys)])


# At the first spruce, avoid the low leaves until after the one-block drop.
# The final, short step toward the trunk is at walking speed.
TREE = {
    8: _walk(-118, True), 30: _stop('sprint'), 33: None,
    38: _walk(-171.85), 43: None, 44: _stop(), 49: None,
}

# Face away from the later sprint when discarding the leaf drops at t550.
DISCARD_WEST = {530: dict(look=[90, 0])}

# Stop on first contact at the ends of the mined passages. Keep the original
# time budget for drops to be collected and ore to finish smelting.
QUARRY = {t: _stop('sprint') for t in (1375, 1553, 1945, 2116, 2288, 2460,
                                       2640, 2816, 2992, 3168, 3344, 3425, 3479)}
QUARRY.update({t: None for t in (1382, 1556, 1951, 2123, 2295, 2467, 2643,
                                  2819, 2995, 3171, 3347, 3430, 3485)})

# First bed. Move right of the jamb (x >= 227.30) before jumping through.
# Third bed. Skip an axe strike against stone and two jumps into a closed wall.
BED1 = {
    4069: _walk(-159.7),
    4072: dict(look=[-177, 12], ops=[['hold', 'key.jump', True]]),
    4074: dict(look=[-172.84461677206318, 12]),
    4078: _stop('jump'), 4087: None,
}
BED3 = {t: None for t in (4549, 4551, 4561, 4565, 4570, 4576, 4595)}


def _float(v):
    return unpack('f', pack('f', v))[0]


def _forward(yaw):
    # Minecraft's 65536-element float sine table. Integer conversion truncates
    # toward zero *after* the cosine phase offset.
    angle = _float(_float(_float(yaw) * _float(pi / 180)) * _float(10430.378))
    return (-_float(sin(int(angle) * pi / 32768)),
            _float(sin(int(_float(angle + 16384)) * pi / 32768)))


def predict(a, b, n, sprint=False, rest=9):
    """Estimate (dx,dz) for n forward ticks followed by coasting on flat stone."""
    x = z = vx = vz = 0.
    accel = .127400009 if sprint else .0980000034
    first, second = _forward(a), _forward(b)
    for t in range(n + rest):
        u, w = first if t < n // 2 else second if t < n else (0., 0.)
        vx = (vx if abs(vx) >= .003 else 0.) + accel * u
        vz = (vz if abs(vz) >= .003 else 0.) + accel * w
        x += vx
        z += vz
        vx *= .546000063419342
        vz *= .546000063419342
    return x, z


def walk_to(state, x, z, sprint=False, side=1, tolerance=.008):
    """Return a relative clip from a standing start, moving on two headings.

    Assumes a clear level path on normal ground, ordinary movement speed,
    no active sprint or double-tap. Choose side=-1 for the opposite bend.
    """
    if (not state['ground'] or state['screen'] or state['held'] or state['water']
            or state['sprinting'] or state['sneaking']
            or max(map(abs, state['velocity'][::2])) >= .003
            or sprint and state['food'] <= 6):
        raise ValueError('Need idle standing start, enough food, keys up and screen closed')
    target = x - state['feet'][0], z - state['feet'][2]
    d = hypot(*target)
    if not .015 <= d <= 24 or side not in (-1, 1):
        raise ValueError('Use a local waypoint 0.015 to 24 blocks away and side ±1')
    # Start with two legs whose vector sum gives the requested endpoint.
    stride = (.1274 if sprint else .098) / (1 - .546)
    yaw = degrees(atan2(-target[0], target[1]))
    best = None
    for n in range(max(2, int(d / stride)), int(d / stride) + 5):
        l = (n // 2) * stride
        r = (n - n // 2) * stride
        if d >= l + r or d <= abs(l - r):
            continue
        a = yaw + side * degrees(acos((d*d + l*l - r*r) / (2*d*l)))
        b = yaw - side * degrees(acos((d*d + r*r - l*l) / (2*d*r)))
        # Fit the remaining component-wise .003 cutoff and quantization errors.
        for step in (1., .3, .1, .03, .01, .005):
            error, a, b = min(
                (dist(predict(h, k, n, sprint), target), h, k)
                for h in (a-step, a, a+step) for k in (b-step, b, b+step))
        if best is None or error < best[0]:
            best = error, n, a, b
        if error < tolerance:
            break
    error, n, a, b = best
    if error > tolerance:
        raise ValueError(f'Predicted error {error:.5f} exceeds tolerance')
    stop = _stop('sprint') if sprint else _stop()
    return dict(length=n + 9, commands=[dict(t=0, **_walk(a, sprint)),
                dict(t=n//2, look=[b, 12]), dict(t=n, **stop)])
