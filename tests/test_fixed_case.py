"""Independent UUID/stream mapping and a frozen failure from the formal cohort."""
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src/tas'))
import fixed_case as case

FIRST=case.RUNS/'20261224-102556-770293-fixed-locked1-main-C-1'


class FixedCase(unittest.TestCase):
    def test_separated_streams(self):
        uid='1aa8e694-4888-4917-a9c8-64a4c666e6c7'
        base='minecraft:overworld/minecraft:villager/nbt/'+uid
        first=case.stream_id(base+'/1')
        self.assertEqual(first,'2f15cbfdcd2f91d4')
        self.assertNotEqual(first,case.stream_id(base+'/2'))
        self.assertEqual(case.stream_id(first+'/sensor'),'b40991d6976748eb')
        self.assertNotEqual(case.stream_id(first+'/sensor'),case.stream_id(first+'/brain'))

    @unittest.skipUnless((FIRST/'verification.json').exists(),'formal C1 evidence unavailable')
    def test_birth_and_village(self):
        opening=case.opening(FIRST)
        self.assertEqual(opening['birth']['counts'],{'villager':9,'cat':3,'sheep':28})
        self.assertEqual(opening['birth']['matched'],40)
        self.assertTrue(all(e['sensorBeforeTick'] for e in opening['birth']['records'] if e['type']=='villager'))
        self.assertEqual(opening['t0Chunks']['overworld']['total'],529)
        self.assertTrue(all(c[2]==3 for c in opening['t0Chunks']['overworld']['aroundPlayer']))
        self.assertEqual([e['item'] for e in opening['firstSpawns']],['spruce_log','stick','stick'])
        rows={r['t']:r for r in case.main_case(FIRST)['samples']}
        self.assertEqual(rows[596]['serverDrops'][0][4],opening['firstSpawns'][2]['uuid'])
        self.assertIn([6,'stick',8,0],rows[596]['client']['inventory'])
        self.assertIn([6,'stick',9,0],rows[597]['client']['inventory'])
        self.assertIn([35,'iron_pickaxe',1,0],rows[3545]['client']['inventory'])
        self.assertEqual(rows[4052]['client']['hand'],'stick')
        self.assertEqual(rows[4052]['historical']['hand'],'iron_pickaxe')
        self.assertEqual(rows[4065]['serverInteractions'][0][0],'ABORT_DESTROY_BLOCK')
        self.assertNotEqual(rows[4158]['historical']['feet'],rows[4158]['client']['feet'])
        self.assertEqual(rows[4450]['planned']['ops'][0][0],'click_slot')
        self.assertIsNone(rows[4450]['accepted'])
