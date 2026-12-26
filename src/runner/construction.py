"""Player waypoints and individual blocks for the two R3 options. No setup commands."""
def gate_steps(mode,option):
    frame={tuple(p) for p in option["frame"]}
    b=min(y for _,y,_ in frame)
    z=option["frame"][0][2]
    steps=[]
    def walk(x,y,z):
        steps.append(dict(op="walk",point=[x,y,z]))
    def block(x,y,z,pillar=False):
        op="pillar" if pillar else "obsidian" if (x,y,z) in frame else "support"
        steps.append(dict(op=op,point=[x,y,z]))
    walk(-164.5,43,90.5)
    block(-165,42,89)
    walk(-164.5,43,89.48)
    block(-166,42,90)
    block(-166,42,89)
    walk(-165.5,43,89.5)
    block(-168,42,z)
    block(-167,42,90)
    if mode=="A_prime":
        block(-168,43,z)
        block(-166,43,z)
        block(-167,43,90)
        walk(-165.5,43,90.5)
        block(-166,43,90,True)
        block(-167,44,90)
        block(-166,44,90,True)
        for x in (-168,-167,-166,-165):
            block(x,b,z)
    else:
        block(-167,42,89)
    for dy in (1,2):
        for x in (-168,-165):
            block(x,b+dy,z)
    for dy in (1,2):
        block(-166,b+dy,z-1,True)
    for x in (-168,-165):
        block(x,b+3,z)
    for x in (-168,-167,-166):
        block(x,b+4,z)
    walk(-166.5,b+1,z-.5)
    walk(*option["target"])
    assert {tuple(s["point"]) for s in steps if s["op"]=="obsidian"}==frame
    return steps
