"""Repeatable Stage 1.5 trials. A launcher never reuses a world."""
import argparse
import json
import sys
from run import LAB15, MOD, build, run, sha
from video import ensure_ffmpeg

ROUTES=["low","prime"]*5+["surplus","low-normal"]
CORE="west north west-deflect north-deflect west-drift stop B-craft C04-three C04 west-shift west-hit-row west-hit west-delay west-missing west-menu west-stop west-resume west-split bridge barter combat walk wall observe pearl-control west-f8 west-focus".split()


def suite(group):
    ensure_ffmpeg()
    libs=build()
    digest=sha(MOD)
    scenarios={"routes":ROUTES,"core":CORE,"all":ROUTES+CORE}[group]
    failures=[]
    for name in scenarios:
        if sha(MOD)!=digest or (LAB15/'STOP').exists():
            print("Batch halted by build change or STOP.")
            return 2
        known=set(LAB15.glob("20*"))
        if run(name,libs,series="final"):
            continue
        failures.append(name)
        paths=set(LAB15.glob("20*"))-known
        if len(paths)!=1:
            return 2
        folder=paths.pop()
        info=json.loads((folder/"run.json").read_bytes())
        result=info.get("result",{})
        reason=result.get("reason")
        if ((folder/"STOP").exists() or reason in ("emergency_stop","paused","focus_lost","unexpected_menu")
                or not result.get("startMs") or not result.get("released") or info.get("exitCode")!=0):
            print("Batch halted",reason)
            return 2
    print("Trials",len(scenarios),"unsuccessful",failures,"build",digest)
    return int(bool(failures))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("group",choices=("routes","core","all"),default="all",nargs="?")
    sys.exit(suite(p.parse_args().group))
