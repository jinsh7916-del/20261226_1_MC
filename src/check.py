"""Offline preflight for an official Java Edition installation. No account access."""

import json
import os
from pathlib import Path
import sys
import tomllib
from zipfile import BadZipFile

from planner.barter import chance
from world.vanilla import inspect_jar, options_version


def check(root: Path, launcher: Path) -> int:
    config = tomllib.loads((root / "config/project.toml").read_text(encoding="utf-8"))
    game = root / config["game"]["directory"]
    target = config["game"]["version"]
    rule = json.loads((root / "knowledge/piglin.json").read_text(encoding="utf-8"))
    if target != rule["version"]:
        raise ValueError("项目版本与知识库版本不一致")
    print(f"项目目录    {root}")
    print(f"安装配置    {config['game']['profile']}    版本    release {target}")
    print(f"游戏目录    {game}")
    print(f"Python      {sys.version.split()[0]}")
    print()
    print("离线规划样例 · 还差两颗末影珍珠（按参考数据，假设交易独立且完成）")
    for n in (10, 28):
        print(f"  {n} 个金锭    补齐概率 {chance(n, 2, rule):.2%}")
    print()
    jar = launcher / "versions" / target / f"{target}.jar"
    if not jar.is_file():
        print(f"[待准备] 在官方启动器默认位置未找到 {target} 客户端。")
        print(f"  {jar}")
        print("  请参照 START.html 建立安装配置并启动一次。使用其他启动器时此项不适用。")
        return 1
    data_version = inspect_jar(jar, rule)
    print(f"[通过] 已核对 {target} 客户端内部版本及原版猪灵交易表。")
    value = options_version(game)
    if value is None:
        print("[待确认] 独立目录尚未发现带版本的 options.txt。")
        print("  核对游戏目录，进入主菜单后打开选项，点完成并正常退出，再检查。")
        return 1
    if value != data_version:
        print(f"[请核对] 目录选项版本 {value} 与客户端数据版本 {data_version} 不一致。")
        print("  请在启动器里核对版本及游戏目录。请勿用旧版本打开新版本存档。")
        return 1
    print(f"[通过] 独立目录的选项版本与客户端数据版本一致（{value}）。")
    print("检查范围为安装文件与目录标记。模组、游戏控制和录制仍需实机验证。")
    return 0


if __name__ == "__main__":
    try:
        base = Path(__file__).resolve().parents[1]
        appdata = Path(os.environ.get("APPDATA", Path.home() / "AppData/Roaming"))
        sys.exit(check(base, appdata / ".minecraft"))
    except (OSError, BadZipFile, KeyError, IndexError, TypeError, ValueError) as exc:
        print(f"[请核对] 无法核验文件。{exc}")
        sys.exit(2)
