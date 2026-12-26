# -*- coding: utf-8 -*-
"""Read-only Minecraft Java 1.16.1 survey for seed 1764513580. Python 3.11+.
Run after Save and Quit. Defaults to the project's 'Survey' save and runs/survey.
Command-line options: --world PATH --out PATH --no-open. Uses no network or packages.
"""
import argparse
from collections import Counter
from datetime import datetime
from html import escape
import json
import os
from pathlib import Path
import struct
import sys
import zlib

PROJECT = Path(r"D:\1_MC_Spdrun")
DEFAULT_WORLD = PROJECT / "game/1.16.1/saves/Survey"
SEED = 1764513580
DATA_VERSION = 2567
# ID, label, dimension, x, z, half width in chunks
ZONES = [["spawn","出生点附近",0,176,-144,3],["village","平原村庄",0,272,-224,5],["portal","废弃传送门",0,160,-336,3],["fortress","下界要塞",-1,48,80,6],["bastion","猪灵堡垒",-1,-160,32,5],["stronghold","主世界要塞",0,-1340,692,7]]
DIM = {0: "主世界", -1: "下界"}
STATE = {"full":"完整", "partial":"未生成完", "unknown":"未发现区块", "error":"解析异常"}
NAMES = {
    "bed":"床（床尾）","chest":"箱子","barrel":"木桶","gold_block":"金块",
    "iron_block":"铁块","hay_block":"干草捆","obsidian":"黑曜石",
    "crying_obsidian":"哭泣的黑曜石","blaze_spawner":"烈焰人刷怪笼",
    "other_spawner":"其他或待确认刷怪笼","frame_empty":"空门框","frame_filled":"已填门框",
    "end_portal":"末地传送门方块","lava_source":"主世界熔岩源（Y≥45）"
}
LIMIT = 32*1024*1024

def unpack_bytes(raw, codec):
    if codec == 3:
        if len(raw)>LIMIT: raise ValueError("区块过大")
        return raw
    if codec not in (1,2): raise ValueError("压缩类型不支持")
    d=zlib.decompressobj(31 if codec==1 else 15)
    result=d.decompress(raw,LIMIT+1)
    if len(result)>LIMIT or not d.eof: raise ValueError("压缩流不完整或过大")
    return result

class Nbt:
    def __init__(self,buf):
        self.buf=memoryview(buf)
        self.i=0
    def take(self,size):
        if size<0 or self.i+size>len(self.buf): raise ValueError("NBT 长度异常")
        self.i+=size
        return self.buf[self.i-size:self.i]
    def num(self,fmt):
        return struct.unpack(">"+fmt,self.take(struct.calcsize(">"+fmt)))[0]
    def text(self):
        return self.take(self.num("H")).tobytes().decode("utf-8","replace")
    def count(self):
        n=self.num("i")
        if not 0<=n<=LIMIT: raise ValueError("NBT 数组长度异常")
        return n
    def read(self,kind,depth=0):
        if depth>100: raise ValueError("NBT 过深")
        if 1<=kind<=6: return self.num("bhiqfd"[kind-1])
        if kind==7: return self.take(self.count())
        if kind==8: return self.text()
        if kind==9:
            typ=self.num("B")
            n=self.count()
            if n>500000: raise ValueError("NBT 列表过长")
            return [self.read(typ,depth+1) for _ in range(n)]
        if kind==10:
            obj={}
            while (typ:=self.num("B")):
                key=self.text()
                obj[key]=self.read(typ,depth+1)
            return obj
        if kind==11: return self.take(self.count()*4)
        if kind==12:
            size=self.count()
            return self.take(size*8)
        raise ValueError("未知 NBT 类型")
    def root(self):
        if self.num("B")!=10: raise ValueError("NBT 根非对象")
        self.text()
        return self.read(10)

def level_info(world):
    if not (world/"level.dat").is_file():
        raise ValueError("找不到目标存档 "+str(world)+" 。请先保存并退出 Survey 世界。")
    with (world/'level.dat').open('rb') as f:
        level=Nbt(unpack_bytes(f.read(LIMIT),1)).root()["Data"]
    settings=level.get("WorldGenSettings",{})
    seed=settings.get("seed",level.get("RandomSeed"))
    version=level.get("DataVersion",level.get("Version",{}).get("Id"))
    if seed!=SEED: raise ValueError("世界种子不符，请选择创建时填写 1764513580 的 Survey。")
    if version!=DATA_VERSION: raise ValueError("只支持 Java 版 1.16.1（数据版本 2567）。")
    preset=settings.get("dimensions",{}).get("minecraft:overworld",{}).get("generator",{})
    if (not settings.get("generate_features",1) or
        preset.get("type","minecraft:noise")!="minecraft:noise" or
        preset.get("settings","minecraft:overworld")!="minecraft:overworld"):
        raise ValueError("需选默认地形并开启生成结构。")
    return {"seed":str(seed),"version":"1.16.1","spawn":[level.get("Spawn"+ax) for ax in "XYZ"]}

def chunk_at(world,dim,cx,cz):
    folder=(world if dim==0 else world/"DIM-1")/"region"
    reg=folder/f"r.{cx//32}.{cz//32}.mca"
    if not reg.exists(): return None
    with reg.open("rb") as f:
        f.seek(4*((cx%32)+32*(cz%32)))
        address=int.from_bytes(f.read(4),"big")
        if not address: return None
        offset,sectors=address>>8,address&255
        if offset<2 or not sectors: raise ValueError("无效区块地址")
        f.seek(offset*4096)
        size,codec=struct.unpack(">IB",f.read(5))
        if codec&128:
            if size!=1: raise ValueError("外部区块长度错误")
            with (folder/f"c.{cx}.{cz}.mcc").open("rb") as side:
                raw=side.read(LIMIT)
            codec &=127
        else:
            if not 1<size<=4096*sectors-4: raise ValueError("区块长度错误")
            raw=f.read(size-1)
            if len(raw)!=size-1: raise ValueError("区块不完整")
    obj=Nbt(unpack_bytes(raw,codec)).root()
    if obj.get("DataVersion")!=DATA_VERSION: raise ValueError("混合版本区块")
    lev=obj["Level"]
    if (lev["xPos"],lev["zPos"])!=(cx,cz): raise ValueError("区块地址与数据不符")
    return lev

def category(entry,dim):
    key=entry["Name"].removeprefix("minecraft:")
    props=entry.get("Properties",{})
    if key.endswith("_bed"):return "bed" if props.get("part")=="foot" else None
    if key=="end_portal_frame":return "frame_filled" if props.get("eye")=="true" else "frame_empty"
    if key=="spawner":return "other_spawner"
    if key=="lava" and dim==0 and props.get("level")=="0":return "lava_source"
    if key in ("chest","trapped_chest"):return "chest"
    if key in ("hay_block","gold_block","iron_block","obsidian","crying_obsidian","barrel","end_portal"):return key

def resources(lev,dim):
    tiles={(e.get("x"),e.get("y"),e.get("z")):e for e in lev.get("TileEntities",[])}
    hits=[]
    for sec in lev.get("Sections",[]):
        pal=sec.get("Palette",[])
        if not pal:
            if sec.get("BlockStates"):raise ValueError("缺少方块调色板")
            continue
        y0=sec["Y"]*16
        kinds={idx:k for idx,e in enumerate(pal) if (k:=category(e,dim)) and (k!="lava_source" or y0+15>=45)}
        if not kinds:continue
        # From 1.16 onward, indices cannot straddle a 64-bit word.
        bits=max(4,(len(pal)-1).bit_length())
        per=64//bits
        mask=(1<<bits)-1
        packed=sec.get("BlockStates")
        if not packed:
            if len(pal)!=1: raise ValueError("缺少方块索引")
            words=None
        else:
            if len(packed)!=((4096+per-1)//per)*8:raise ValueError("方块索引长度不符")
            words=struct.unpack(">"+str(len(packed)//8)+"Q",packed)
        for idx in range(4096):
            pid=(words[idx//per] >> ((idx%per)*bits)) & mask if words else 0
            if pid>=len(pal): raise ValueError("方块索引越界")
            kind=kinds.get(pid)
            if not kind:continue
            x=lev["xPos"]*16+(idx&15)
            y=y0+(idx>>8)
            z=lev["zPos"]*16+((idx>>4)&15)
            if kind=="lava_source" and y<45:continue
            tile=tiles.get((x,y,z),{})
            if kind=="other_spawner" and tile.get("SpawnData",{}).get("id","").removeprefix("minecraft:")=="blaze":
                kind="blaze_spawner"
            rec={"kind":kind, "pos":[x,y,z]}
            if kind in ("chest","barrel"):
                if tile.get("LootTable"):
                    rec["loot_table"]=tile["LootTable"]
                    rec["contents"]="pending"
                elif "Items" in tile:
                    rec["contents"]=[{"id":e.get("id"),"count":e.get("Count")} for e in tile["Items"]]
                else:rec["contents"]="unknown"
            hits.append(rec)
    return hits

def scan(world):
    out=level_info(world)
    out.update({"zones":[],"chunks":{},"generated_at":datetime.now().isoformat(timespec="seconds")})
    for key,label,dim,x,z,r in ZONES:
        cx,cz=x//16,z//16
        area={"key":key,"label":label,"dim":dim,"anchor_xz":[x,z],"width":r*2+1,"cells":[]}
        for vz in range(cz-r,cz+r+1):
            for vx in range(cx-r,cx+r+1):
                code=f"{dim}/{vx}/{vz}"
                area["cells"].append(code)
                if code in out["chunks"]:continue
                cell={"dim":dim,"cx":vx,"cz":vz,"hits":[]}
                try:
                    lev=chunk_at(world,dim,vx,vz)
                    if lev is None:cell["state"]="unknown"
                    elif lev.get("Status","").removeprefix("minecraft:")!="full":
                        cell["state"]="partial"
                        cell["status"]=lev.get("Status")
                    else:
                        cell["hits"]=resources(lev,dim)
                        cell["state"]="full"
                except (ValueError,KeyError,IndexError,TypeError,AttributeError,OSError,struct.error,zlib.error) as ex:
                    cell["state"]="error"
                    cell["reason"]=str(ex)[:160]
                out["chunks"][code]=cell
        out["zones"].append(area)
    return out



def html(out):
    cells=out["chunks"]
    summary=Counter(c["state"] for c in cells.values())
    partial=sum(summary[k] for k in ("error","unknown","partial"))
    count=sum(len(c["hits"]) for c in cells.values())
    allcounts=Counter(h["kind"] for c in cells.values() for h in c["hits"])
    def badges(counts):
        return "".join(f'<span class="chip">{NAMES[k]} <b>{v}</b></span>' for k,v in counts.most_common())
    page=['''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>MC · 区块勘测</title><style>
:root{font-family:"Segoe UI","Microsoft YaHei",sans-serif;color:#182e32;background:#f4f6f3;font-variant-numeric:tabular-nums}
body{max-width:1000px;margin:auto;padding:28px 18px}h1,h2,p{margin:0 0 10px}h1{font-size:clamp(24px,4vw,34px)}h2{font-size:21px}
p,small{line-height:1.65;color:#446266}.top,note{color:#00614e;font-weight:600}section{margin:20px 0;background:#fff;border:1px solid #dce5de;border-radius:14px;padding:clamp(14px,3vw,25px)}
.bar{display:flex;gap:12px;align-items:center;flex-wrap:wrap;font-size:14px}.key{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:5px}
.chip{display:inline-block;background:#e7f0ec;padding:4px 10px;color:#1b5143;border-radius:6px;margin:3px 6px 3px 0;font-size:14px}
.grid{display:grid;gap:2px;max-width:420px}.g{aspect-ratio:1;border:none;border-radius:3px;min-width:0;padding:0;font-size:clamp(10px,1.7vw,14px);cursor:pointer}
.g:hover,.g[aria-pressed=true]{outline:2px solid #182e32;outline-offset:0;z-index:1}
.unknown{background:#e6e9ec}.partial{background:#f5cc86}.full{background:#b5dbcd}.hit{background:#106654;color:#fff}.error{background:#ba3942;color:#fff}
.detail{white-space:pre-line;overflow-wrap:anywhere;font:14px/1.65 Consolas,"Microsoft YaHei",monospace}
.layout{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:24px;align-items:start;margin-top:14px}
table{width:100%;border-collapse:collapse;text-align:left;font-size:14px}td,th{padding:7px 4px;border-bottom:1px solid #e0e6e4;overflow-wrap:anywhere}
details{margin-top:14px}summary{color:#00634d;cursor:pointer}a{color:#185d51}nav{display:flex;gap:10px 18px;flex-wrap:wrap;margin-top:20px}
@media(max-width:620px){.layout{grid-template-columns:1fr}.grid{width:100%}}
</style><body>''']
    page.append('<p class="top">MC　/　Java 1.16.1　/　种子 1764513580</p>')
    page.append(f'<h1>勘测覆盖　{summary["full"]} / {len(cells)} 个区块</h1>')
    page.append(f'<p>存档出生点 X Y Z　{escape(str(out["spawn"]))}　·　{out["generated_at"]}</p>')
    page.append('<p>只统计计划范围内完整生成的区块。每格对应 16 × 16 格地面及其整列高度。上北下南，向右为 X 正方向，向下为 Z 正方向。点格子可查看实测坐标。</p>')
    page.append('<div class="bar">'+''.join(f'<span><i class="key {k}"></i>{v}</span>' for k,v in
        [('unknown','未知'),('partial','未完成'),('full','已核对'),('hit','有目标资源'),('error','解析异常')])+'</div>')
    page.append(f'<p>待核实 {partial} 区块，其中解析异常 {summary["error"]}。共记录 {count} 个目标方块，跨区域重复项已去重。</p>')
    page.append(badges(allcounts))
    page.append('<p>深绿色数字为目标方块数。床只计床尾，箱子按方块计，战利品表尚未结算的箱子保留未知。熔岩只列主世界 Y≥45 的源方块，需另行判断可达性。区域名和中心来自种子预测。</p>')
    page.append('<nav>'+''.join(f'<a href="#{a["key"]}">{a["label"]}</a>' for a in out['zones'])+'</nav>')
    for a in out['zones']:
        group=[cells[key] for key in a["cells"]]
        hits=[h for c in group for h in c['hits']]
        num=sum(c['state']=='full' for c in group)
        page.append(f'<section id="{a["key"]}"><h2>{a["label"]}　{num}/{len(group)}</h2>')
        page.append(f'<p>{DIM[a["dim"]]}　·　候选中心 X Z　{a["anchor_xz"]}</p>')
        page.append(badges(Counter(h['kind'] for h in hits)))
        page.append(f'<div class="layout"><div class="grid" style="grid-template-columns:repeat({a["width"]},1fr)">')
        for c in group:
            state=c['state']
            found=len(c['hits'])
            color='hit' if found else state
            heading=f'区块 {c["cx"]}, {c["cz"]} · {STATE[state]}'
            x,z=c["cx"]*16,c["cz"]*16
            detail=[heading,f'X {x}…{x+15}　Z {z}…{z+15}']
            if state=='error':detail.append(c["reason"])
            if state=='full' and not found:detail.append('未发现本次筛选的资源')
            for h in c['hits'][:16]:
                detail.append(NAMES[h["kind"]]+'　'+' '.join(map(str,h['pos'])))
            if found>16: detail.append(f'另有 {found-16} 个，见下方清单及 JSON')
            payload=escape('\n'.join(detail),quote=True)
            value= ('99+' if found>99 else str(found)) if found else {'unknown':'','partial':'·','error':'!','full':''}[state]
            page.append(f'<button type="button" class="g {color}" data-desc="{payload}" aria-label="{heading}，{found} 个目标" aria-pressed="false">{value}</button>')
        page.append('</div><div class="detail" aria-live="polite">选择区块查看实测的 X Y Z 坐标</div></div>')
        important=sorted(hits,key=lambda h:(h['kind']=='lava_source',h['kind'],h['pos']))
        page.append(f'<details><summary>展开资源坐标 · {len(hits)} 条</summary><table><tr><th>资源</th><th>X　Y　Z</th><th>物资状态</th></tr>')
        for h in important[:450]:
            status=''
            loot=h.get("contents")
            if loot=='pending':status='未结算'
            elif loot=='unknown':status='未知'
            elif isinstance(loot,list):
                status='、'.join(f'{it["id"]} × {it["count"]}' for it in loot) or '已记录为空'
            page.append(f'<tr><td>{NAMES[h["kind"]]}</td><td>{"　".join(map(str,h["pos"]))}</td><td>{escape(status)}</td></tr>')
        page.append('</table>')
        if len(important)>450:page.append('<p>页面展示前 450 条，完整数据见同目录下的 survey.json。</p>')
        page.append('</details></section>')
    page.append('''<script>
document.querySelectorAll("section").forEach(s=>{
 const display=s.querySelector(".detail");
 const cells=[...s.querySelectorAll("button.g")];
 function select(b){cells.forEach(c=>c.setAttribute("aria-pressed",String(b===c)));display.textContent=b.dataset.desc;}
 cells.forEach(c=>c.addEventListener("click",()=>select(c)));
 select(s.querySelector(".hit")||cells[(cells.length-1)/2]);
});
</script></body></html>''')
    return ''.join(page)

def run():
    ap=argparse.ArgumentParser(description="MC 1.16.1 已保存区块勘测。只读世界，生成独立报告。")
    ap.add_argument("--world",type=Path,default=DEFAULT_WORLD)
    ap.add_argument("--out",type=Path,default=PROJECT/"runs/survey")
    ap.add_argument("--no-open",action="store_true")
    args=ap.parse_args()
    world=args.world.resolve()
    base=args.out.resolve()
    if base==world or world in base.parents:raise ValueError("报告输出目录需要在游戏存档以外。")
    report=scan(world)
    page=html(report)
    destination=base/datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    destination.mkdir(exist_ok=False,parents=True)
    (destination/"survey.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
    view=destination/"survey.html"
    view.write_text(page,encoding="utf8")
    print("已生成",view)
    print("完整区块",sum(c["state"]=="full" for c in report["chunks"].values()),"/",len(report["chunks"]))
    if os.name=="nt" and not args.no_open:os.startfile(str(view))

if __name__=="__main__":
    try:run()
    except (OSError,TypeError,AttributeError,ValueError,KeyError,IndexError,struct.error,zlib.error) as err:
        print("未生成报告。",err)
        if len(sys.argv)==1 and sys.stdin.isatty():
            input("按回车关闭。")
        sys.exit(1)
