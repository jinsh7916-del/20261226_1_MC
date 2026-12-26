"""Compile fixed edits at the tree and mine from observed pickup failures."""
import sys
from start import Tape, save
import desk
from replay import diff, tape


def clean_slots(data):
    # Replay 5 picked up a sapling at t=73. Keep the active hand empty so the
    # held tool cannot change mid-break. Try crafting planks from either slot
    # in a fixed order, returning anything that did not yield planks.
    wood = Tape().wait(57).key(8).wait(476).key(0).wait(3)
    for slot in (36,37):
        wood.click(slot).click(1).wait(2).shift(delay=1).click(1).click(slot)
    # Replay 3 found a sapling in slot 1. Reserve slots 29..35 for C02/C04.
    p = Tape().wait(632).key('inventory').wait(2)
    for k in range(6):
        p.click(24-k,k,'SWAP')
    p.close()
    # Replay 4 had one spare cobblestone left in hotbar 2. Free that slot
    # before retrieving the crafting table.
    bench = Tape().wait(3595).key('inventory').wait(2).swap(25,2).close()
    original=[r for r in data['commands'] if r['t'] not in (539,540,545)]
    rows = sorted(original+[r for part in (wood,p,bench) for r in part.rows.values()], key=lambda r:r['t'])
    assert len(rows)==len(set(r['t'] for r in rows))
    return dict(data, commands=rows, fixedEdit='empty hand, two recipe sources, stow drops and spare cobble')


def village(data):
    # Replay 4 missed the push of a sheep. The measured x error along the
    # north wall was 0.3015101404. Recover it over two wall-jump cycles.
    rows = data['commands']+[
        dict(t=3893,look=[-176.00921630859375,12]),
        dict(t=3904,look=[-176.00372314453125,12]),
        dict(t=3913,look=[-171.7455660077371,12])]
    # Replay 6 missed beds at [227.23,69,-219.31] and [244.28,70,-232.74].
    # Make symmetric round trips starting from rest to cross the drop areas.
    extra=0
    for at in (4170,4771):
        pickup=Tape().walk(180,10,rest=10)
        if at==4771:
            pickup.key('+left').wait(3).key('-left').wait(10)
            pickup.key('+right').wait(3).key('-right').wait(10)
        pickup.key('+back').wait(10).key('-back').wait(10)
        index=at+extra
        rows=[dict(r,t=r['t']+pickup.t) if r['t']>=index else r for r in rows]
        rows.extend(dict(r,t=r['t']+index) for r in pickup.rows.values())
        extra+=pickup.t
    return dict(data,commands=sorted(rows,key=lambda r:r['t']),length=data['length']+extra,
                extra=extra,villageEdit='no sheep contact, first and third bed pickup')


def reserve_building_slot(data):
    """Current main-A edits after the v7 bed and main-fixed2 stick issues."""
    # A stray stick makes shift-clicked recipe output merge into slot 1.
    # Drop the three possible incidentals while still in the inventory UI.
    discard = Tape().wait(550)
    for src in (36,37,38):
        discard.click(src,1,'THROW',delay=0)
    p=Tape().wait(3682).key('inventory').wait(2)
    p.click(25,0,'SWAP',delay=0)
    p.click(37,delay=0).click(36,1,delay=0).click(36,1,delay=0).click(37,delay=2)
    p.close()
    rows=sorted(data['commands']+list(discard.rows.values())+list(p.rows.values()),key=lambda r:r['t'])
    assert len(rows)==len(set(r['t'] for r in rows))
    return dict(data,commands=rows,reserveSlot='two blocks in hotbar 0 before leaving the shaft')


def play_from_birth(source,label,end=3690):
    data=clean_slots(tape(source,end))
    if end>=4772:
        data=reserve_building_slot(village(data))
    end=data['length']
    folder=desk.launch(label=label,checkpoint=source/'checkpoints/birth')
    save(folder/'fixed.json',data)
    try:
        state=desk.ask(folder,'play',length=end,commands=data['commands'])
        print(state['feet'],state['inventory'],flush=True)
    finally:
        if (folder/'result.json').exists():
            info=desk.read(folder/'result.json')
            state=info['state']
        save(folder/'compare.json',dict(source=source.name,length=end,first=diff(source,folder,min(4170,state['t'])),actual=state))


if __name__=='__main__':
    play_from_birth(desk.folder_path(sys.argv[1]),sys.argv[2],*map(int,sys.argv[3:]))
