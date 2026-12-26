"""Re-aim each exchange. Read live off-hand, server receipt and actual mob range."""
from v2_branch import *
from line_trade import point, customer, bag
def clearbag(s,yaw=-90):
 keepitems={'white_bed','yellow_bed','spruce_planks','crafting_table','nether_bricks','blaze_powder','obsidian','ender_pearl','string','apple','gold_ingot','cobblestone','crying_obsidian','iron_pickaxe','flint_and_steel'}
 t=Tape().look(yaw,-8).key('inventory').wait(3)
 for i,k,n,d in s['inventory']:
  if 9<=i<=35 and k not in keepitems:t.click(i,1,'THROW')
 return go(t.close(),'trade')
def order(s,n=2):
 for j in range(n):
  s=point(s)
  if not customer(s):break
  g=bag(s)[0]
  s=action(Tape().key('use').wait(3),False,5,'trade')
  if s.get('alarm') or bag(s)[0]!=g-1:break
 return s
def loot(s):
 print(s['global'],bag(s),[(e['item'],e['count']) for e in s['entities'] if 'item' in e and math.dist(e['feet'],s['eye'])<2.8],flush=True)
 return s

def pairs(s,rounds=2,reserve=6):
    """Give one ingot per free adult and watch the hand-off during the next round."""
    require(s['hand']=='gold_ingot' and not s.get('alarm'),'check hand')
    start=bag(s)
    for _ in range(rounds):
        before=bag(s)[0]
        if before<=reserve:break
        s=order(s,min(2,before-reserve))
        if s.get('alarm') or bag(s)[0]==before:break
        # Check the first hand before its 120 tick inspection expires.
        s=go(Tape().wait(110),'trade')
        for i in range(9):
            if not any(e.get('off')=='gold_ingot' and e['type']=='piglin'
                       and math.dist(e['feet'],s['feet'])<4 for e in s['entities']):break
            s=go(Tape().wait(2),'trade')
        loot(s)
        if any(e.get('item') in ('ender_pearl','obsidian','string')
               and math.dist(e['feet'],s['feet'])<4 for e in s['entities']):
            s=go(Tape().wait(10),'trade')
        if bag(s)[1:]!=start[1:]:break
    return s
