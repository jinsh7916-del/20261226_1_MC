"""Inventory and travel inputs for the continuous bastion -> stronghold branch."""
from v2_branch import *

def hotbar(s, plan, discard=()):
    """Player inventory slot indices, 0..8 for hotbar. Only normal UI clicks."""
    require(not s['screen'] and not s['held'] and s['inventory']==s['serverInv'],'check inventory')
    inv={i:(k,n) for i,k,n,d in s['inventory'] if i<36}
    t=Tape().key('inventory').wait(3)
    locked=set()
    for k,item in plan.items():
        require(0<=k<=8,'bad hotbar index')
        if inv.get(k,(None,))[0]!=item:
            opts=[(n,i) for i,(name,n) in inv.items() if name==item and i not in locked]
            require(opts,'missing '+item)
            _,i=max(opts)
            t.swap(i+36 if i<9 else i,k)
            inv[i],inv[k]=inv.get(k,('air',0)),inv[i]
        locked.add(k)
    for k,item in discard:
        require(inv[k][0]==item and k not in locked,'unexpected stack')
        t.click(k+36 if k<9 else k,1,'THROW')
    s=go(t.close())
    actual={i:name for i,name,n,d in s['serverInv']}
    require(all(actual.get(i)==name for i,name in plan.items()),'check swap')
    return s

def lake(s):
    require(count(s,'obsidian')>=10 and count(s,'ender_pearl')>=14
            and count(s,'crying_obsidian')>=3 and count(s,'blaze_powder')==12,'check supplies')
    return hotbar(s,{0:'flint_and_steel',1:'iron_pickaxe',2:'blaze_powder',
                     5:'ender_pearl',6:'obsidian',7:'nether_bricks'})

def sprint():
    return Tape().look(-81.42466184,13).key('+forward','+sprint').wait(23).look(
            -54.42825041,13).wait(5).key('-forward','-sprint').wait(9)

def apples(s):
    require(s['serverFood']<=15 and count(s,'apple')>=3,'save a golden apple')
    s=hotbar(s,{0:'apple'})
    return go(Tape().key(0).look(0,36).wait(2).key('+use').wait(66).key('-use').key(6).wait(3))

def unpack(s):
    slot=next(i for i,k,n,d in s['inventory'] if k=='gold_block')
    return go(Tape().key('inventory').wait(3).click(slot+36 if slot<9 else slot)
              .click(1).wait(3).shift().close())

def chest(s):
    require(s['screen'] and s['cursor'][1]==0,'open the double chest')
    t=Tape()
    for i,k,n,d in s['slots']:
        if i<54 and k in ('obsidian','string','crying_obsidian','gold_ingot'):
            t.shift(i,2)
    return go(t.close())
