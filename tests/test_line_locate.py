"""Locating a frame at a reload must not replay the rejected suffix."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src/tas'))
import line
from desk import sha, write


class Locate(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        self.chain=[]
        for run, name, parent, first, last in [('a','logs','birth',0,3),('b','bench','logs',3,6)]:
            (root/name).mkdir()
            inp=root/name/'inputs.json'
            write(inp,dict(commands=[dict(t=t,look=[t,0]) for t in range(last-first)]))
            self.chain.append(dict(run=run,name=name,parent=parent,start=first,stop=last,
                                   base=first,inputsSHA256=sha(inp)))
        ctx=patch.multiple(line,STORE=root,folder_path=lambda name:root/name,history=lambda _:self.chain,
                           meta=lambda name:dict(stop={'birth':0,'logs':3,'bench':6}[name]))
        ctx.start()
        self.addCleanup(ctx.stop)

    def test_exact_seam(self):
        out=line.locate('bench',3)
        self.assertEqual(Path(out['raw']).parent.name,'a')
        self.assertEqual((out['frame'],out['restore'],out['offset']),(3,'logs',0))
        self.assertEqual(Path(out['draft']).parent.name,'bench')
        self.assertEqual(out['nearby'][0],dict(t=3,look=[0,0]))
        self.assertNotIn('tryPrefix',out)

    def test_before_and_after(self):
        self.assertEqual(line.locate('bench',0)['restore'],'birth')
        self.assertTrue(line.locate('bench',5)['tryPrefix'].endswith('--to 2'))
        out=line.locate('bench',6)
        self.assertEqual(out['restore'],'bench')
        self.assertNotIn('draft',out)
        for t in (-1,7):
            with self.assertRaises(RuntimeError):
                line.locate('bench',t)

    def test_reject_input_drift(self):
        self.chain[-1]['inputsSHA256']='changed'
        with self.assertRaisesRegex(RuntimeError,'changed draft'):
            line.locate('bench',4)
