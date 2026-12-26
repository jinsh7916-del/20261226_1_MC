"""Replay recorded pre-input states through the packaged Java monitor, offline."""
import json
import os
from collections import Counter
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src/runner'))
from build import MC, MOD, NAMED, tool

TRIAL = ROOT/'runs/tas-step1/20261224-103941-043275-fixed-smooth1-smooth-C-1'
ROUTE = ROOT/'runs/tas-step1/20261223-235335-630037-full-1'
CLEAR = ROOT/'tas/line/R3-First-Clear.index.json'
GSON = MC/'libraries/com/google/code/gson/gson/2.8.0/gson-2.8.0.jar'


class MonitorTest(unittest.TestCase):
    @unittest.skipUnless(CLEAR.is_file() and MOD.is_file(), 'requires original clear and client build')
    def test_motion_on_original_clear(self):
        with tempfile.TemporaryDirectory() as out:
            subprocess.run([tool('java'), '-Xmx384m', '-XX:ActiveProcessorCount=2', '-cp',
                            os.pathsep.join(map(str,(MOD,NAMED,GSON))),
                            Path(__file__).with_name('MonitorReplay.java'),TRIAL,out,CLEAR],
                           check=True,timeout=120)
            d=Path(out)/'clear'
            events=[json.loads(r) for r in (d/'monitor.jsonl').read_bytes().splitlines()]
            notes=[json.loads(r) for r in (d/'monitor-notes.jsonl').read_bytes().splitlines()]
            print('clear alarms',[(e['global'],e['reason']) for e in events])
            print('clear notes',dict(Counter(e['kind'] for e in notes)))
            # Continuing the known 20-tick obstruction after the first pause
            # necessarily reaches its eighth blocked frame a second time.
            self.assertEqual([e['global'] for e in events],[9634,13899,13938,13946,23749,24225])
            for e in events:
                incident=json.loads((d/e['file']).read_bytes())
                self.assertEqual(incident['mode'],'combat')
                self.assertTrue(e['reason'].startswith('stuck 8/10'))
                self.assertEqual(incident['local'],incident['frame'])
                self.assertEqual(incident['history'][-1]['global'],e['global'])
                self.assertTrue(incident['safeCheckpoint'])
                self.assertTrue(incident['held'])
                self.assertEqual(incident['feet'],incident['history'][-1]['state']['feet'])
                self.assertEqual(incident['velocity'],incident['history'][-1]['state']['velocity'])
                front=incident['clearance']['front']
                if e['global']==13938:
                    self.assertEqual(front['pos'],[37,50,71])
                    self.assertEqual(front['feet'],'nether_bricks')
                    self.assertEqual(front['head'],'air')
                    self.assertEqual(front['jump'],'nether_bricks')
                if e['global']==24225:
                    self.assertEqual(front['feet'],'cracked_stone_bricks')
            self.assertIn((21799,'short_alignment','align'),[(n['global'],n['kind'],n['mode']) for n in notes])
            for first in (5228,5502):
                self.assertTrue(any(n['kind']=='wall_contact' and first<=n['global']<first+14 for n in notes))

    @unittest.skipUnless((ROUTE/'states.jsonl').is_file(), 'requires local evidence')
    def test_smooth_guards_match_corresponding_pick_and_village_sections(self):
        guards=json.loads((ROOT/'tas/monitor/smooth-guards.json').read_bytes())
        smooth=json.loads((ROOT/'tas/smooth.json').read_bytes())['sections']
        main={s['name']:s for s in json.loads((ROOT/'tas/main.json').read_bytes())['sections']}
        expected={}
        for g in guards:
            section=next(s for s in smooth if s['t']<=g['t']<s['t']+s['length'])
            t=main[section['name']]['t'] + (g['t']-section['t'])
            self.assertLess(t, 7779)
            expected[t]=g['expect']
        self.assertEqual(len(guards),len(expected))
        with (ROUTE/'states.jsonl').open(encoding='utf8') as states:
            for t,line in enumerate(states):
                if not expected: break
                if t not in expected: continue
                state=json.loads(line)
                state['target']=state['hit'].get('block')
                state['targetPos']=state['hit'].get('pos')
                items=Counter()
                for _,name,n,_ in state['inventory']: items[name]+=n
                slots={i:name for i,name,n,d in state['slots']}
                for k,want in expected.pop(t).items():
                    if k=='items':
                        for name,n in want.items(): self.assertGreaterEqual(items[name],n,(t,name))
                    elif k=='slot':
                        self.assertEqual(slots.get(want[0]),want[1],t)
                    else:
                        self.assertEqual(state[k],want,t)
        self.assertEqual(expected,{})

    @unittest.skipUnless((TRIAL/'states.jsonl').is_file() and MOD.is_file(), 'requires local evidence and client build')
    def test_actual_monitor_on_smooth(self):
        with zipfile.ZipFile(MOD) as jar:
            self.assertIn('r3/TasMonitor.class', jar.namelist())
        with tempfile.TemporaryDirectory() as out:
            subprocess.run([tool('java'), '-cp', os.pathsep.join(map(str, (MOD, NAMED, GSON))),
                            Path(__file__).with_name('MonitorReplay.java'), TRIAL, out],
                           check=True, timeout=60)


if __name__ == '__main__':
    unittest.main()
