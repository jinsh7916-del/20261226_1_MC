"""Rechallenge the End from a fresh v2-six or v2-roof. No save or switch.

Use only on the paused copy in the same-world controller. This ends at the
kill, a timeout, an alarm, or the first incompatible game observation.
"""
from v2_branch import Tape, action, aim, brief, go, old, read, LIVE, require, status, walk_to
import v2_end as beds
import line_end as end


def climb():
    t=Tape().key(4).look(90,90).key('+jump').wait(4)
    for i in range(4):
        t.key('use').wait(10 if i!=3 else 4)
    return t.key('-jump').wait(5)


def approach(s, budget):
    while budget>0 and s.get('dragonPhase') not in (1,2,3):
        n=min(budget,120)
        s=go(Tape().wait(n),'combat',hp=6,until={'dragonPhase':2})
        budget-=n
    return s


def stage(s):
    require(s['t']==0 and read(LIVE)['safe']=='v2-six','Load v2-six')
    s=old(24297,24319)
    s=go(end.arrival(s,5))
    require(s['feet'][1]==58 and s['serverHealth']>6,'Check the pearl landing')
    go(Tape().walk(85,126,True,True,pitch=42,rest=12),waypoint=[2.18,-3.47])
    s=go(Tape().walk(74,43,True,True,pitch=42,rest=12))
    require(s['feet'][1]==61,'Check westward approach')
    s=go(walk_to(s,.5,-2.5,True))
    go(end.shield(s,6))
    go(Tape().walk(37,14,pitch=53,rest=9))
    s=go(Tape().key('inventory').wait(3).swap(9,0).swap(11,1).swap(12,2)
         .swap(33,5).swap(13,6).swap(35,7).close())
    s=go(walk_to(s,-1.08,.44))
    s=go(end.place(s,0))
    require(s['hit'].get('block')=='white_bed','Check first bed')
    go(Tape().key('inventory').wait(3).swap(11,0).swap(35,4).close())
    s=go(Tape().key(0).walk(90,24,jump=True,pitch=50,rest=12))
    require(-5.70<=s['feet'][0]<=-5.30,'Check shelter X')
    s=go(Tape().mine(90,90,97,7))
    s=go(Tape().key(4).use(*aim(s['eye'],[-5,60.5,.5])))
    require(s['hit'].get('pos')==[-6,60,0],'Check cover placement')
    return s


def try_cycle(budget=1050):
    s=status()
    name=read(LIVE)['safe']
    require(name in ('v2-six','v2-roof') and s['t']==0 and not s.get('alarm'),
            'Use a fresh v2-six or v2-roof copy')
    if name=='v2-six':
        s=stage(s)
    s=approach(s,budget)
    if s.get('dragonPhase')!=2:
        return s
    require(s['hit'].get('block')=='nether_bricks','Check the roof')
    go(Tape().key(0).mine(180,-90,17,4),'combat')
    s=go(climb(),'combat')
    require(s['feet'][1]==62,'Check the pillar')
    go(Tape().walk(-90,18,pitch=52,rest=12),'combat')
    s=go(Tape().walk(-90,5,pitch=36,rest=9),'combat')
    require(s['feet'][1]==60,'Check bedrock rim')
    s=go(walk_to(s,-1.082,.44),'combat')
    s=go(Tape().look(*end.bed_aim(s)).wait(2),'combat')
    if s.get('dragonPhase')==2:
        s=go(Tape().wait(540),'combat',hp=5,until={'dragonPhase':3})
    if s.get('dragonPhase')!=3:
        return s
    def step(tape):
        return action(tape,False,hp=4,mode='combat')
    s=step(beds.apple(s))
    return s if s.get('alarm') else beds.fight(s,step)


if __name__=='__main__':
    end.report(brief(try_cycle()))
