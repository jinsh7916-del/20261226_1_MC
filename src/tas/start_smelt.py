"""Compare saved server-side furnace progress and client status across a pause."""
import sys
from start import ROOT, save
import desk

sys.path.insert(0,str(ROOT/'tools/survey'))
from source import tile


def read_furnaces(cp):
    state = desk.read(cp/'checkpoint.json')['state']
    return dict(ms=state['ms'], client={k:state[k] for k in
        ('t','serverTick','serverTime','worldTime','feet','velocity','framesRecorded',
         'screen','slots','watch','furnace','cursor')},
        serverNBT=[tile(0,x,60,-145,cp/'world') for x in (187,188)])


def compare(folder):
    before, after = [read_furnaces(folder/'checkpoints'/name) for name in ('smelt-one','smelt-two')]
    elapsed = after['ms']-before['ms']
    same = before['client']==after['client'] and before['serverNBT']==after['serverNBT']
    burning = all(v['BurnTime']>0 and v['CookTime']>0 for v in before['serverNBT'])
    result = dict(elapsedMs=elapsed, identical=same, burning=burning, before=before, after=after,
                  passed=elapsed>=60000 and same and burning)
    save(folder/'smelt-pause.json',result)
    print(f"Furnace pause {elapsed}ms, identical={same}, both burning={burning}")
    return result


if __name__=='__main__':
    compare(desk.folder_path(sys.argv[1]))
