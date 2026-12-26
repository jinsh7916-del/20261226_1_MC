"""Pinned, project-local Fabric development build. Python 3.11+ / JDK 11 / Win64."""
from pathlib import Path
import argparse
import concurrent.futures
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src/fabric-client"
CACHE = ROOT / "cache/r3"
DEPS = CACHE / "deps"
NATIVES = CACHE / "natives"
MC = Path(os.environ.get("R3_MINECRAFT", Path(os.environ.get("APPDATA", "")) / ".minecraft"))
JDK = os.environ.get("R3_JDK")
LOCK = Path(__file__).with_name("deps.lock.json")
CLIENT = MC / "versions/1.16.1/1.16.1.jar"
NAMED = CACHE / "minecraft-1.16.1-yarn21.jar"
REMAPPER = DEPS / "tiny-remapper-0.10.4-fat.jar"
MOD = CACHE / "r3-client-dev.jar"


def tool(name):
    p = str(Path(JDK) / "bin" / (name + ".exe")) if JDK else shutil.which(name)
    if not p:
        raise RuntimeError("Set R3_JDK to JDK 11")
    return p


def sha(p, alg="sha256"):
    with p.open("rb") as f:
        return hashlib.file_digest(f, alg).hexdigest()


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def fetch(pair):
    name, spec = pair
    p = DEPS / name
    if not p.exists():
        with urllib.request.urlopen(spec["url"], timeout=45) as r:
            b = r.read()
        require(hashlib.sha256(b).hexdigest() == spec["sha256"], "Bad download " + name)
        p.write_bytes(b)
    require(sha(p) == spec["sha256"], "Checksum mismatch " + name)
    return p


def classpath(paths):
    return os.pathsep.join(map(str, paths))


def libraries():
    DEPS.mkdir(exist_ok=True, parents=True)
    NATIVES.mkdir(exist_ok=True)
    deps = json.loads(LOCK.read_bytes())
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        libs = list(pool.map(fetch, deps.items()))
    libs.remove(REMAPPER)
    meta = json.loads(CLIENT.with_suffix(".json").read_bytes())
    require(meta["id"] == "1.16.1" and sha(CLIENT, "sha1") == meta["downloads"]["client"]["sha1"]
            == "c9abbe8ee4fa490751ca70635340b7cf00db83ff", "Wrong vanilla client")
    require(sha(MC / "assets/indexes/1.16.json", "sha1") == meta["assetIndex"]["sha1"], "Wrong assets")

    def checked(art):
        path = (MC / "libraries" / art["path"]).resolve(strict=True)
        require(path.is_relative_to((MC / "libraries").resolve()) and sha(path, "sha1") == art["sha1"],
                "Bad game library " + path.name)
        return path

    for item in meta["libraries"]:
        allowed = "rules" not in item
        for rule in item.get("rules", []):
            if rule.get("os", {}).get("name", "windows") == "windows":
                allowed = rule["action"] == "allow"
        if not allowed or item["name"].startswith("org.apache.logging.log4j:"):
            continue
        dl = item["downloads"]
        if "artifact" in dl:
            path = checked(dl["artifact"])
            if path not in libs:
                libs.append(path)
        if "windows" in item.get("natives", {}):
            with zipfile.ZipFile(checked(dl["classifiers"][item["natives"]["windows"]])) as z:
                for name in z.namelist():
                    if name.endswith(".dll") and Path(name).name == name:
                        target, raw = NATIVES / name, z.read(name)
                        if not target.exists() or target.read_bytes() != raw:
                            target.write_bytes(raw)
    return libs


def prepare():
    libs = libraries()
    stamp = NAMED.with_suffix(".sha256")
    if not NAMED.exists() or not stamp.exists() or sha(NAMED) != stamp.read_text():
        with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
            jar = Path(tmp) / "named.jar"
            mappings = Path(tmp) / "mappings.tiny"
            with zipfile.ZipFile(next(p for p in libs if p.name.startswith("yarn-"))) as z:
                mappings.write_bytes(z.read("mappings/mappings.tiny"))
            subprocess.run([tool("java"), "-XX:ActiveProcessorCount=6", "-Xmx2G", "-jar", REMAPPER, CLIENT,
                            jar, mappings, "official", "named", *libs], check=True, timeout=180)
            jar.replace(NAMED)
        stamp.write_text(sha(NAMED))
    return [NAMED, *libs]


def build():
    libs = prepare()
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        subprocess.run([tool("javac"), "--release", "11", "-proc:none", "-encoding", "UTF-8",
                        "-cp", classpath(libs), "-d", tmp, *sorted((SRC / "java").rglob("*.java"))],
                       check=True, timeout=90)
        with zipfile.ZipFile(MOD, "w", zipfile.ZIP_DEFLATED) as z:
            for folder in (Path(tmp), SRC / "resources"):
                for p in sorted(folder.rglob("*")):
                    if p.is_file():
                        info = zipfile.ZipInfo(p.relative_to(folder).as_posix())
                        z.writestr(info, p.read_bytes(), zipfile.ZIP_DEFLATED)
    print("Built", MOD, sha(MOD), flush=True)
    return [MOD, *libs]


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--prepare", action="store_true")
    if cli.parse_args().prepare:
        print("Ready", len(prepare()), "classpath entries")
    else:
        build()
