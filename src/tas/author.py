"""Interactive authoring helpers. One pause read, then an immutable list of events."""
from start import Tape, show, aim, toward
from desk import *
from math import floor, hypot, degrees, atan2

class Session:
    def __init__(self,folder):
        self.folder=folder_path(folder)
        self.s=ask(self.folder)
        self.x,self.y,self.z=self.s['feet']
        self.a=Tape()
    def inspect(self,rad=3,dy=-1,n=4):
        m=self.s
        x,y,z=map(floor,m['feet'])
        h=ask(self.folder,'scan',x=x,y=y,z=z,radius=max(rad,abs(dy),abs(dy+n-1)))['blocks']
        b={(i,j,k):v for i,j,k,v,_ in h}
        icons={'air':' ','cave_air':' ','grass':' ','tall_grass':' ','water':'~','lava':'L','magma_block':'M','stone':'.','dirt':'d','grass_block':'g','cobblestone':'c','oak_log':'T','oak_planks':'P','oak_door':'D','glass_pane':'|','torch':'t','wall_torch':'t','yellow_bed':'B','white_bed':'B','oak_stairs':'s','chest':'C','cobblestone_stairs':'S','oak_fence':'f','obsidian':'O','crying_obsidian':'X','netherrack':'n','gold_block':'G','coal_ore':'o','gravel':'v','sand':'s','grass_path':'p','mossy_cobblestone':'m','stone_bricks':'b','stone_brick_stairs':'r','stone_brick_wall':'w','stone_slab':'_','spruce_leaves':'*','spruce_log':'T','oak_leaves':'*','stripped_oak_log':'T'}
        print('y',y+dy,'to',y+dy+n-1)
        print('     '+' '.join(''.join(str(i%10) for i in range(x-rad,x+rad+1)) for _ in range(n)))
        for k in range(z-rad,z+rad+1):
            print('%4d'%k,' '.join(''.join(icons.setdefault(b.get((i,j,k),'air'),str(len(icons)%10)) for i in range(x-rad,x+rad+1)) for j in range(y+dy,y+dy+n)))
        print({k:v for k,v in icons.items() if v.isdigit()})
    def go(self,x,z,n=None,run=False,jump=False,rest=8,p=12):
        yaw=toward((self.x,self.y,self.z),x,z)
        if n is None: n=max(1,round(hypot(self.x-x,self.z-z)/(.35 if jump and run else .28 if run else .216)))
        return self.a.walk(yaw,n,run,jump,p,rest)
    def mine(self,x,y,z,n=15,k=None,rest=3):
        if k!=None: self.a.key(k)
        return self.a.mine(*aim(self.s['eye'],(x,y,z)),n,rest)
    def use(self,x,y,z,k=None,rest=6):
        if k!=None: self.a.key(k)
        return self.a.use(*aim(self.s['eye'],(x,y,z)),rest)
    def play(self,label):
        tape=self.a.data()
        path=self.folder/'drafts'/('%06d-'%self.s['t']+label+'.json')
        path.parent.mkdir(exist_ok=True)
        if path.exists(): raise FileExistsError(path)
        write(path,tape)
        self.s=ask(self.folder,'play',**tape)
        show(self.s)
        return self.s
