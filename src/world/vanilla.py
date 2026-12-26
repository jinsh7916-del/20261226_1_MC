"""Read version and loot data directly from the installed client without launching it."""

import json
from pathlib import Path
from zipfile import ZipFile


def inspect_jar(jar: Path, rule: dict) -> int:
    with ZipFile(jar) as archive:
        meta = json.loads(archive.read("version.json"))
        if meta["id"] != rule["version"]:
            raise ValueError("客户端内部的版本号与目标版本不同")
        pools = json.loads(archive.read(rule["asset"]))["pools"]
    if len(pools) != 1 or pools[0]["rolls"] != 1:
        raise ValueError("交易池结构改变，需要复核")
    entries = pools[0]["entries"]
    item, = (entry for entry in entries if entry.get("name") == rule["item"])
    amount, = (f["count"] for f in item["functions"] if f["function"] == "minecraft:set_count")
    observed = (item.get("weight", 1), sum(e.get("weight", 1) for e in entries),
                amount["min"], amount["max"])
    expected = (rule["weight"], rule["total_weight"], rule["min_count"], rule["max_count"])
    if observed != expected or amount.get("type", "minecraft:uniform") != "minecraft:uniform":
        raise ValueError("交易参数与参考表不一致，需要复核")
    return int(meta["world_version"])


def options_version(game: Path) -> int | None:
    options = game / "options.txt"
    if not options.is_file():
        return None
    with options.open("r", encoding="utf-8-sig", errors="replace") as stream:
        for line in stream:
            if line.startswith("version:"):
                return int(line.split(":", 1)[1])
    return None
