"""Extract the actual Items lists from sealed lab saves and tie them to source coordinates."""
from source import *
from collections import Counter,defaultdict
import os,shutil
from html import escape
from PIL import Image
assert fingerprints(W)==read_json(A/'primary-sha256.json')
labA,labB,labC=(A/('lab-'+s) for s in 'ABC')
dst=out/'evidence/chests'
dst.mkdir(parents=True,exist_ok=True)
assets=Path(os.environ['APPDATA'])/'.minecraft/assets'
lang_hash=read_json(assets/'indexes/1.16.json')['objects']['minecraft/lang/zh_cn.json']['hash']
lang=read_json(assets/'objects'/lang_hash[:2]/lang_hash)
def name_cn(s):
    tail=s.split(':')[-1]
    title=lang.get('item.minecraft.'+tail,lang.get('block.minecraft.'+tail,tail))
    if tail.startswith('music_disc_'):title+=' · '+tail[11:]
    return title
def ench(i):
    tag=i.get('tag',{})
    return '、'.join(lang.get('enchantment.minecraft.'+e['id'][10:],e['id'])+' '+str(e['lvl'])
                  for e in tag.get('StoredEnchantments',tag.get('Enchantments',[])))
def counts(items):
    c=Counter()
    for i in items:
        assert i['Count']>0 and 0<=i['Slot']<27
        c[i['id']]+=i['Count']
    return dict(c.most_common())
def cart_match(e,w):
    return next(t for t in chunk(*map(int,e['chunk'].split('/')),w)['Entities']
                if t['id']=='minecraft:chest_minecart' and t['UUID'].hex()==e['entity'])
cb=read_json(A/'targets.json')
mc=read_json(A/'carts.json')
assert len(cb)==38 and len(mc)==6
assert {(v['dim'],*v['pos']) for v in cb}=={(d,*h['pos']) for d,h in hits if h['kind']=='chest'}
assert cb[-2]['part']=='left' and cb[-1]['part']=='right' and cb[-1]['pos'][0]==cb[-2]['pos'][0]+1 and cb[-1]['pos'][1:]==cb[-2]['pos'][1:]
assert all(v['part']=='single' for v in cb[:-2])
raw=[];totals=defaultdict(Counter)
for n,e in enumerate(cb+mc,1):
    w=labA if n<=20 else labB if n<=38 else labC
    d=e['dim']
    loc=e['pos']
    if n<=38:
        a=tile(d,*loc)
        b=tile(d,*loc,w)
        assert a['id']==b['id']=='minecraft:chest' and name(d,*loc,w)=='chest'
        assert blk(d,*loc,w)['Properties']['type']==e['part']
    else:
        a,b=cart_match(e,W),cart_match(e,w)
        assert a['Pos']==b['Pos']==loc
    assert a.get('LootTable')==e['table'] and str(a.get('LootTableSeed'))==e['seed'] and not a.get('Items')
    assert 'LootTable' not in b and b['Items']
    assert len({i['Slot'] for i in b['Items']})==len(b['Items'])
    uid='c37' if n==38 else e['id']
    img=A/'chests'/(uid+'.png')
    with Image.open(img) as im:
        assert im.size==(704,884 if uid=='c37' else 668)
        im.verify()
    shutil.copyfile(img,dst/img.name)
    cnt=counts(b['Items'])
    totals[e['table']].update(cnt)
    if n<=38:
        # Also compare the full read with the supplied parser's simplified view.
        simple=next(h for h in R['resources'](chunk(d,loc[0]//16,loc[2]//16,w),d) if h['pos']==loc)
        assert simple['contents']==[dict(id=t['id'],count=t['Count']) for t in b['Items']]
    rec=dict(record=e['id'],container=uid,kind='chest' if n<=38 else 'chest_minecart',
             dimension=d,pos=loc,part=e.get('part'),source_state='pending',source_table=e['table'],
             source_loot_seed=e['seed'],lab=w.name,proof='evidence/chests/'+img.name,
             items=sorted(b['Items'],key=lambda i:i['Slot']),totals=cnt)
    if n>38:rec['matched_by']='entity_uuid_and_position'
    raw.append(rec)
groups=defaultdict(list)
for record in raw:groups[record['container']].append(record)
assert len(groups)==43 and len(list(dst.glob('*.png')))==43
print('containers',len(groups),'slot stacks',sum(len(e['items']) for e in raw))
for k,v in totals.items():print(k,dict(v))
allitems=set(i for e in raw for i in e['totals'])
write_json(out/'loot.json',dict(source='Survey',save_state='pending',version='1.16.1',
    container_count=len(groups),chest_blocks=len(cb),chest_inventories=37,cart_inventories=6,
    copies={w.name:str(w) for w in (labA,labB,labC)},names={i:name_cn(i) for i in sorted(allitems)},
    totals_by_loot_table=totals,records=raw))
labels={'village/village_plains_house':'平原村屋','ruined_portal':'废弃传送门','simple_dungeon':'地牢',
        'stronghold_corridor':'要塞走廊','stronghold_library':'要塞图书馆','igloo_chest':'雪屋',
        'nether_bridge':'下界要塞','bastion_treasure':'堡垒宝藏箱','bastion_other':'堡垒其他箱','abandoned_mineshaft':'矿井运输矿车'}
rows=[]
for uid,g in groups.items():
    e=g[0]
    category=labels[e['source_table'].split(':chests/')[-1]]
    area='下界' if e['dimension']==-1 else '主世界'
    tag='双箱' if len(g)==2 else ('矿车' if uid[0]=='m' else '单箱')
    pos='<br>'.join(' '.join(f'{v:g}' for v in a['pos']) for a in g)
    items=[i for a in g for i in a['items']]
    total=counts(items)
    badges=''.join('<span title="'+escape(id)+'">'+escape(name_cn(id))+' <b>×'+str(n)+'</b></span>' for id,n in total.items())
    extra='；'.join(name_cn(i['id'])+'（'+ench(i)+'）' for i in items if ench(i)).replace('；',' / ')
    rows.append(f'''<tr id="{uid}" data-group="{category}" data-ids="{' '.join(total)}">
    <td><a href="{e['proof']}" target="_blank" rel="noopener">{uid.upper()} ↗</a><small>{e['lab']} · {tag}</small></td>
    <td>{category}<small>{area}</small></td><td><code>{pos}</code></td>
    <td>{badges}<small>{escape(extra)}</small></td></tr>''')
template=(Path(__file__).with_name('loot-template.html')).read_text(encoding='utf-8')
(out/'loot.html').write_text(template.replace('<!--ROWS-->','\n'.join(rows)),encoding='utf-8')
