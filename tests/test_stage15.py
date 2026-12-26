"""Read-only replay against Stage 1 captures. Use --baseline to re-run the archived pre-fix auditor."""
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src/runner'))
import audit

OLD=ROOT/'runs/r3-lab'
CAPTURES={'west':'20261223-210230-334266-west','pearl':'20261223-210058-735251-pearl',
          'barter':'20261223-210027-996778-barter'}


def archived_auditor():
    import zipfile, hashlib, types
    with zipfile.ZipFile(ROOT/"runs/r3-stage15/stage1-source.zip") as archive:
        data=archive.read("src/runner/audit.py")
    if hashlib.sha256(data).hexdigest()!="33771d03f046992a2fa59880c0fa6b94a4426e349c9f11d568c66e098453d710":
        raise RuntimeError("Stage 1 auditor snapshot changed")
    module=types.ModuleType("stage1_baseline")
    exec(compile(data,"stage1-source.zip/src/runner/audit.py","exec"),module.__dict__)
    return module


def replay(name, change=None, auditor=audit):
    folder=OLD/CAPTURES[name]
    events=audit.lines(folder/'events.jsonl')
    states=audit.lines(folder/'states.jsonl')
    end=events[-1]['tick']
    if change:
        change(events,states,end)
    def records(p):
        return events if p.name=='events.jsonl' else states
    with patch.object(auditor,'lines',records), patch.object(Path,'write_text',side_effect=lambda *a,**kw:0):
        return auditor.audit(folder)


def missing_portal(e,s,t):
    next(v for v in s if v['tick']==t-2).update(portal=0,centerMask=0)


def final_landing(e,s,t):
    land=[x for x in e if x['event']=='landed'][-1]
    for x in e:
        if x['event']=='landed' and x is not land: x['event']='contact_candidate'
    land.update(tick=t,confirmedAfter=12,ms=e[-1]['ms'],feet=e[-1]['result']['feet'])


def airborne(e,s,t):
    final_landing(e,s,t)
    for x in s:
        if t-11<=x['tick']<t: x['ground']=False


def wrong_loot(e,s,t):
    next(x for x in e if x['event']=='barter_drop').update(item='cobblestone',count=64)


FAULTS=dict(west=missing_portal,pearl=airborne,barter=wrong_loot)


@unittest.skipUnless(all((OLD/f).is_dir() for f in CAPTURES.values()),'requires Stage 1 evidence')
class Auditor(unittest.TestCase):
    def test_baseline_reproduction(self):
        old=archived_auditor()
        for key,fn in FAULTS.items():
            with self.subTest(key=key):
                self.assertTrue(replay(key,fn,old)["released"])

    def test_full_stage1_replay(self):
        runs=[d for d in OLD.iterdir() if (d/"run.json").exists()
              and json.loads((d/"run.json").read_bytes()).get("accepted")]
        self.assertGreaterEqual(len(runs),27)
        for d in runs:
            with self.subTest(folder=d.name),patch.object(Path,"write_text",side_effect=AssertionError("audit wrote a file")):
                audit.audit(d)

    def test_transient_mask_change_before_next_click(self):
        def change(e,s,t):
            first=next(a['tick'] for a in e if a['event']=='confirm')
            next(row for row in s if row["tick"]==first+1).update(mask=0,filled=0)
        with self.assertRaises(RuntimeError):
            replay("west",change)

    def test_originals(self):
        for name in CAPTURES:
            with self.subTest(name=name): replay(name)
        replay('pearl',final_landing)

    def test_transient_loss(self):
        with self.assertRaises(RuntimeError): replay('west',missing_portal)

    def test_airborne(self):
        with self.assertRaises(RuntimeError): replay('pearl',airborne)

    def test_spurious_drop(self):
        with self.assertRaises(RuntimeError): replay('barter',wrong_loot)

    def test_insufficient_evidence(self):
        for name in ('west','pearl'):
            with self.subTest(name=name),self.assertRaisesRegex(RuntimeError,'insufficient'):
                replay(name,lambda e,s,t:s.remove(next(v for v in s if v['tick']==t-4)))

    def test_old_item(self):
        def change(e,s,t):
            new=next(x for x in s if x['tick']==t)['entities']
            s[0]['entities'].append(copy.deepcopy(next(a for a in new if a['type']=='item')))
        with self.assertRaises(RuntimeError): replay('barter',change)

    def test_no_pickup(self):
        def change(e,s,t):
            for x in s:
                if x['tick']>t: x['inventory']=[a for a in x['inventory'] if a[1]!='gravel']
        with self.assertRaises(RuntimeError): replay('barter',change)

    def test_late_input(self):
        def change(e,s,t):
            e.insert(-1,dict(event='tap',key='key.use',tick=t+1,ms=e[-1]['ms']+50))
        with self.assertRaises(RuntimeError): replay('pearl',change)


if __name__=='__main__':
    if '--baseline' in sys.argv:
        for key,fn in FAULTS.items():
            print('OLD FALSE ACCEPT',key,replay(key,fn,archived_auditor()))
    else:
        unittest.main()
