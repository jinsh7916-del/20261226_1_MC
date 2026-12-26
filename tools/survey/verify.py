"""Cross-check the sealed primary save and the independent lab copies, without modifying them."""
from source import *
import re, struct, shutil, zipfile
from collections import Counter
ev=out/'evidence'
ev.mkdir(exist_ok=True)
for item in ('created.json','primary-sha256.json','settings.png','seed.png','menu.png','check.png','release.png','saved.png','portal_lit.png'):
    shutil.copyfile(A/item,ev/item)
baseline=read_json(A/'primary-sha256.json')
assert fingerprints(W)==baseline
assert R['level_info'](W)['spawn']==r['spawn']==[176,68,-144]
primary=nbt(W/'level.dat')['Data']
assert primary['LevelName']=='Survey' and primary['GameType']==primary['Player']['playerGameType']==primary['allowCommands']==1
assert primary['WasModded']==0 and primary['DataVersion']==2567
assert primary['WorldGenSettings']==read_json(A/'created.json')['WorldGenSettings']
pack='MC-Survey-1764513580.zip'
assert sha(ROOT/'TABLE'/pack)==sha(W/'datapacks'/pack)=='dc2fc93b9248f3e6d1adb215e8dc9edb02d2ef7a0ddd78cccd90735584562f1e'
assert sha(ROOT/'TABLE/MC-Survey-Report.py')=='fa230461861f373195b58ef6f14d0cb2d67ee89a358357504f21b03d07a14f82'
assert primary['DataPacks']['Enabled']==['vanilla','file/'+pack]
assert not primary.get('ScheduledEvents')
scores={e['Name']:e['Score'] for e in nbt(W/'data/scoreboard.dat')['data']['PlayerScores'] if e['Objective']=='msv161'}
assert scores['#step']==scores['#held']==0 and scores['#released']==1
log=(ev/'sessions.log').read_text(encoding='utf-8')
batch=[int(n) for n in re.findall(r'\[勘测\] (\d+)/18 ',log)]
assert batch==list(range(1,19))
assert log.index('Seed: [1764513580]')<log.index('There are 2 data packs enabled')<log.index('[勘测] 开始')<log.index('[勘测] 加载批次已完成')
for dim in ('overworld','the_nether'):
    assert log.index('No force loaded chunks were found in minecraft:'+dim)>log.index('加载批次已完成')
forced={}
for p in (W,A/'lab-A',A/'lab-B',A/'lab-C'):
    assert R['level_info'](p)==R['level_info'](W)
    forced[p.name]={}
    for d,f in ((0,p),(-1,p/'DIM-1')):
        forced[p.name][str(d)]=len(nbt(f/'data/chunks.dat')['data']['Forced'])//8
        assert not nbt(f/'data/chunks.dat')['data']['Forced']
    if p!=W:
        assert nbt(p/'level.dat')['Data']['LevelName']==lab.name
        with zipfile.ZipFile(p/'datapacks/SurveyLab-20261223.zip') as z:
            assert z.testzip() is None
            assert not any(b'forceload' in z.read(i) for i in z.namelist())
report=read_json(out/'audit.json')
assert report['states']=={'full':718} and not report['incomplete']
if not (ev/'audit-original.json').exists():shutil.copyfile(out/'audit.json',ev/'audit-original.json')
layers=Counter()
for k,c in r['chunks'].items():
    lev=chunk(*map(int,k.split('/')))
    assert lev['Status'].split(':')[-1]=='full' and R['resources'](lev,c['dim'])==c['hits']
    layers[c['dim']]+=1
assert layers=={0:428,-1:290}
assert len(hits)==len({(d,*e['pos'],e['kind']) for d,e in hits})==822
areas={}
for a in r['zones']:
    data=[e for k in a['cells'] for e in r['chunks'][k]['hits']]
    areas[a['key']]=dict(label=a['label'],cells=len(a['cells']),resources=Counter(e['kind'] for e in data))
check={'primary':str(W),'player_pos':primary['Player']['Pos'],'time':primary['Time'],'enabled':primary['DataPacks']['Enabled'],
       'original_files_rechecked':len(baseline),'forced_chunks':forced,'scheduled_events':[],'scoreboard':scores,
       'batches':batch,'zones':areas,'structures':{},'beds':[],'spawners':[],'entities':{}}
def bounds(piece):return list(struct.unpack('>6i',piece['BB']))
def inside(pos,box):return all(box[i]<=pos[i]<=box[i+3] for i in range(3))
for d,x,z,key in [(0,17,-14,'village'),(0,10,-21,'ruined_portal'),(-1,3,5,'fortress'),(-1,-10,2,'bastion_remnant'),(0,-84,43,'stronghold'),(0,-84,46,'igloo')]:
    st=chunk(d,x,z)['Structures']['Starts'][key]
    assert st['id']=='minecraft:'+key
    part=st['Children'][0]
    rec=dict(start=[d,x,z],bounds=bounds(st),pieces=len(st['Children']))
    if key in ('village','bastion_remnant'):rec['first_piece']=part['pool_element']['location']
    if key=='ruined_portal':rec.update(template=part['Template'],placement=part['VerticalPlacement'])
    if key=='stronghold':
        rooms=[bounds(p) for p in st['Children'] if p['id']=='minecraft:shpr']
        assert len(rooms)==1
        rec['portal_room']=rooms[0]
    if key=='fortress':rec['blaze_rooms']=[bounds(p) for p in st['Children'] if p['id']=='minecraft:nemt']
    check['structures'][key]=rec
facing={'east':(1,0),'west':(-1,0),'south':(0,1),'north':(0,-1)}
frames=[]
for d,h in hits:
    x,y,z=h['pos']
    b=blk(d,x,y,z)
    assert R['category'](b,d)==('other_spawner' if h['kind']=='blaze_spawner' else h['kind'])
    if h['kind']=='bed':
        prop=b['Properties']
        dx,dz=facing[prop['facing']]
        head=[x+dx,y,z+dz]
        alt=blk(d,*head)
        assert prop['part']=='foot' and alt['Name']==b['Name'] and alt['Properties']['part']=='head' and alt['Properties']['facing']==prop['facing']
        check['beds'].append(dict(foot=h['pos'],head=head,block=b['Name'],facing=prop['facing']))
    if h['kind'].endswith('_spawner'):
        t=tile(d,x,y,z)
        assert t['id']=='minecraft:mob_spawner'
        mob=t['SpawnData']['id']
        if mob=='minecraft:blaze':
            assert h['kind']=='blaze_spawner' and sum(inside(h['pos'],bb) for bb in check['structures']['fortress']['blaze_rooms'])==1
        check['spawners'].append(dict(dim=d,pos=h['pos'],mob=mob,potentials=t['SpawnPotentials'],requiredPlayerRange=t['RequiredPlayerRange']))
    if h['kind'].startswith('frame_'):
        dx,dz=facing[b['Properties']['facing']]
        assert inside(h['pos'],rooms[0])
        frames.append(dict(pos=h['pos'],facing=b['Properties']['facing'],eye=b['Properties']['eye']=='true'))
assert len(frames)==12
cx,cy,cz=(sum(e['pos'][i] for e in frames)//12 for i in range(3))
assert {tuple(e['pos']) for e in frames}=={(cx+dx,cy,cz+dz) for dx in range(-2,3) for dz in range(-2,3) if abs(dx)+abs(dz) in (2,3) and max(abs(dx),abs(dz))==2}
for f in frames:
    x,y,z=f['pos']
    dx,dz=facing[f['facing']]
    assert abs(x+dx-cx)<=1 and abs(z+dz-cz)<=1
assert not any(f['eye'] for f in frames) and not any(h['kind']=='end_portal' for d,h in hits)
check['end_gate']=dict(center=[cx,cy,cz],frames=frames,filled=0,needed=12,portal_blocks=0)
for a in r['zones']:
    snapshot=[]
    for k in a['cells']:
        for ent in chunk(*map(int,k.split('/')))['Entities']:
            if ent['id'] not in ('minecraft:piglin','minecraft:iron_golem','minecraft:villager','minecraft:chest_minecart'):continue
            v=dict(id=ent['id'],pos=ent['Pos'])
            if ent['id']=='minecraft:piglin':
                v.update(can_pick_up=bool(ent.get('CanPickUpLoot')),baby_flag=ent.get('IsBaby'),persistent=bool(ent.get('PersistenceRequired')))
            if ent.get('LootTable'):v['pending_table']=ent['LootTable']
            snapshot.append(v)
    check['entities'][a['key']]=snapshot
def coords(kind,zone):
    return [e['pos'] for a in r['zones'] if a['key']==zone for k in a['cells'] for e in r['chunks'][k]['hits'] if e['kind']==kind]
portal=check['structures']['ruined_portal']['bounds']
counts={k:sum(inside(p,portal) for p in coords(k,'portal')) for k in ('obsidian','crying_obsidian','chest','gold_block','lava_source')}
assert counts=={'obsidian':13,'crying_obsidian':4,'chest':1,'gold_block':3,'lava_source':20}
edits=[]
for p in [(165,51,-320)]+[(x,54,-320) for x in range(166,169)]:
    before=name(0,*p)
    after=name(0,*p,A/'lab-B')
    assert before==('crying_obsidian' if p[1]==51 else 'air') and after=='obsidian'
    edits.append(dict(pos=p,before=before,after=after))
lit=[]
for x in range(166,169):
    for y in range(51,54):
        assert name(0,x,y,-320)=='air' and name(0,x,y,-320,A/'lab-B')=='nether_portal'
        lit.append([x,y,-320])
check['portal_test']=dict(inside_structure=counts,source='lab-B',frame_changes=edits,ignition='setblock 167 51 -320 minecraft:fire',nether_portal=lit)
check['source_columns']=[]
for x,y,z in [(191,51,-122),(165,51,-321),(207,57,-285),(163,57,-306)]:
    check['source_columns'].append(dict(pos=[x,y,z],blocks_to_y80=[name(0,x,i,z) for i in range(y,81)]))
report.update(targets=718,full_percent=100,unique_hits=len(hits),coverage={'0':{'expected':428,'full':428,'percent':100},'-1':{'expected':290,'full':290,'percent':100}},
    data_version=2567,batches=len(batch),incomplete_count=0,forced_after_exit=forced['Survey'],zones=areas,unsettled_chest_blocks=38)
write_json(out/'audit.json',report)
write_json(out/'verification.json',check)
print('Verified primary and copies',counts,check['end_gate']['center'],len(check['beds']),Counter(e['mob'] for e in check['spawners']))
print('active settings unchanged',sha(W.parents[1]/'options.txt')=='d3f8fdcc33d89f39fc9d5de74ef65c97241c1d54cd9df8d9fada5b9047f7d635')
