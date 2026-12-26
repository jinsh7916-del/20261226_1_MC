"""Stable paths for the 2026-12-23 survey and read-only single-block NBT checks."""
from pathlib import Path
import json, runpy, hashlib, functools
ROOT = Path(__file__).resolve().parents[2]
W = ROOT/'game/1.16.1/saves/Survey'
A = ROOT/'runs/survey-work/20261223-1639'
out = ROOT/'runs/survey/20261223-164854-468453'
lab = W.with_name('Survey-Lab-20261223')
R = runpy.run_path(str(ROOT/'TABLE/MC-Survey-Report.py'))
def read_json(p):return json.loads(p.read_text(encoding='utf-8'))
def write_json(p,d):p.write_text(json.dumps(d,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def nbt(p):return R['Nbt'](R['unpack_bytes'](p.read_bytes(),1)).root()
def fingerprints(w):
    return {str(p.relative_to(w).as_posix()):sha(p) for p in w.rglob('*') if p.is_file() and
            (p.name in ('level.dat','chunks.dat','scoreboard.dat') or p.suffix in ('.mca','.zip'))}
r = read_json(out/'survey.json')
hits=[(c['dim'],h) for c in r['chunks'].values() for h in c['hits']]
@functools.lru_cache(maxsize=160)
def chunk(d,x,z,world=W):return R['chunk_at'](world,d,x,z)
def blk(d,x,y,z,world=W):
    lev=chunk(d,x//16,z//16,world)
    assert lev['Status'].split(':')[-1]=='full'
    sec=next((e for e in lev['Sections'] if e['Y']==y//16 and e.get('Palette')),None)
    if sec is None:return {"Name":"minecraft:air"}
    p=sec["Palette"]
    if len(p)==1:return p[0]
    bits=max(4,(len(p)-1).bit_length())
    per=64//bits
    idx=(y%16)*256+(z%16)*16+(x%16)
    t=int.from_bytes(sec["BlockStates"][8*(idx//per):8*(idx//per+1)],"big")
    return p[(t>>(bits*(idx%per)))&((1<<bits)-1)]
def name(d,x,y,z,world=W):return blk(d,x,y,z,world)['Name'].removeprefix('minecraft:')
def tile(d,x,y,z,world=W):
    return next((e for e in chunk(d,x//16,z//16,world)['TileEntities']
                 if (e['x'],e['y'],e['z'])==(x,y,z)),{})
