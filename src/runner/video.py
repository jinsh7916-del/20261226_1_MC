"""Build a constant-rate H.264 track on the bot clock, validate by decoding every frame."""
import csv
import json
import subprocess
import statistics
import sys
from pathlib import Path
from build import CACHE, require, sha

FF = CACHE / "python/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe"
FPS = 20


def ensure_ffmpeg():
    if not FF.exists():
        subprocess.run([sys.executable, "-m", "pip", "--disable-pip-version-check", "install", "--only-binary=:all:",
                        "--no-deps", "--no-cache-dir", "--target", CACHE/"python", "imageio-ffmpeg==0.6.0"],
                       check=True, timeout=600)
    require(sha(FF) == "2ce797a0f88d7f067180338fb227f7b1928ea727bd9a4d7a1d022f7c52af71a3", "Unexpected FFmpeg binary")


def decode(path):
    # One 64x36 luminance plane per decoded frame. Reject missing/blank or frozen recordings.
    data = subprocess.check_output([FF, "-v", "error", "-xerror", "-i", path, "-map", "0:v:0",
                                    "-vf", "scale=64:36,format=gray", "-fps_mode", "passthrough",
                                    "-f", "rawvideo", "-"], timeout=90)
    unit = 64*36
    require(data and len(data)%unit==0, "Decode failed")
    frames = [data[i:i+unit] for i in range(0,len(data),unit)]
    return dict(decoded=len(frames), distinct=len(set(frames)),
                minContrast=round(min(statistics.pstdev(f) for f in frames),2))


def encode(folder):
    ensure_ffmpeg()
    raw = folder/"window.bgr"
    out = folder/"window.mp4"
    with (folder/"frames.csv").open(encoding="ascii") as f:
        frames = [{k:int(v) for k,v in row.items()} for row in csv.DictReader(f)]
    t = [f["ms"] for f in frames]
    w, h = frames[0]["width"], frames[0]["height"]
    size = 3*w*h
    require(len(t)>=2 and all(a<b for a,b in zip(t,t[1:])) and raw.stat().st_size==size*len(t),
            "Incomplete capture")
    require(all(f["width"]==w and f["height"]==h and f["frame"]==i for i,f in enumerate(frames)),
            "Invalid frame index")
    info = json.loads((folder/"result.json").read_bytes())
    begin, end = info["startMs"], info["endMs"]
    shots = {"before":max(t[0],begin-150), "during":(begin+end)//2, "after":min(t[-1],end+650)}
    events = [json.loads(line) for line in (folder/"events.jsonl").read_bytes().splitlines()]
    for e in events:
        if e["event"] in ("destination","lit","chest_open","looted","cast","placed_water","crafted",
                          "gold_accepted","barter_drop","landed","bridge_block"):
            shots[e["event"]+str(e.get("number",""))]=e["ms"]+100
        if e["event"]=="confirm" and e["step"] in (1,6,11):
            shots["eye%02d"%e["step"]] = e["ms"]
    command = [FF, "-v", "error", "-y", "-f", "rawvideo", "-pixel_format", "bgr24",
               "-video_size", f"{w}x{h}", "-framerate", str(FPS), "-i", "pipe:0"]
    n = 1 + round((t[-1]-t[0])*FPS/1000)
    with raw.open("rb") as src:
        for name,ms in shots.items():
            i = min(range(len(t)),key=lambda j:abs(t[j]-ms))
            src.seek(size*i)
            subprocess.run([*command, "-vf", "vflip", "-frames:v", "1", "-update", "1", folder/(name+".png")],
                           input=src.read(size), check=True, timeout=12)
            shots[name]=dict(frame=i,ms=t[i])
        src.seek(0)
        with subprocess.Popen([*command,"-an","-vf","vflip,pad=ceil(iw/2)*2:ceil(ih/2)*2","-c:v","libx264",
                               "-threads","4","-preset","veryfast","-crf","16","-pix_fmt","yuv420p",
                               "-movflags","+faststart",out], stdin=subprocess.PIPE) as enc:
            i=0
            b=src.read(size)
            for k in range(n):
                ms=t[0]+k*1000/FPS
                while i+1<len(t) and t[i+1]<=ms:
                    i+=1
                    b=src.read(size)
                enc.stdin.write(b)
            enc.stdin.close()
            require(enc.wait(timeout=90)==0,"Encoding failed")
    report = decode(out)
    report.update(width=w, height=h, fps=FPS, received=len(t), firstMs=t[0], lastMs=t[-1],
                  maxGapMs=max(b-a for a,b in zip(t,t[1:])),durationMs=n*1000//FPS,
                  startInVideoMs=begin-t[0],endInVideoMs=end-t[0],
                  sha256=sha(out),screenshots=shots)
    report["verified"] = (report["decoded"]==n and report["distinct"]>=2 and report["minContrast"]>3
                          and t[0]<=begin<=end<=t[-1] and abs(n*1000//FPS-(t[-1]-t[0]))<=80)
    (folder/"video.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf8")
    if report["verified"]:
        raw.unlink()
    return report


if __name__=="__main__":
    print(encode(Path(sys.argv[1])))
