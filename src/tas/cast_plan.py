"""Offline C04 aiming sheet for a natural start. No live inputs, fixtures or state writes.
Arguments are the planned stationary feet and zero-based hotbar slots.
The five-pour timing comes from old measured clicks. The support and
gold aims are geometric candidates and must be checked in the actual client.
"""
import argparse
import math

from cast import DEMO, OUT, extract, readlog, save, chunk


def angle(feet, point, crouch=False):
    x,y,z=feet
    X,Y,Z=point
    y+=1.27 if crouch else 1.62
    return [math.degrees(math.atan2(x-X,Z-z))%360,
            math.degrees(math.atan2(y-Y,math.hypot(X-x,Z-z)))]


def aims(feet,bucket,pick):
    if not (0<=bucket<9 and 0<=pick<9 and bucket!=pick):raise ValueError('hotbar slots')
    x,y,z=feet
    if not (167.2<=x<=167.8 and y==51 and -316.8<=z<=-316.2):
        raise ValueError('check pad position')
    extract() # also verifies demo hashes
    points={r['tick']-207:r['point'] for r in readlog(DEMO/'events.jsonl')
            if r['event']=='aim' and r['tick']<=291}
    rows=[(0,None,None,f'hotbar.{bucket+1}')]
    for t,point in points.items():
        rows.append((t,*angle(feet,point)))
        if t<84:rows.append((t+1,None,None,'use'))
    # Leave the source drained and the centre support in place below the cleared dam.
    # No ignition here. Recover the three gold blocks first.
    rows.extend([(83,None,None,f'hotbar.{pick+1}'),(85,None,None,'+attack'),(102,None,None,'-attack')])
    return chunk(250,*rows)


def sheet():
    p=(167.5,51,-319.5)
    q=(167.5,49,-315.5)
    specs=[
        ('water source',(165.5,62,-320.5),(165.5,61.5,-318.5),False),
        ('pad 1',p,(167.5,49,-316.92),False),
        ('pad 2',p,(167.5,50,-316.7),False),
        ('north W',p,(165.9375,51.55,-320.5),True),
        ('north C',p,(167.5,51,-320.25),False),
        ('north E',p,(168.5,51,-320.25),False),
        ('south support',(167.5,51,-318.715),(167.5,50.5,-319),True),
        ('south C',p,(167.5,51,-318.5),False),
        ('south W',(166.5,51,-319.5),(167,51.5,-318.5),False),
        ('south E',(168.5,51,-319.5),(168,51.5,-318.5),False),
        ('seal east lava',q,(167.5,48,-313.5),False),
        ('seal west lava',q,(166.5,48,-313.5),False),
    ]
    return [dict(name=name,feet=feet,point=point,crouch=cr,look=angle(feet,point,cr))
            for name,feet,point,cr in specs]


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--feet',nargs=3,type=float,default=(167.5,51,-316.6))
    cli.add_argument('--bucket',type=int,default=7)
    cli.add_argument('--pick',type=int,default=8)
    q=cli.parse_args()
    save(OUT/'support-aims.json',sheet())
    save(OUT/'planned-pour.json',aims(q.feet,q.bucket,q.pick))
