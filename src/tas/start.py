"""Author fixed natural-spawn inputs while the TAS instance is paused.

This module compiles the whole requested segment before releasing the clock.
No reads, retries or corrections occur during playback. The resulting JSON
plays directly via desk without importing this module.
"""
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'tas/start'


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + '\n', encoding='utf8')


def aim(eye, target):
    x,y,z = [dst-src for src,dst in zip(eye, target)]
    return [math.degrees(math.atan2(-x,z)), -math.degrees(math.atan2(y,math.hypot(x,z)))]


def toward(feet, x, z):
    return math.degrees(math.atan2(feet[0]-x,z-feet[2]))


def show(s):
    print(s['t'], *[f'{v:.5f}' for v in s['feet']], 'velocity', *[f'{v:.4f}' for v in s['velocity']],
          'g',s['ground'], 'hand', s['selected'], s['hand'], 'held',s['held'])
    print('hit',s['hit'], 'screen',s['screen'], 'cursor',s['cursor'])
    print(s['slots'] if s['screen'] else s['inventory'])
    if 'furnace' in s:
        print(s['furnace'])
    items = [(e['item'], e['count'],[round(x,2) for x in e['feet']]) for e in s['entities'] if e['type']=='item']
    if items:
        print('drops',items)


class Tape:
    def __init__(self):
        self.t = 0
        self.rows = {}

    def row(self):
        return self.rows.setdefault(self.t, dict(t=self.t))

    def wait(self,n):
        assert isinstance(n,int) and n>=0
        self.t += n
        return self

    def look(self,yaw,pitch):
        assert 'look' not in self.row()
        self.row()['look']=[yaw,pitch]
        return self

    def op(self,*op):
        self.row().setdefault('ops',[]).append(list(op))
        return self

    def key(self,*keys):
        for k in keys:
            if isinstance(k,int):
                assert 0 <= k < 9
                k = 'hotbar.'+str(k+1)
            if k[:1] in ('+','-'):
                self.op('hold','key.'+k[1:],k[0]=='+')
            else:
                self.op('tap','key.'+k)
        return self

    def walk(self,yaw,n,run=False,jump=False,pitch=12,rest=8):
        self.look(yaw,pitch).key('+forward')
        if run:
            self.key('+sprint')
        if jump:
            self.key('+jump')
        self.wait(n).key('-forward')
        if run:
            self.key('-sprint')
        if jump:
            self.key('-jump')
        return self.wait(rest)

    def mine(self,yaw,pitch,n,rest=3):
        return self.look(yaw,pitch).wait(2).key('+attack').wait(n).key('-attack').wait(rest)

    def quarry(self,yaw,count=1,first_header=73):
        """Four-cell stone cuts from a wall. The two downward angles split the bottom row."""
        for i in range(count):
            self.look(yaw,0).wait(2).key('+attack').wait(first_header if i==0 else 73)
            # In the first north cut the fourth floor block survived through t=1930.
            # Allow the final hit to land after the raycast catches up.
            self.look(yaw,31).wait(36).look(yaw,16).wait(40)
            self.key('-attack').wait(2).walk(yaw,19,True,rest=4)
        return self

    def use(self,yaw,pitch,rest=6):
        return self.look(yaw,pitch).wait(2).key('use').wait(rest)

    def click(self,slot,button=0,action='PICKUP',delay=1):
        return self.op('click_slot',slot,button,action).wait(delay)

    def swap(self,slot,hotbar):
        return self.click(slot,hotbar,'SWAP',2)

    def shift(self,slot=0,delay=5):
        return self.click(slot,0,'QUICK_MOVE',delay)

    def put(self,source,*targets):
        """Distribute one unit to each target. Any surplus returns to the source."""
        self.click(source)
        for slot in targets:
            self.click(slot,1)
        return self.click(source)

    def craft(self,*ingredients):
        """Arguments are tuples of source followed by destination grid slot ids."""
        for ingredient in ingredients:
            self.put(*ingredient)
        return self.wait(3).shift()

    def close(self):
        return self.op('close_screen').wait(3)

    def data(self):
        end = max(self.t, max(self.rows,default=-1)+1)
        return dict(length=end, commands=list(self.rows.values()))


def play(folder, name, tape):
    from desk import ask
    data = tape.data()
    start = ask(folder)['t']
    draft=folder/f'start-drafts/{start:06d}-{name}.json'
    if draft.exists():
        raise FileExistsError(draft)
    save(draft, data)
    result = ask(folder, 'play', **data)
    show(result)
    if result['t'] != start+data['length']:
        raise RuntimeError(f'Interrupted at {result["t"]}, expected {start+data["length"]}')
    return result


def pack(folder, end=None):
    """Concatenate drafts in execution order and preserve the tick index at every join."""
    t, sections, rows = 0, [], []
    for path in sorted((folder/'start-drafts').glob('*.json')):
        tick, label = path.stem.split('-',1)
        if not sections and int(tick):
            # The natural-spawn session also contains the initial clock acceptance steps.
            t = int(tick)
            first = [json.loads(x) for x in (folder/'inputs.jsonl').read_bytes().splitlines()[:t]]
            assert first == [dict(t=i) for i in range(t)]
            sections.append(dict(t=0, name='clock-acceptance', length=t))
        assert int(tick)==t
        data = json.loads(path.read_bytes())
        sections.append(dict(t=t, name=label, length=data['length']))
        rows.extend(dict(row,t=t+row['t']) for row in data['commands'])
        t += data['length']
    if end is not None:
        assert t == end
    actual = [json.loads(x) for x in (folder/'inputs.jsonl').read_bytes().splitlines()[:t]]
    assert len(actual)==t and [x for x in actual if len(x)>1]==rows
    tape=dict(seed=1764513580, source=folder.name, sections=sections, length=t, commands=rows)
    save(OUT/'opening.json',tape)
    return tape
