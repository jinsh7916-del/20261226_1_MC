$ErrorActionPreference = 'Stop'
$Root = 'D:\1_MC_Spdrun'
$SaveName = 'Survey'
Set-Location -LiteralPath $Root
@'
import json, re, subprocess, sys, zipfile
from collections import Counter
from pathlib import Path

root = Path.cwd()
table = root / "TABLE"
world = root / "game" / "1.16.1" / "saves" / sys.argv[1]
out = root / "runs" / "survey"
pack = table / "MC-Survey-1764513580.zip"
reader = table / "MC-Survey-Report.py"

def require(ok, why):
    if not ok:
        raise SystemExit(why)

require((world / "level.dat").is_file(), "Missing level.dat")
require(not out.resolve().is_relative_to(world.resolve()), "Unsafe output")
targets = set()
with zipfile.ZipFile(pack) as z:
    require(z.testzip() is None, "Damaged pack")
    for i in range(1, 19):
        path = f"data/mcsurvey/functions/claim/b{i:02}.mcfunction"
        text = z.read(path).decode("utf-8")
        matches = re.findall(r"in minecraft:(overworld|the_nether) [^\n]*?run forceload add (-?\d+) (-?\d+) (-?\d+) (-?\d+)", text)
        require(len(matches) == 1, f"Check pack batch {i}")
        name, *coords = matches[0]
        dim = 0 if name == "overworld" else -1
        x, z0, u, v = map(int, coords)
        area = {(dim,cx,cz) for cx in range(x//16,u//16+1)
                            for cz in range(z0//16,v//16+1)}
        require(0 < len(area) <= 64, "Unexpected batch size")
        targets.update(area)
require(Counter(t[0] for t in targets) == {0:428, -1:290}, "Unexpected plan")

out.mkdir(parents=True, exist_ok=True)
before = set(out.glob("*/survey.json"))
subprocess.run([sys.executable, "-B", "-X", "utf8", str(reader),
                "--world", str(world), "--out", str(out), "--no-open"], check=True)
fresh = set(out.glob("*/survey.json")) - before
require(len(fresh) == 1, "Check output folders for concurrent runs")
file = fresh.pop()
print("REPORT", file.parent)
data = json.loads(file.read_text(encoding="utf-8"))
require(str(data["seed"]) == "1764513580" and data["version"] == "1.16.1", "Wrong world")
require(file.with_suffix(".html").stat().st_size > 0, "Empty HTML")
cells = data["chunks"]
expect = {f"{d}/{x}/{z}" for d,x,z in targets}
require(set(cells) == expect, "Report grid differs from datapack targets")
zones = data["zones"]
require(len(zones) == 6 and {k for area in zones for k in area["cells"]} == expect,
        "Unexpected survey zones")
issues, resources, seen = [], Counter(), set()
for key, c in cells.items():
    d,x,z = map(int,key.split("/"))
    require((d,x,z) == (c["dim"],c["cx"],c["cz"]), "Cell mismatch: " + key)
    if c["state"] != "full":
        issues.append({"chunk":key, "state":c["state"],
                       "detail":c.get("reason",c.get("status",""))})
        continue
    for hit in c["hits"]:
        a,b,e = hit["pos"]
        require(a//16 == x and e//16 == z and 0 <= b < 256, "Invalid hit: "+key)
        marker = (d,a,b,e,hit["kind"])
        if marker not in seen:
            seen.add(marker)
            resources[hit["kind"]] += 1
stats = {"states":dict(Counter(c["state"] for c in cells.values())),
         "full_by_dimension":{str(d):sum(c["dim"]==d and c["state"]=="full"
                                      for c in cells.values()) for d in (0,-1)},
         "resources":dict(resources), "incomplete":issues}
(file.parent/"audit.json").write_text(json.dumps(stats,ensure_ascii=False,indent=2),encoding="utf-8")
print(stats["states"], stats["full_by_dimension"], stats["resources"])
sys.exit(2 if issues else 0)
'@ | python.exe -B -X utf8 - $SaveName
$AuditExit = $LASTEXITCODE
Write-Output "Audit exit = $AuditExit"
