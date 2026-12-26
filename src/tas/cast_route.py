"""Fixed-input composition primitives for the R3 double-cage experiment.
No client access in this module. Inputs are solved before playback.
"""
from cast import chunk, join, math


def move(yaw, n, jump=False, sprint=False, stop=8, pitch=17):
    keys=['forward']+(['sprint'] if sprint else [])+(['jump'] if jump else [])
    return chunk(n+stop,(0,yaw,pitch,*('+'+k for k in keys)),
                 (n,None,None,*('-'+k for k in keys)))


def estimate(n, jump, sprint, stop=10):
    """First candidate on a level, full-block floor; calibrated separately in-game."""
    x=v=0
    vy=y=0
    ground=True
    for i in range(n+stop):
        if abs(v)<.003:
            v=0
        if i<n:
            if jump and ground:
                vy=.42
                v+=.2 if sprint else 0
            v+=(.098 if ground else .0196)*(1.3 if sprint else 1)
        x+=v
        y+=vy
        v*=.546 if ground else .91
        ground=y<=0
        if ground:y=vy=0
        vy=(vy-.08)*.98
    return x


def line(dx,dz,jump=False,sprint=False,stop=10):
    length=math.hypot(dx,dz)
    yaw=math.degrees(math.atan2(-dx,dz))
    n=min(range(1,max(4,int(length*5)+5)), key=lambda k: abs(estimate(k,jump,sprint,stop)-length))
    return move(yaw,n,jump,sprint,stop)


def tower(n,slot=2):
    # Input row t+4 targets the top face below the jumping player's feet.
    return chunk(10*n+2,(0,0,90,'hotbar.'+str(slot),'+jump'),
                 *((i*10+4,None,None,'use') for i in range(n)),(10*n-2,None,None,'-jump'))


def backbridge(n,slot=2,yaw=-90,first=21,interval=18):
    """Sneak against the edge, then place by clicking each exposed side."""
    last=first+interval*(n-1)
    return chunk(last+8,(0,yaw,81,'hotbar.'+str(slot),'+sneak'),(2,None,None,'+back'),
        *((first+interval*i,None,None,'use') for i in range(n)),
        (last+2,None,None,'-back'),(last+6,None,None,'-sneak'))


def descent():
    # Start at the predicted Nether exit on the z-axis portal. On +x, pass
    # around the side post. The survey gives solid netherrack from Y47 to Y49.
    return join(move(-90,9),chunk(28,(0,-90,90,'hotbar.9'),
            (1,None,None,'+attack'),(20,None,None,'-attack')))


def bore(n):
    # Iron pick breaks netherrack in 2 progress updates. Add one acquisition
    # tick and five ticks of vanilla cooldown. Alternate lower and upper cells.
    turns=[(16*i+4,-90,0) for i in range(n)]+[(16*i+12,-90,74) for i in range(n-1)]
    return chunk(16*n+2,(0,-90,74,'+forward'),(1,None,None,'+attack'),*turns,
                 (16*n-3,None,None,'-attack'),(16*n+1,None,None,'-forward'))


def chest_corner():
    """Take the z=59 aisle and push against the SE corner at the east chest.
    No look changes or key durations depend on an entity observation.
    """
    return chunk(85,(0,77,16,'+forward','+sprint'),
        (38,180,16,'-forward','-sprint'),(46,180,14,'+forward'),
        (52,90,15,'-forward'),(60,90,15,'+forward'),(68,0,51,'-forward'))


def nether(pick=8,building=1,normal=True,corner=False):
    """Translate the absolute C04 tape into a relative exit-to-C37 clip.

    Start motionless on the ground at (20.5, 50, -38.5). Use zero-based
    hotbar indices. 'building' is the empty slot that receives netherrack.
    If normal=True use five empty-handed attack ticks to consume residual
    vanilla block-breaking cooldown before switching to the pick.
    """
    import json
    from cast import OUT
    if not (0<=pick<=8 and 0<=building<=8 and pick!=building):
        raise ValueError('hotbar slots')
    tape=json.loads((OUT/'double-cage.json').read_bytes())
    rows=[]
    for row in tape['commands']:
        if row['t']<378: continue
        if corner and row['t']>=3255:continue
        for op in row.get('ops',[]):
            if op==['tap','key.hotbar.9']:
                op[1]=f'key.hotbar.{pick+1}'
            elif op==['tap','key.hotbar.2']:
                op[1]=f'key.hotbar.{building+1}'
        if normal:
            if row['t']==395: row['ops'].insert(0,['hold','key.attack',False])
            if row['t']==415: row['t']=411
        rows.append(dict(row,t=row['t']-378))
    if normal:
        rows.extend([dict(t=11,look=[-90,90],ops=[['tap',f'key.hotbar.{building+1}']]),
                     dict(t=12,ops=[['hold','key.attack',True]])])
    if corner:
        rows.extend(dict(r,t=r['t']+3255-378) for r in chest_corner()['commands'])
    return dict(length=3340-378,commands=sorted(rows,key=lambda row:row['t']))
