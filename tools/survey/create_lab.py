"""Make a uniquely named closed-save copy. The original is only read."""
import gzip, shutil, struct, zipfile
from source import *
assert not lab.exists() and not (A/lab.name).exists()
assert R['level_info'](W)['seed']=='1764513580'
data=nbt(W/'level.dat')['Data']
assert data['LevelName']=='Survey' and data['GameType']==1 and data['allowCommands']
assert not data.get('ScheduledEvents') and not data['Player'].get('Inventory')
for dim in (W,W/'DIM-1'):assert not nbt(dim/'data/chunks.dat')['data']['Forced']
assert read_json(out/'audit.json')['states']=={'full':718}
log=(W.parents[1]/'logs/latest.log').read_bytes().decode('gb18030','replace')
assert log.rfind('Stopping server')>log.rfind('加载批次已完成')>0
assert (W/'datapacks/MC-Survey-1764513580.zip').read_bytes()==(ROOT/'TABLE/MC-Survey-1764513580.zip').read_bytes()
# Use only the verified, closed primary save and create a new folder.
baseline=fingerprints(W)
if (A/'primary-sha256.json').exists():
    assert read_json(A/'primary-sha256.json')==baseline
else:
    write_json(A/'primary-sha256.json',baseline)
shutil.copytree(W,lab,ignore=shutil.ignore_patterns('session.lock'))
assert fingerprints(lab)==baseline
def string(s):
    b=s.encode('ascii')
    return struct.pack('>H',len(b))+b
p=lab/'level.dat'
b=gzip.decompress(p.read_bytes())
key=b'\x08'+string('LevelName')
assert b.count(key+string('Survey'))==1
p.write_bytes(gzip.compress(b.replace(key+string('Survey'),key+string(lab.name))))
assert nbt(p)['Data']['LevelName']==lab.name
items=[]
for d,h in hits:
    if h['kind']!='chest':continue
    x,y,z=h['pos']
    t=tile(d,x,y,z)
    assert t['LootTable']==h['loot_table'] and t['LootTableSeed'] and h['contents']=='pending'
    assert name(d,x,y+1,z) in ('air','cave_air')
    items.append(dict(dim=d,pos=[x,y,z],table=t['LootTable'],seed=str(t['LootTableSeed']),
                 part=blk(d,x,y,z)['Properties']['type'],above2=name(d,x,y+2,z)))
assert len(items)==38
priority=['village/village_plains_house','ruined_portal','simple_dungeon','stronghold_corridor',
          'stronghold_library','igloo_chest','nether_bridge','bastion_treasure','bastion_other']
items.sort(key=lambda v:(priority.index(v['table'].split(':chests/')[-1]),v['pos'][0]<0, v['above2'] not in ('air','cave_air')))
# First new area should have two blocks of free space above its first chest.
for i,e in enumerate(items):
    e['id']=f'c{i+1:02d}'
write_json(A/'targets.json',items)
pack=lab/'datapacks/SurveyLab-20261223.zip'
with zipfile.ZipFile(pack,'x',zipfile.ZIP_DEFLATED) as zf:
    zf.writestr('pack.mcmeta',json.dumps({'pack':{'pack_format':5,'description':'Survey Lab | copied save only'}}))
    def fun(key,lines):
        zf.writestr('data/surveylab/functions/'+key+'.mcfunction','\n'.join(lines)+'\n')
    def msg(s):return 'tellraw @s '+json.dumps({'text':'[SurveyLab] '+s})
    fun('verify',[msg(lab.name)])
    carts=[]
    for key in r['chunks']:
        d,cx,cz=map(int,key.split('/'))
        for cart in chunk(d,cx,cz)['Entities']:
            if cart['id']!='minecraft:chest_minecart':continue
            x,y,z=cart['Pos']
            m='m%02d'%(len(carts)+1)
            assert d==0 and cart['LootTableSeed']
            carts.append(dict(id=m,dim=0,pos=cart['Pos'],table=cart['LootTable'],
                seed=str(cart['LootTableSeed']),entity=cart['UUID'].hex(),chunk=key))
            dx,dz,yaw=[(0,0,0),(0,1,180),(0,-1,0),(0,-1,0),(0,1,180),(0,-1,0)][len(carts)-1]
            pitch=90 if m=='m01' else 53
            feet=int(y)+int(m=='m01')
            fun(m,[f'execute in minecraft:overworld run tp @s {x+dx} {feet} {z+dz} {yaw} {pitch}',msg(m)])
    assert len(carts)==6
    write_json(A/'carts.json',carts)
    for e in items:
        x,y,z=e['pos']
        dim='minecraft:the_nether' if e['dim']==-1 else 'minecraft:overworld'
        lines=[f'execute in {dim} run tp @s {x+0.5} {y+1} {z+0.5} 0 90']
        if e['above2'] not in ('air','cave_air'):
            # In the isolated copy clear only the solid block at eye level, never a container.
            assert e['above2'] in {'oak_planks','polished_blackstone_bricks','stone_bricks','cracked_stone_bricks','mossy_stone_bricks'}
            at=f'{x} {y+2} {z}'
            lines.append(f"execute in {dim} if block {at} minecraft:{e['above2']} run setblock {at} minecraft:air")
        lines.append(msg(e['id']))
        fun(e['id'],lines)
    fun('portal_site',['execute in minecraft:overworld run tp @s 165.5 52 -320.5 0 0',msg('portal_site')])
    edits=[(165,51,-320,'crying_obsidian')]+[(x,54,-320,'air') for x in range(166,169)]
    lines=[]
    for x,y,z,old in edits:
        assert name(0,x,y,z)==old
        at=f'{x} {y} {z}'
        lines.append(f'execute in minecraft:overworld if block {at} minecraft:{old} run setblock {at} minecraft:obsidian')
    lines+=['execute in minecraft:overworld if block 167 51 -320 minecraft:air run setblock 167 51 -320 minecraft:fire',msg('portal_test')]
    fun('portal_test',lines)
print(lab,sha(pack),len(items),'chest blocks')
print([(e['id'],e['pos'],e['part']) for e in items])
