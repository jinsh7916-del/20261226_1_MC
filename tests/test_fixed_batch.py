"""Exercise the frozen-batch entry point without starting a game or touching old logs."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src/tas'))
import fixed_batch as batch
from desk import launch, read, sha, write


class FrozenTrial(unittest.TestCase):
    def test_serial_order(self):
        self.assertEqual(batch.trial_plan('CABC'), [
            dict(group='C',index=1),dict(group='A',index=1),
            dict(group='B',index=1),dict(group='C',index=2)])
        for bad in ('','C D','CDE','A2'):
            with self.assertRaises(RuntimeError):
                batch.trial_plan(bad)

    def test_no_fixed_fixtures(self):
        for mode,checkpoint in [('A',None),('C',ROOT),('Z',batch.BIRTH)]:
            with self.assertRaisesRegex(RuntimeError,'birth checkpoint'):
                launch(fixed=mode,checkpoint=checkpoint)

    @unittest.skipUnless((batch.BIRTH/'checkpoint.json').exists(),'local birth evidence')
    def test_pins(self):
        for version in batch.TAPES:
            self.assertEqual(len(batch.originals(version)['files']),16)

    def test_frozen_and_debug_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            for version,(digest,length,handoff) in batch.TAPES.items():
                p = batch.freeze_tape(Path(tmp),version,None)
                self.assertEqual(sha(p),digest)
                tape = read(p)
                clip = read(batch.freeze_tape(Path(tmp),version,handoff))
                self.assertTrue(clip['debugOnly'])
                self.assertEqual(clip['length'],handoff)
                self.assertEqual(sum(s['length'] for s in clip['sections']),handoff)
                self.assertEqual(clip['commands'],[r for r in tape['commands'] if r['t']<handoff])
                with self.assertRaises(RuntimeError):
                    batch.freeze_tape(Path(tmp),version,length)

    @unittest.skipUnless((batch.RUNS/'20261223-235841-020039-full-3').exists(),'local traces')
    def test_rejected_input_does_not_extend_prefix(self):
        f = batch.RUNS/'20261223-235841-020039-full-3'
        data = read(ROOT/'tas/main.json')
        self.assertTrue(batch.accepted_prefix(f,data,5725))
        self.assertFalse(batch.accepted_prefix(f,data,5726))
        data['commands'][0]['t'] += 1
        self.assertFalse(batch.accepted_prefix(f,data,5725))

    def test_one_request_at_zero_and_no_retry(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as root:
            folder = Path(root)/'fake'
            save = folder/'instance/saves/R3Lab'
            save.mkdir(parents=True)
            (save/'r3.marker').write_text('fake')
            (folder/'instance/options.txt').write_text('options')
            write(folder/'ready.json',dict(t=0))
            write(folder/'plan.json',dict(prepare=[]))
            mod = folder/batch.MOD.name
            mod.write_bytes(b'offline')
            submitted = batch.freeze_tape(Path(root),'main',None)
            config = dict(formal=True,tape='main',label='test',inputs=dict(files={}),
                          environment=dict(mod=sha(mod)),submitted=sha(submitted),
                          readyTimeout=1,playTimeout=1)
            process = Mock()
            process.pid = 42
            process.poll.return_value = 0
            process.wait.return_value = 0

            def spawn(**kwargs):
                self.assertEqual(kwargs['checkpoint'],batch.BIRTH)
                self.assertTrue(kwargs['return_process'])
                kwargs['before_start'](folder,['-Dr3.fixed=C'])
                self.assertTrue((Path(root)/'freeze.json').exists())
                return folder,process

            with patch.object(batch,'launch',side_effect=spawn), \
                    patch.object(batch,'ask',side_effect=TimeoutError('timeout')) as ask:
                row = batch.one(Path(root),config,dict(group='C',index=1),dict(trials=[]))
            ask.assert_called_once_with(folder,'play',length=10884,commands=read(submitted)['commands'],
                                        process=process,timeout=1)
            process.wait.assert_called_once()
            self.assertTrue(row['timedOut'])
            self.assertFalse(row['passed'])
            self.assertIn('auditError',read(folder/'fixed-run.json'))
            self.assertEqual(len(read(Path(root)/'summary.json')['trials']),1)

    def test_server_t0_and_end_are_inclusive(self):
        result = dict(ticks=1,state=dict(serverTick=11,serverTime=47))
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp)
            write(f/'ready.json',dict(serverTick=10,serverTime=46))
            for line,ok in [('{"t":1,"clock":[11,47]}',True),
                            ('{"t":0,"clock":[11,47]}',False),
                            ('{"t":1,"clock":[11,48]}',False),
                            ('',False)]:
                (f/'server.jsonl').write_text('{"t":0,"clock":[10,46]}\n'+line)
                self.assertEqual(batch.server_check(f,result)['passed'],ok)


if __name__=='__main__':
    unittest.main()
