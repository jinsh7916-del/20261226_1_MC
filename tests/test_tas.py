"""Regression tests for relative edits, read-only comparison and the submitted route."""
import sys
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src/tas'))
import desk
from edit import edit
from replay import tape

class Timeline(unittest.TestCase):
    def test_splice(self):
        a=dict(length=8,commands=[dict(t=1),dict(t=3),dict(t=6)])
        b=dict(length=1,commands=[dict(t=0,look=[33,44])])
        repl=edit(a,2,5,b)
        self.assertEqual(repl['length'],6)
        self.assertEqual(repl['commands'],[dict(t=1),dict(t=2,look=[33,44]),dict(t=4)])
        self.assertEqual(edit(a,2,2,b)['commands'][-1]['t'],7)
        self.assertEqual(edit(a,2,5)['commands'][-1]['t'],3)
        self.assertEqual(edit(a,3,7,cut=True)['commands'],[dict(t=0),dict(t=3)])
        self.assertEqual(a['commands'][-1]['t'],6)
    def test_reject_duplicates(self):
        a=dict(length=2,commands=[dict(t=0),dict(t=0)])
        with self.assertRaises(RuntimeError): edit(a,1,1)
        with self.assertRaises(RuntimeError): edit(a,2,3)
    def test_path(self):
        with self.assertRaises(RuntimeError): desk.folder_path(ROOT)
    def test_master(self):
        a=desk.read(ROOT/'tas/main.json')
        self.assertEqual(a['seed'],1764513580)
        self.assertEqual(a['length'],10884)
        self.assertEqual([r for r in a['commands'] if 'handoff' in r],[{'t':10149,'handoff':'C37'}])
        t=0
        for section in a['sections']:
            self.assertEqual(t,section['t'])
            t+=section['length']
        self.assertEqual(t,a['length'])
        prior=-1
        for r in a['commands']:
            self.assertTrue(prior<r['t']<t)
            prior=r['t']
            self.assertLessEqual(set(r),{'t','look','ops','handoff'})
            for op in r.get('ops',[]):
                self.assertIn(op[0],['tap','hold','click_slot','close_screen'])
    @unittest.skipUnless(desk.TABLE.exists(),'TABLE not installed')
    def test_west(self):
        west=desk.read(desk.TABLE)['clips']['west']
        a=desk.read(ROOT/'tas/main.json')
        self.assertEqual(edit(a,10682,10852,cut=True)['commands'],west['commands'])
    @unittest.skipUnless((desk.RUNS/'20261223-235335-630037-full-1/verification.json').exists(),'local evidence')
    def test_record(self):
        p=desk.RUNS/'20261223-235335-630037-full-1'
        self.assertTrue(desk.read(p/'verification.json')['passed'])
        self.assertEqual(tape(p)['commands'],desk.read(ROOT/'tas/main.json')['commands'])
        self.assertEqual(desk.sha(p/'fixed.json'),desk.sha(ROOT/'tas/main.json'))
    @unittest.skipUnless((desk.RUNS/'20261223-233055-996345-spawn/pause-test.json').exists(),'local evidence')
    def test_paused(self):
        p=desk.RUNS/'20261223-233055-996345-spawn'
        d=desk.read(p/'pause-test.json')
        self.assertGreaterEqual(d['end']['ms']-d['start']['ms'],60000)
        for k in ('feet','velocity','serverTick','worldTime','serverTime','framesRecorded'):
            self.assertEqual(d['start'][k],d['end'][k])
        for k in ('serverTick','serverTime','t'):
            self.assertEqual([r[k]-d['end'][k] for r in d['samples']],[1,2,3,8])
        self.assertTrue(desk.read(p/'smelt-pause.json')['identical'])

    def test_shore_fixed(self):
        a=desk.read(ROOT/'tas/shore.json')
        self.assertEqual((a['length'],a['split']),(10937,10197))
        self.assertEqual([r for r in a['commands'] if 'handoff' in r],[dict(t=10202,handoff='C37')])
        self.assertEqual(edit(a,10735,10905,cut=True)['commands'],desk.read(desk.TABLE)['clips']['west']['commands'])
        self.assertEqual([r['t']+r['length'] for r in a['sections']],
                         [r['t'] for r in a['sections'][1:]]+[a['length']])

    @unittest.skipUnless((desk.RUNS/'20261224-000856-832700-shore-3').exists(),'local evidence')
    def test_success_and_failure_kept(self):
        cohorts=desk.read(ROOT/'tas/repeats.json')
        for key,wins,entry in [('main',[True,True,False,True,False],10862),('shore',[True,False,True],10915)]:
            d=cohorts[key]
            self.assertEqual([r['passed'] for r in d['trials']],wins)
            self.assertEqual(d['sha256'],desk.sha(ROOT/'tas'/d['file']))
            for r in d['trials']:
                p=desk.RUNS/r['run']
                v=desk.read(p/'verification.json')
                self.assertEqual(desk.sha(p/'fixed.json'),d['sha256'])
                self.assertTrue(v['singleSubmission'] and v['checks']['clock'])
                self.assertIsNone(v['firstInputMismatch'])
                self.assertEqual(v['video']['decoded'],r['ticks']+1)
                self.assertEqual(v['passed'],r['passed'])
                if r['passed']:
                    self.assertEqual(v['milestones']['end'],entry)
                    self.assertEqual(v['development'],dict(ender_pearl=13,blaze_powder=12,obsidian=3))
                    self.assertTrue(v['checks']['receipt'] and v['checks']['westReference'])
                else:
                    self.assertNotIn('end',v['milestones'])
        self.assertEqual(cohorts['main']['trials'][2]['firstDifference']['feet']['t'],3574)
        self.assertEqual(cohorts['shore']['trials'][1]['firstDifference']['feet']['t'],10123)

    @unittest.skipUnless((desk.RUNS/'20261223-233241-017777-cast-negative').exists(),'local evidence')
    def test_missing_jump_unmasked(self):
        pos=desk.read(desk.RUNS/'20261223-233105-511080-cast/cast-compare.json')
        neg=desk.read(desk.RUNS/'20261223-233241-017777-cast-negative/cast-compare.json')
        self.assertEqual((pos['expectedTicks'],pos['differingTicks']),(33,0))
        self.assertEqual((neg['firstDeviation']['t'],neg['differingTicks']),(1,32))

    @unittest.skipUnless((desk.RUNS/'20261224-000221-759094-hold-C37').exists(),'local evidence')
    def test_hold_motion_fluid_and_mobs(self):
        for label,key in [('20261224-000100-132102-hold-dam','flow'),('20261224-000221-759094-hold-C37','entities')]:
            data=desk.read(desk.RUNS/label/'hold.json')
            self.assertGreaterEqual(data['heldMs'],60000)
            self.assertEqual(data['during'],[])
            self.assertIn(key,data['after'])
            self.assertEqual(data['resumed']['serverTime']-data['before']['serverTime'],12)
