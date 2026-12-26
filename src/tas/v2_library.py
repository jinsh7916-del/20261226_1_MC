"""Stronghold library clips in first-clear global tick coordinates.

At a paused GUI boundary, bind source slots from its actual state:
    clip(23400,23438,patch=sources(s,23400))   # sticks, place and open bench
    clip(23438,23480,patch=sources(s,23438))   # stone sword and golden apple
    clip(24074,24108,patch=sources(s,24074))   # 24 string -> 6 wool
    clip(24108,24135,patch=sources(s,24108))   # wool + planks -> 2 beds
Check the sword in hand before the webs and count the string before crafting.
This module only returns inputs. It does not play them or read a live status.
"""
from copy import deepcopy
from v2_opening import _original

PORTAL, LIBRARY, SIX = 22329, 23480, 24297

# New release times use the same keys as the original stops. Only the coast
# reaches the bookshelf and the end of the tunnel.
RELEASE = {23044:23051, 23715:23716, 23729:23730, 23743:23749, 24010:24005, 24216:24229}
YAW = {23709:-90, 23723:90, 23994:32.9537071, 23997:95.51233185}
OMIT = ((23051,23059), (23746,23759), (24020,24029), (24222,24238))

# These 11 webs had two separate 10-tick sword holds per target. Keep each
# actual target and eliminate the intervening cursor probes. The last two
# fields are the old end tick and the expected block.
WEBS = {
    23480:(23516,(-1309,38,731)),
    23541:(23573,(-1305,37,730)),
    23573:(23605,(-1306,38,729)),
    23605:(23637,(-1304,37,730)),
    23637:(23671,(-1306,40,728)),
    23671:(23709,(-1306,40,727)),
    23759:(23801,(-1306,38,726)),
    23830:(23868,(-1303,39,728)),
    23868:(23908,(-1309,38,728)),
    23908:(23948,(-1306,38,724)),
    23948:(23994,(-1305,39,726)),
}
_WEB_AT = {i:start for start,(end,_) in WEBS.items() for i in range(start,end)}
_SCRAP = ('mossy_stone_bricks','flint','magma_cream','quartz','basalt','stone_slab','torch')
_OLD_DROPS = ('mossy_stone_bricks','flint','magma_cream','quartz','nether_bricks',
              'basalt','stone_slab','torch','stone_pickaxe','cobblestone')


def _click(slot, button=0, mode='PICKUP', item=None):
    r = dict(ops=[['click_slot',slot,button,mode]])
    if item:
        r['expect'] = {'slot':[slot,item]}
    return r


def sources(s, start):
    """Return old-tick row overrides for the current open player or bench GUI.

    Only the initial pickup checks the item. A return click may have an empty
    cursor when exactly the required number of units was distributed.
    """
    if start not in (23400,23438,23453,24074,24108):
        raise ValueError('Unknown crafting boundary')
    screen = 'InventoryScreen' if start==23400 else 'CraftingScreen'
    if s['screen']!=screen or s['cursor'][1] or s['held']:
        raise ValueError('Need a paused '+screen+' with empty cursor and keys up')
    minimum = 9 if start==23400 else 10
    slots = [(i,k,n) for i,k,n,_ in s['slots'] if minimum<=i and n>0]
    patch = {}

    def bind(item, amount, a, b):
        candidates = [(n,i) for i,k,n in slots if k==item and n>=amount]
        if not candidates:
            raise ValueError(f'Need a single stack of {amount} {item}')
        _,i = max(candidates)
        patch[a] = _click(i,item=item)
        patch[b] = _click(i)

    if start==23400:
        # Retain tools and building blocks. Never replay historical THROW
        # operations against unrelated stacks in the new trading branch.
        discard = [(i,k) for i,k,_ in slots if i<36 and k in _SCRAP]
        for t in range(23400,23410):
            j = t-23400
            patch[t] = _click(discard[j][0],1,'THROW',discard[j][1]) if j<len(discard) else None
        bind('oak_planks',2,23410,23413)
    elif start in (23438,23453):
        if start==23438:
            bind('cobblestone',2,23438,23441)
            bind('stick',1,23442,23444)
        bind('gold_ingot',8,23453,23462)
        bind('apple',1,23463,23465)
    elif start==24074:
        bind('string',24,24074,24099)
    else:
        bind('white_wool',6,24108,24115)
        bind('oak_planks',6,24116,24123)
    return patch


def clip(a, b, patch=None, *, hotbar=None, quick=True):
    """Extract revised [a,b) using original global ticks.

    patch maps an old tick to a complete replacement row or None. hotbar maps
    old zero-based keys to new zero-based keys. GUI slot indices are separate.
    quick=False retains the original two sword holds and probe turns.
    """
    if not (PORTAL <= a < b <= 24759):
        raise ValueError('Use a portal through six-ready input interval')
    old = _original()
    commands = []
    t = 0
    for i in range(a,b):
        if any(lo<=i<hi for lo,hi in OMIT):
            continue
        r = old[RELEASE.get(i,i)] if i not in RELEASE.values() else {}
        if i in (24012,24022):
            r = {}
        if i in YAW:
            r = dict(r,look=[YAW[i],12])
        if 23400<=i<23410:
            r = dict(r,expect={'slot':[r['ops'][0][1],_OLD_DROPS[i-23400]]})
        if quick and i in _WEB_AT:
            start = _WEB_AT[i]
            d = i-start
            if d>=25:
                continue
            if d==2:
                r = dict(old[i],expect=dict(hand='stone_sword',target='cobweb',
                                             targetPos=list(WEBS[start][1])))
            elif d==21:
                r = old[start+12]
            elif d:
                r = {}
        if patch and i in patch:
            r = patch[i] or {}
        if r.keys()-{'t'}:
            row = deepcopy(dict(r,t=t))
            if hotbar:
                for op in row.get('ops',[]):
                    if op[0]=='tap' and op[1].startswith('key.hotbar.'):
                        k = int(op[1].rsplit('.',1)[1])-1
                        new = hotbar.get(k,k)
                        if not 0<=new<9:
                            raise ValueError('Hotbar key out of range')
                        op[1] = 'key.hotbar.'+str(new+1)
            commands.append(row)
        t += 1
    if not t:
        raise ValueError('This interval was omitted')
    return dict(length=t,commands=commands)
