"""Offline regressions for the R3 plan and evidence checks. No Minecraft process is started."""
import copy
import json
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src/runner"))

from run import CASES, ROUTE, RUNS, plan_for
from audit import check_fill, lines
from review import check_engine


@unittest.skipUnless(ROUTE.exists(), "R3 handover not extracted")
class Route(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.route = json.loads(ROUTE.read_bytes())

    def test_r3_geometry(self):
        for side in ("west", "north"):
            plan = plan_for(side, self.route)
            x,y,z = plan["feet"]
            frames = plan["sequence"]
            self.assertEqual(len(set(tuple(q["frame"]) for q in frames)), 12)
            self.assertEqual(frames[-1]["frame"], [math.floor(n) for n in [x,y,z]])
            for q in frames:
                a,b,c = q["hit_top"]
                self.assertAlmostEqual(math.dist([x,y+1.62,z],[a,b,c]), q["reach"], places=5)
                self.assertLess(q["reach"],4.5)
                self.assertEqual([math.floor(n) for n in [a,b,c]], q["frame"])
                self.assertAlmostEqual(math.degrees(math.atan2(y+1.62-b, math.hypot(x-a,z-c))),
                                       q["pitch"],places=3)

    def test_source_integrity(self):
        self.assertEqual(set(check_engine()), {"west","north","C04","A_prime"})
        old = copy.deepcopy(self.route)
        for name in CASES:
            plan = plan_for(name,self.route)
            self.assertEqual(plan["world"], "R3Lab")
            self.assertEqual(plan["prepare"][-1],"/gamemode survival @s")
            self.assertFalse(any("end_portal" in command for command in plan["prepare"]))
            self.assertTrue(all(command.startswith("/") for command in plan["prepare"]))
        self.assertEqual(old,self.route)

    def test_chest_baseline(self):
        plan = plan_for("B-craft",self.route)
        self.assertEqual((plan["initialPearls"],plan["initialEyes"]),(11,0))
        self.assertNotIn("ender_eye"," ".join(plan["prepare"]))
        self.assertEqual([s["op"] for s in plan["legs"] if s["op"]!="walk"],["door","loot","craft","door"])

    def test_cast_fixture(self):
        for name in ("C04","C04-three"):
            plan=plan_for(name,self.route)
            self.assertEqual(len([c for c in plan["prepare"] if c.startswith("/setblock")]),9)
            self.assertFalse(any("obsidian" in c and "setblock" in c for c in plan["prepare"]))
            self.assertEqual(len(set(tuple(v) for v in plan["cast"]["lava_sources"])),5)
        self.assertEqual(plan_for("C04",self.route)["cast"]["sourceOrder"],[3,4,0,1,2])


class Replay(unittest.TestCase):
    def setUp(self):
        for d in sorted(RUNS.glob("*-west"), reverse=True):
            if (d/"run.json").exists() and json.loads((d/"run.json").read_bytes()).get("accepted"):
                self.p=json.loads((d/"plan.json").read_bytes())
                self.r=json.loads((d/"result.json").read_bytes())
                self.e=lines(d/"events.jsonl")
                self.s=lines(d/"states.jsonl")
                return
        self.skipTest("Requires one completed real west run")

    def check(self):
        return check_fill(self.p,self.e,self.s,self.r)

    def test_real_trace(self):
        self.assertEqual(self.check()["active"],9)

    def test_duplicate_click(self):
        self.e.append(next(e for e in self.e if e["event"]=="tap" and e["key"]=="key.use"))
        with self.assertRaises(RuntimeError):
            self.check()

    def test_wrong_count(self):
        t=next(e["tick"] for e in self.e if e["event"]=="confirm")
        next(s for s in self.s if s["tick"]==t)["count"]=12
        with self.assertRaises(RuntimeError):
            self.check()

    def test_late_confirmation(self):
        next(e for e in self.e if e["event"]=="confirm")["lagTicks"]=21
        with self.assertRaises(RuntimeError):
            self.check()

    def test_misdirected_use(self):
        next(e for e in self.e if e["event"]=="use")["hit"]["pos"]=[0,0,0]
        with self.assertRaises(RuntimeError):
            self.check()

    def test_incomplete_portal(self):
        next(s for s in self.s if s["tick"]==self.r["tick"])["centerMask"]=510
        with self.assertRaises(RuntimeError):
            self.check()

    def test_projectile(self):
        self.s[-1]["entities"].append({"type":"eye_of_ender"})
        with self.assertRaises(RuntimeError):
            self.check()


if __name__=="__main__":
    unittest.main()
