"""Read-only regression of the client prefix and server boundary conventions."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src/tas'))
import fixed_compare as fc


def client(t):
    return dict(t=t, ms=100, focused=True, framesRecorded=t+1,
                serverTick=34+t, serverTime=70+t, worldTime=69+t, inventory=[],
                hit=dict(type='ENTITY', entity='cat', id=4, point=[4., 0., 0.]),
                feet=[0., 0., 0.], velocity=[0., 0., 0.], ground=True, collision=False,
                verticalCollision=True, screen='', handler='player', slots=[], cursor=[],
                dimension='minecraft:overworld', yaw=10., pitch=20., held=[], selected=0,
                hand='air', count=0,
                entities=[dict(type='item', id=7, item='spruce_log', count=1,
                               feet=[1., 5., 0.], velocity=[0., 0., 0.]),
                          dict(type='cat', id=4, health=10.,
                               feet=[4., 0., 0.], velocity=[0., 0., 0.]),
                          dict(type='sheep', id=6, health=8.,
                               feet=[1., 0., 0.], velocity=[0., 0., 0.])])


def journal(folder, name, rows):
    (folder/name).write_bytes(b''.join(json.dumps(r).encode()+b'\n' for r in rows))


def run(folder, n):
    folder.mkdir()
    journal(folder, 'result.json', [dict(ticks=n, reason='stop')])
    journal(folder, 'fixed.json', [dict(length=n, commands=[])])
    journal(folder, 'states.jsonl', [client(i) for i in range(n)])
    journal(folder, 'inputs.jsonl', [dict(t=i) for i in range(n)])
    journal(folder, 'server.jsonl',
            [dict(t=i, clock=[34+i, 70+i], order=['a', 'b'], drops=[]) for i in range(n+1)])
    return folder


class FixedCompare(unittest.TestCase):
    def test_ignore_wall_clock_runtime_ids_and_listing_order(self):
        a, b = client(0), client(0)
        b.update(ms=9000, focused=False, framesRecorded=900)
        b['entities'].reverse()
        b['hit']['id'] = 100
        for e in b['entities']:
            e['id'] += 96
        self.assertEqual(fc.fields(a), fc.fields(b))
        b['entities'].append(b['entities'][0])
        self.assertNotEqual(fc.fields(a)['mobs'], fc.fields(b)['mobs'])

    def test_gui_hit_point_kept_separate(self):
        a, b = client(0), client(0)
        a['screen'] = b['screen'] = 'InventoryScreen'
        b['hit']['point'][0] += .1
        self.assertNotEqual(fc.fields(a)['hit'], fc.fields(b)['hit'])
        self.assertEqual(fc.fields(a)['gameplayHit'], fc.fields(b)['gameplayHit'])
        self.assertEqual(fc.fields(a)['target'], fc.fields(b)['target'])

    def test_prefix_counts_and_endpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = run(Path(tmp)/'a', 4), run(Path(tmp)/'b', 3)
            states = [client(t) for t in range(4)]
            states[1]['velocity'][0] = 1e-17
            states[3]['inventory'] = [[0, 'spruce_log', 1, 0]]  # rejected
            journal(b, 'states.jsonl', states)
            journal(b, 'server.jsonl', [dict(t=i, clock=[34+i, 70+i], drops=[],
                                             order=['b', 'a'] if i == 3 else ['a', 'b'])
                                        for i in range(4)])
            report = fc.compare(a, b)
            self.assertEqual(report['inputs']['equalPrefix'], 3)
            self.assertEqual(report['client']['samples'], 3)
            self.assertEqual(report['client']['prefix']['motion'], 1)
            self.assertEqual(report['client']['different']['motion'], 1)
            self.assertEqual(report['client']['first']['velocity']['observed'][0], 1e-17)
            self.assertEqual(report['client']['motionEpisodes'][0]['rejoined'], 2)
            self.assertEqual(report['client']['prefix']['inventory'], 3)
            self.assertEqual(report['server']['samples'], 4)
            self.assertEqual(report['server']['first']['order']['t'], 3)
            self.assertEqual(report['server']['prefix']['clock'], 4)
            result = fc.summarize(b)
            self.assertEqual(result['rejectedPreStates'], 1)
            self.assertEqual(result['rejected']['state'], states[3])

    def test_gaps_and_raw_input_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = run(Path(tmp)/'a', 2), run(Path(tmp)/'b', 2)
            (b/'inputs.jsonl').write_bytes(b'{"t": 0}\n{"t":1}\n')
            result = fc.compare(a, b)
            self.assertEqual(result['inputs']['firstDifference'], 1)
            self.assertNotEqual(result['inputs']['referenceSHA256'], result['inputs']['observedSHA256'])
            journal(b, 'states.jsonl', [client(0), client(2)])
            with self.assertRaisesRegex(ValueError, 'expected t=1'):
                fc.compare(a, b)
            journal(b, 'states.jsonl', [client(0)])
            with self.assertRaises(ValueError):
                fc.compare(a, b)

    def test_server_identity_and_coverage(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = run(Path(tmp)/'a', 3), run(Path(tmp)/'b', 3)
            def server(t, uid):
                entity = ['villager', uid, [t, 64., 4.], [1., 0., 0.], 5+t, True, 20.]
                return dict(t=t, clock=[34+t, 70+t], mobs=[] if t == 2 else [entity], drops=[],
                            behavior={uid: [t]}, contacts=[['villager', uid, 0, 1]] if t == 1 else [],
                            order=list(range(40))+[uid])
            for folder, uid in ((a, 'u'), (b, 'v')):
                journal(folder, 'server.jsonl', [server(i, uid) for i in range(4)])
            report = fc.compare(a, b)['server']
            self.assertEqual(report['prefix']['mobs.villager'], 0)
            self.assertEqual(report['prefix']['path.villager'], 4)
            self.assertEqual(report['prefix']['contacts.villager'], 1)
            self.assertEqual(report['first']['order']['firstIndex'], 40)
            self.assertEqual(report['speciesTicks']['villager']['both'], 3)
            self.assertEqual(report['speciesTicks']['piglin']['both'], 0)
            species = fc.summarize(a)['server']['species']
            self.assertEqual(species['villager']['samples'], 3)
            self.assertEqual(species['villager']['moved'], 1)
            self.assertEqual(species['villager']['contactTicks'], [1])
            self.assertEqual(species['villager']['changedBehavior'], 1)
            self.assertEqual(species['piglin']['samples'], 0)

    def test_warmup_is_not_part_of_playback(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = run(Path(tmp)/'a', 2), run(Path(tmp)/'b', 2)
            for folder in (a, b):
                journal(folder, 'warmup.jsonl', [dict(t=i, order=['v'] if i == -31 and folder == b else [])
                                                 for i in range(-34, 0)])
            report = fc.compare(a, b)
            self.assertEqual(report['warmup']['prefix']['order'], 3)
            self.assertEqual(report['warmup']['first']['order']['t'], -31)
            self.assertEqual(report['server']['prefix']['order'], 3)
            self.assertEqual(report['server']['first'], {})

    def test_chunk_change_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = run(Path(tmp)/'a', 1), run(Path(tmp)/'b', 1)
            for folder, level in ((a, 2), (b, 3)):
                packed = (-11 << 38) | ((-7 & ((1 << 26)-1)) << 12) | level
                data = json.dumps({'the_nether': [packed]}, separators=(',', ':'))
                digest = fc.b64encode(fc.sha256(data.encode()).digest()).decode().rstrip('=')
                (folder/'chunks.jsonl').write_text(
                    '{"t":-1,"sha256":"'+digest+'","data":'+data+'}\n', encoding='utf8')
                journal(folder, 'server.jsonl', [dict(t=t, chunks=digest) for t in range(2)])
            report = fc.compare(a, b)['server']['first']['chunks']['detail']['the_nether']
            self.assertEqual(report['referenceOnly'], [[-11, -7, 2]])
            self.assertEqual(report['observedOnly'], [[-11, -7, 3]])

    def test_callback_order_vs_uuid_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = run(Path(tmp)/'a', 1), run(Path(tmp)/'b', 1)
            for folder, names in ((a, 'xy'), (b, 'yx')):
                rows = [['load', 'overworld', 'cat', uid, 1] for uid in names]
                data = json.dumps(rows, separators=(',', ':'))
                digest = fc.b64encode(fc.sha256(data.encode()).digest()).decode().rstrip('=')
                (folder/'lifecycle.jsonl').write_text(
                    '{"t":0,"sha256":"'+digest+'","data":'+data+'}\n', encoding='utf8')
                journal(folder, 'server.jsonl', [dict(t=0, lifecycle=rows), dict(t=1, lifecycle=[])])
            report = fc.compare(a, b)
            self.assertEqual(report['server']['first'], {})
            self.assertEqual(report['arrival']['server']['first']['callbackOrder']['t'], 0)
            self.assertEqual(report['arrival']['server']['orderOnly'], 1)

    @unittest.skipUnless(all((fc.RUNS/fc.HISTORY[i]/'states.jsonl').is_file() for i in (2, 4)),
                         'historical journals unavailable')
    def test_historical_regression_on_raw_journals(self):
        report = fc.compare(fc.RUNS/fc.HISTORY[2], fc.RUNS/fc.HISTORY[4])
        self.assertIsNone(report['server'])
        self.assertEqual(report['inputs']['equalPrefix'], 5725)
        self.assertEqual(report['inputs']['observedSHA256'],
                         'fd5994b4a1b3303fd4e3b710ca1c4f33de7a3076e2aa3c3d667eac1f67f37dbe')
        for k, t in dict(clock=5725, drops=131, inventory=209, hit=507, feet=672,
                         velocity=672, motion=672, mobs=3223).items():
            self.assertEqual(report['client']['prefix'][k], t)
        first = report['client']['first']
        self.assertEqual(first['mobs']['reference'][0][0], 'donkey')
        self.assertEqual(first['hit']['reference']['block'], 'spruce_leaves')
        self.assertEqual(first['drops']['observed'][0][0], 'spruce_log')
        self.assertEqual(first['inventory']['observed'][0][2], 2)


if __name__ == '__main__':
    unittest.main()
