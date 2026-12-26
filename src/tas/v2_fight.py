"""Live short combat decisions for the Nether, no changes to mobs or loot."""
from v2_branch import *
def swing(s,i,h=.72,wait=24):
 if not target(s,i):return s
 for a in [h,1.13,.21,1.52]:
  s=action(Tape().look(*track(s,i,a,0)).wait(1),False,4)
  if s.get('alarm') or not target(s,i):return s
  if s['hit'].get('id')==i:return action(Tape().key('attack').wait(wait),False,4)
 return s
def foes(s,r=3.6):
 return sorted([e for e in s['entities'] if e['type']=='blaze' and e['health']>0 and math.dist(s['eye'],e['feet'])<r],key=lambda e:math.dist(e['feet'],s['eye']))
def score(s):return [(e['id'],*[round(x,1)for x in e['feet']],round(e['health'],1)) for e in foes(s,6)]
def wave(s,limit=130):
 g=s['global']
 while s['global']-g<limit and not s.get('alarm'):
  if s['serverHealth']<6:break
  f=foes(s)
  if f:
   e=f[0];i=e['id']
   if e['health']<=9:break
   if e['feet'][1]<56.15:
    old=s['global']
    s=swing(s,i,.46,24)
    if s.get('alarm'):break
    if s['global']-old>5:continue
  s=action(Tape().wait(9),False,4,'combat')
 print(s['global'],s['serverHealth'],s.get('alarm'),score(s),flush=True)
 return s
def last(name,n=5,d=6):
 for i in range(n):
  with redirect_stdout(io.StringIO()):switch('v2-'+name)
  s=action(Tape().wait(d+i),False,1)
  es=[e for e in foes(s,4) if e['health']<=9]
  if not es:continue
  k=count(s,'blaze_rod')
  s=swing(s,es[0]['id'],.4,14)
  items=[e['feet'] for e in s['entities'] if e.get('item')=='blaze_rod']
  print(live().name,s['serverHealth'],count(s,'blaze_rod'),items,flush=True)
  if s['serverHealth']>3 and not s.get('alarm') and (items or count(s,'blaze_rod')>k):return s
 return s
