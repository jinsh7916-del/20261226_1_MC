"""Keep the source output and make long cells readable, including the portal room."""
from source import *
from html import escape
import re
mob_names={'minecraft:blaze':'烈焰人','minecraft:magma_cube':'岩浆怪','minecraft:cave_spider':'洞穴蜘蛛',
           'minecraft:silverfish':'蠹虫','minecraft:zombie':'僵尸','minecraft:skeleton':'骷髅'}
spawners={(m['dim'],*m['pos']):mob_names[m['mob']] for m in read_json(out/'verification.json')['spawners']}
chests={(e['dimension'],*e['pos']):e['container'] for e in read_json(out/'loot.json')['records'] if e['kind']=='chest'}
folder=out/'evidence'
folder.mkdir(exist_ok=True)
base=folder/'survey-original.html'
if not base.exists():base.write_bytes((out/'survey.html').read_bytes())
doc=base.read_text(encoding='utf8')
order=['frame_empty','frame_filled','end_portal','blaze_spawner','other_spawner','chest','bed','barrel','gold_block','iron_block','hay_block','crying_obsidian','obsidian','lava_source']
sequence=iter((k,r['chunks'][k]) for zone in r['zones'] for k in zone['cells'])
def button(m):
    key,c=next(sequence)
    original=m[1]
    assert c['state']=='full' and original.startswith('区块 %s, %s · 完整'%(c['cx'],c['cz']))
    lines=original.splitlines()[:2]
    if not c['hits']:lines.append('未发现本次筛选的资源')
    links=[]
    for hit in sorted(c['hits'],key=lambda h:order.index(h['kind'])):
        at=(c['dim'],*hit['pos'])
        title=R['NAMES'][hit['kind']]
        if at in spawners:title=spawners[at]+'刷怪笼'
        if at in chests:
            title+=' '+chests[at].upper()
            links.append(chests[at])
        lines.append(title+'　'+' '.join(map(str,hit['pos'])))
    return 'data-desc="'+escape('\n'.join(lines),quote=True)+'" data-chunk="'+key+'" data-boxes="'+','.join(dict.fromkeys(links))+'"'
doc,n=re.subn(r'data-desc="([^"]*)"',button,doc)
assert n==sum(len(a['cells']) for a in r['zones']) and next(sequence,None) is None
doc=doc.replace('其他或待确认刷怪笼','非烈焰人刷怪笼')
doc=doc.replace('select(s.querySelector(".hit")||cells[(cells.length-1)/2]);','''
 const featured={spawn:'0/11/-8',village:'0/15/-14',portal:'0/10/-21',fortress:'-1/2/4',bastion:'-1/-12/0',stronghold:'0/-83/45'};
 select(cells.find(b=>b.dataset.chunk===featured[s.id])||s.querySelector(".hit"));
''')
doc=doc.replace('</style>', '''
.detail{max-height:410px;overflow:auto;scrollbar-gutter:stable;padding:8px 12px;background:#f5f8f6;border-radius:6px}
.proof{margin:14px 0;padding:12px 16px;border-left:4px solid #167362;background:#fff}
button.g:focus-visible{outline:3px solid #ae622e}
</style>''').replace('display.textContent=b.dataset.desc;', '''
 display.textContent=b.dataset.desc;
 if(b.dataset.boxes){
  const choices=document.createElement('div');
  for (const ref of b.dataset.boxes.split(',')){
   const link=document.createElement('a');
   link.href='loot.html#'+ref;
   link.innerText='副本开箱 '+ref.toUpperCase()+' ↗';
   link.style.marginRight="1em";
   choices.append(link);
  }
  display.prepend(choices);
 }
 display.scrollTop=0;
''')
doc=doc.replace('<nav>','''<p class="proof">原档 Survey 保留 38 个未结算箱块。<a href="loot.html">查看独立副本的 37 个容器及开箱截图</a>。区块详情可滚动，末地门框与刷怪笼优先显示。各窗口有重叠，区域计数不能直接相加。</p><nav>''')
(out/'survey.html').write_text(doc,encoding='utf8')
print(n,'zone cells')
