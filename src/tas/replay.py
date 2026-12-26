"""Replay a previously authored interval without importing any authoring code."""
from desk import *
from itertools import zip_longest

def stream(path):
    with path.open('rb') as fh:
        for line in fh:
            yield json.loads(line)

def tape(folder, end=None, start=0):
    if end is None: end=read(folder/'result.json')['ticks']
    rows=[]
    seen=0
    for i,row in enumerate(stream(folder/'inputs.jsonl')):
        if i>=end: break
        require(row['t']==i,'input gap')
        seen+=1
        if i>=start and len(row)>1: rows.append(dict(row,t=i-start))
    require(seen==end and 0<=start<end,'incomplete span')
    return dict(source=folder.name,sourceStart=start,length=end-start,commands=rows)

def diff(source,other,end):
    fields=['feet','velocity','ground','yaw','pitch','inventory','screen','hand','dimension','food','health','hit','held','slots','cursor','worldTime','serverTime']
    first={}
    for i,(a,b) in enumerate(zip_longest(stream(source/'states.jsonl'),stream(other/'states.jsonl'))):
        if i>=end: break
        require(a and b and a['t']==b['t']==i,'state gap')
        for k in fields:
            if k not in first and a[k]!=b[k]: first[k]=[i,a[k],b[k]]
    return first

def replay(source,checkpoint,n,label='replay',stay=False):
    clip=tape(source,n)
    folder=launch(label=label,checkpoint=checkpoint)
    write(folder/'fixed.json',clip)
    try:
        r=ask(folder,'play',length=n,commands=clip['commands'])
        d=diff(source,folder,n)
        print(folder.name,r['t'],r['feet'],r['inventory'],str(d)[:1000],flush=True)
        write(folder/'compare.json',dict(source=source.name,length=n,first=d,actual=r))
        return folder
    finally:
        if not stay and not (folder/'result.json').exists(): ask(folder,'stop')

if __name__=='__main__':
    f=folder_path(sys.argv[1])
    replay(f,f/'checkpoints/birth',int(sys.argv[2]),sys.argv[3],len(sys.argv)>4)
