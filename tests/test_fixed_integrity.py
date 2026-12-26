"""Offline evidence checks and negative controls. No replays, rebuilds or video decodes."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src/tas'))
import fixed_integrity as integrity
from desk import RUNS, read
from replay import stream

PHASE = integrity.BATCHES/'20261224-102347-993567-phase'
SUCCESS = RUNS/'20261223-235335-630037-full-1'
REJECT = RUNS/'20261223-235841-020039-full-3'


class Integrity(unittest.TestCase):
    def test_switches(self):
        self.assertTrue(all(integrity.source_guards().values()))
        for mode,worker,barrier in [('A','vanilla','none'),('B','vanilla','warmup'),('C','serial','every_tick')]:
            ready = dict(serverTick=34,serverTime=70,worldTime=69,feet=[169.5,69,-138.5])
            control = dict(group=mode,serverTick=34,age=70,clientTime=69,serverFeet=ready['feet'],
                           clientFeet=ready['feet'],client3x3=True,positionSynced=True,warmup=0 if mode=='A' else 34,
                           chunkWorker=worker,networkBarrier=barrier)
            self.assertTrue(integrity.settings(mode,control,ready))
            control['chunkWorker'] = 'serial' if worker=='vanilla' else 'vanilla'
            self.assertFalse(integrity.settings(mode,control,ready))

    @unittest.skipUnless((PHASE/'summary.json').is_file(),'closed local probe')
    def test_closed_probe_not_a_route_win(self):
        with patch('subprocess.Popen',side_effect=AssertionError('audit must stay offline')):
            report = integrity.audit_batch(PHASE)
        # The archived probe stays usable after later launcher revisions.
        self.assertTrue(all(ok for k,ok in report['checks'].items() if k!='scripts'),report)
        self.assertTrue(all(r['evidencePassed'] for r in report['trials']),report)
        self.assertEqual(report['evidencePassed'],report['checks']['scripts'])
        self.assertFalse(report['formal'])
        self.assertEqual(report['routeWins'],0)
        self.assertEqual([r['verifiedFrames'] for r in report['trials']],[681,681])

    @unittest.skipUnless((PHASE/'summary.json').is_file(),'closed local probe')
    def test_incomplete_summary_stops_before_trial_reads(self):
        with patch.object(integrity,'read',return_value={}) as mock:
            with self.assertRaisesRegex(RuntimeError,'not closed'):
                integrity.audit_batch(PHASE)
            mock.assert_called_once_with(PHASE/'summary.json')

    @unittest.skipUnless((REJECT/'result.json').is_file(),'historical rejected run')
    def test_rejected_tail_and_missing_supply(self):
        data,ready,done,v = [read(REJECT/(s+'.json')) for s in ('fixed','ready','result','verification')]
        saved = integrity.journal(REJECT,data,ready,done,v,10149)
        self.assertTrue(integrity.handoff(REJECT,[],saved,5725,10149,v))
        self.assertFalse(integrity.handoff(REJECT,[dict(event='development_handoff')],saved,5725,10149,v))
        with self.assertRaisesRegex(RuntimeError,'rejection row'):
            integrity.journal(REJECT,data,ready,done,dict(v,rejectedPreStates=0),10149)
        data['commands'][0]['look'][0] += 1
        with self.assertRaisesRegex(RuntimeError,'input mismatch'):
            integrity.journal(REJECT,data,ready,done,v,10149)

    @unittest.skipUnless((SUCCESS/'result.json').is_file(),'historical full replay')
    def test_original_receipt_and_no_conditional_play(self):
        data,ready,done,v = [read(SUCCESS/(s+'.json')) for s in ('fixed','ready','result','verification')]
        events = list(stream(SUCCESS/'events.jsonl'))
        self.assertTrue(integrity.requests(events,data,done))
        req = next(e for e in events if e['event']=='request')
        self.assertFalse(integrity.requests([req]+events,data,done))
        req['q']['until'] = dict(t=10)
        self.assertFalse(integrity.requests(events,data,done))
        saved = integrity.journal(SUCCESS,data,ready,done,v,10149)
        self.assertTrue(integrity.handoff(SUCCESS,events,saved,done['ticks'],10149,v))
        next(e for e in events if e['event']=='development_handoff')['details']['commands'].pop()
        self.assertFalse(integrity.handoff(SUCCESS,events,saved,done['ticks'],10149,v))
        self.assertFalse(integrity.video(SUCCESS,done['ticks'],v['video'],'0'*64))


if __name__=='__main__':
    unittest.main()
