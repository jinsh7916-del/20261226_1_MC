"""Trade at the live pause. Re-aim and check receipts before saving anything."""
from line_fight import *
from contextlib import redirect_stdout
import io

def bag(s):
    return tuple(sum(n for _,k,n,_ in s['serverInv'] if k==name)
                 for name in ('gold_ingot','ender_pearl','obsidian','string'))

def customer(s):
    e=target(s,s['hit'].get('id'))
    return e and e['type']=='piglin' and not e['baby'] and e['off']=='air'

def point(s):
    if customer(s): return s
    piglins=[e for e in s['entities'] if e['type']=='piglin' and not e['baby']
             and e['off']=='air' and math.dist(e['feet'],s['eye'])<3.5]
    for e in sorted(piglins,key=lambda e:math.dist(e['feet'],s['eye'])):
        if not target(s,e['id']):continue
        s=action(Tape().look(*track(s,e['id'],1,3)).wait(2),False)
        if s.get('alarm') or customer(s):break
    return s

def trade(s,n=5):
    require(s['ground'] and not s['held'] and not s['screen'] and s['hand']=='gold_ingot','equip ingots')
    for _ in range(n):
        g,p,o,l=bag(s)
        if (p>=13 and o>=5) or s.get('alarm') or not g or s['hand']!='gold_ingot': break
        s=point(s)
        if s.get('alarm') or not customer(s): break
        h=s['hit']['id']
        s=action(Tape().key('use').wait(122),False)
        f=[(e['item'],e['count']) for e in s['entities'] if 'item' in e
           and math.dist(s['eye'],e['feet'])<3.5]
        print(s['global'],h,bag(s),f,s.get('alarm'),flush=True)
        if s.get('alarm') or bag(s)[0]!=g-1: break
        if (any((k=='ender_pearl' and p<13) or (k=='obsidian' and o<5) for k,v in f)
            or bag(s)[1:3]!=(p,o)):
            s=action(Tape().wait(11),False)
            print('pickup',bag(s),flush=True)
            break
    return s

def retry(name, delays, limit=5):
    for d in delays:
        with redirect_stdout(io.StringIO()):switch(name)
        s=action(Tape().wait(d),False)
        print('restored',name,d,bag(s),flush=True)
        if s.get('alarm') or s['hand']!='gold_ingot' or not s['ground']:return s
        g,p,o,l=bag(s)
        s=trade(s,limit)
        if s.get('alarm') or (p<13 and bag(s)[1]>p) or (o<5 and bag(s)[2]>o):return s
    return s
