"""Read-only check of the historical delivery. Run without -O."""
from source import *
from html.parser import HTMLParser
from collections import Counter
from urllib.parse import unquote, urlsplit
import re, zipfile
if not __debug__:raise SystemExit('Run without -O')
audit=read_json(out/'audit.json')
proof=read_json(out/'verification.json')
loot=read_json(out/'loot.json')
ev=out/'evidence'
browser=read_json(ev/'browser.json')
assert not browser['pageErrors'] and browser['buttonsChecked']==734
assert [s['kind'] for s in browser['samples']]==['bed','blaze_spawner','frame_empty']
assert browser['loot']['images']==43
assert fingerprints(W)==read_json(ev/'primary-sha256.json')
assert R['level_info'](W)['seed']==r['seed']=='1764513580'
assert R['scan'](W)['chunks']==r['chunks']
assert audit['states']=={'full':718} and audit['full_by_dimension']=={'0':428,'-1':290}
assert Counter(h['kind'] for d,h in hits)==audit['resources'] and len(hits)==822
assert all(not any(f.values()) for f in proof['forced_chunks'].values())
assert proof['end_gate']['needed']==12 and len(proof['portal_test']['nether_portal'])==9
assert len(proof['spawners'])==15
assert len(loot['records'])==44 and len({e['container'] for e in loot['records']})==43
assert sum(len(e['items']) for e in loot['records'])==580
for e in loot['records']:
    w=Path(loot['copies'][e['lab']])
    assert w.resolve().parent==A.resolve() and (out/e['proof']).is_file()
    x,y,z=e['pos']
    if e['kind']=='chest':
        obj=tile(e['dimension'],x,y,z,w)
        assert str(tile(e['dimension'],x,y,z)['LootTableSeed'])==e['source_loot_seed']
    else:
        obj=next(v for v in chunk(0,int(x//16),int(z//16),w)['Entities']
                 if v['id']=='minecraft:chest_minecart' and v['Pos']==e['pos'])
    assert sorted(obj['Items'],key=lambda i:i['Slot'])==e['items']
    totals=Counter()
    for i in e['items']:totals[i['id']]+=i['Count']
    assert totals==e['totals']
class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links=[]
        self.ids=set()
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if 'href' in a:self.links.append(a['href'])
        if 'id' in a:self.ids.add(a['id'])
pages={}
for page in (out/'survey.html',out/'loot.html'):
    p=Links()
    p.feed(page.read_text(encoding='utf8'))
    pages[page.resolve()]=p
links=[(page,s) for page,p in pages.items() for s in p.links]
for md in (out/'summary.md',ROOT/'tools/survey/README.md'):
    links.extend((md,s) for s in re.findall(r'\]\(([^)]+)\)',md.read_text(encoding='utf8')))
for page,s in links:
    ref=urlsplit(s)
    f=(page.parent/unquote(ref.path)).resolve() if ref.path else page
    assert f.is_relative_to(ROOT) and f.is_file(), (page,s)
    if ref.fragment:assert ref.fragment in pages[f].ids,(page,s)
assert (ROOT/'tools/survey/accept.ps1').read_text(encoding='utf-8-sig').strip()==re.findall(
    r'\x60{3}powershell\n(.*?)\n\x60{3}',(ROOT/'TABLE/MC-Survey-Codex.md').read_text(encoding='utf-8'),re.S)[-1].strip()
print('PASS | 718 chunks | 822 records | 43 inventories | 580 slots |',len(links),'local links | primary hashes match')
