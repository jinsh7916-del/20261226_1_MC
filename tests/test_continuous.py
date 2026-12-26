"""Falsification tests on copies of the traces in memory. No game launch or writeback."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src/runner'))
import audit
from run import LAB15, ROUTE, plan_for
from evidence import one, by_event, check_sessions, check_build, check_inputs, check_recipe, check_c04


class Plans(unittest.TestCase):
    def test_only_takeoff_platform(self):
        for name in ("low","prime","surplus","low-normal"):
            p=plan_for(name,json.loads(ROUTE.read_bytes()))
            self.assertEqual([x for x in p["prepare"] if "setblock" in x or "/fill " in x],
                             ["/setblock -165 81 62 minecraft:cobblestone keep"])
            self.assertFalse(any("ender_eye" in c for c in p["prepare"]))
            self.assertEqual(p["skills"],["pearl","build","travel","approach","craft","fill"])
            self.assertEqual(p["throwAngles"],[-.5,45.5])
            self.assertEqual(p["initialPearls"],14 if name=="surplus" else 13)
            blocks=[v["point"] for v in p["construction"] if v["op"]=="obsidian"]
            self.assertEqual(sorted(blocks),sorted(p["routeFrame"]))
            self.assertEqual(len(blocks),10)

    def test_c17_handoff(self):
        p=plan_for("B-craft",json.loads(ROUTE.read_bytes()))
        self.assertEqual(p["skills"],["travel","loot","craft","continue","fill"])
        self.assertEqual(p["legs"][p["lootEnd"]]["op"],"craft")
        self.assertEqual(p["legs"][p["lootEnd"]-1]["op"],"loot")


def recording(case):
    for d in sorted(LAB15.glob("*-"+case)):
        if (d/'run.json').exists():
            meta=json.loads((d/'run.json').read_bytes())
            if meta.get("accepted") and meta["case"]==case and meta.get('series')=="final":
                return d
    raise unittest.SkipTest("Needs a successful final "+case+" capture")


class Evidence(unittest.TestCase):
    def load(self,case="low"):
        self.d=recording(case)
        self.events=audit.lines(self.d/"events.jsonl")
        self.samples=audit.lines(self.d/"states.jsonl")
        self.states={s["tick"]:s for s in self.samples}
        self.plan=json.loads((self.d/"plan.json").read_bytes())
        self.result=json.loads((self.d/"result.json").read_bytes())

    def test_real_saves(self):
        for case in ("low","prime","surplus"):
            with self.subTest(case=case):
                r=audit.audit(recording(case))
                self.assertEqual((r["savedFrame"],r["savedSourceBlocks"],r["savedEyes"],r["savedPortal"]),(10,6,12,9))
                self.assertEqual(r["saved_ender_pearl"],int(case=="surplus"))

    def test_mismatched_session_result(self):
        self.load()
        by_event(self.events,"skill_end")[2].update(success=False)
        with self.assertRaises(RuntimeError):
            check_sessions(self.plan,self.events,self.samples,self.result)

    def test_still_sliding_at_handoff(self):
        self.load()
        t=one(self.events,"landed")['tick']
        for i in range(12):
            s=self.states[t-11+i]
            s["feet"][0]-=.008*(11-i)
            s["velocity"][0]=.008
        with self.assertRaisesRegex(RuntimeError,"stationary"):
            audit.check_pearl(self.events,self.samples)

    def test_unexplained_landing_jump(self):
        self.load()
        t=one(self.events,"landed")['tick']
        self.states[t-7]["feet"][2]+=.1
        with self.assertRaisesRegex(RuntimeError,"unexplained"):
            audit.check_pearl(self.events,self.samples)

    def test_missing_travel(self):
        self.load()
        one(self.events,"destination")["dimension"]="minecraft:the_nether"
        with self.assertRaises(RuntimeError):
            check_inputs(self.plan,self.events,self.samples,self.result)

    def test_missing_tick_while_walking(self):
        self.load()
        self.samples.remove(self.states[one(self.events,"destination")["tick"]+5])
        with self.assertRaises(RuntimeError):
            check_inputs(self.plan,self.events,self.samples,self.result)

    def test_unmatched_use(self):
        self.load()
        extra=one(self.events,"landed").copy()
        extra.update(event="tap",key="key.use")
        self.events.insert(self.events.index(one(self.events,"landed"))+1,extra)
        with self.assertRaises(RuntimeError):
            check_inputs(self.plan,self.events,self.samples,self.result)

    def test_prebuilt_obsidian(self):
        self.load()
        placed=by_event(self.events,"place_gate")
        i=next(i for i,a in enumerate(placed) if a["hand"]=="obsidian")
        self.states[placed[i]["tick"]]["construction"][i]="obsidian"
        with self.assertRaises(RuntimeError):
            check_build(self.plan,self.events,self.samples)

    def test_wrong_face_even_if_events_match(self):
        self.load()
        action=by_event(self.events,"place_gate")[0]
        action["hit"]["face"]="DOWN" if action["hit"]["face"]=="UP" else "UP"
        self.states[action["tick"]]["hit"]=action["hit"]
        with self.assertRaises(RuntimeError):
            check_build(self.plan,self.events,self.samples)

    def test_forged_total(self):
        self.load()
        a=by_event(self.events,"placed")[3]
        self.states[a["tick"]]["inventory"].append([29,a["block"],1,0])
        with self.assertRaises(RuntimeError):
            check_build(self.plan,self.events,self.samples)

    def test_forged_craft(self):
        self.load()
        a=one(self.events,"crafted")
        a["powder"]=1
        self.states[a["tick"]]["inventory"].append([29,"blaze_powder",1,0])
        with self.assertRaises(RuntimeError):
            check_recipe(self.events,self.samples)

    def test_wrong_swap(self):
        self.load("surplus")
        swap=by_event(self.events,"swap")[0]
        swap["to"]=30
        with self.assertRaises(RuntimeError):
            check_inputs(self.plan,self.events,self.samples,self.result)

    def test_wrong_bucket(self):
        self.load("C04-three")
        step=by_event(self.events,"scooped")[0]
        self.states[step['tick']]['hand']='bucket'
        with self.assertRaises(RuntimeError):
            check_c04(self.plan,self.events,self.samples)

    def test_no_hit(self):
        self.load("west-hit-row")
        for s in self.samples:
            s["hurt"]=0
        with patch.object(audit,"lines",lambda p:self.events if p.name=="events.jsonl" else self.samples):
            with self.assertRaisesRegex(RuntimeError,"impact"):
                audit.audit(self.d)

    def test_no_resume(self):
        self.load("west-resume")
        by_event(self.events,"fill_start")[1]["mask"]=0
        with patch.object(audit,"lines",lambda p:self.events if p.name=="events.jsonl" else self.samples):
            with self.assertRaisesRegex(RuntimeError,"checkpoint"):
                audit.audit(self.d)


if __name__=="__main__":
    unittest.main()
