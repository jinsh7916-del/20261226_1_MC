"""Continue the same replay session with an already authored suffix, never correcting state."""
import sys
import desk
from replay import diff, tape
from start import save


def extend(folder, end):
    before=desk.ask(folder)
    start=before['t']
    original=desk.read(folder/'fixed.json')
    source=desk.folder_path(original['source'])
    extra=original.get('extra',0)
    source_start=start-extra
    suffix=tape(source,end,source_start)
    end+=extra
    save(folder/f'fixed-{start:06d}-{end:06d}.json',suffix)
    try:
        state=desk.ask(folder,'play',length=suffix['length'],commands=suffix['commands'])
        print(state['t'],state['feet'],state['inventory'],state['screen'],flush=True)
    finally:
        if (folder/'result.json').exists():
            state=desk.read(folder/'result.json')['state']
        done=state['t']
        actual=tape(folder,done,start) if done>start else dict(commands=[])
        expected=[r for r in suffix['commands'] if r['t']<done-start]
        save(folder/f'compare-{start:06d}-{end:06d}.json',
             dict(source=source.name,start=start,sourceStart=source_start,end=end,
                  first=diff(source,folder,min(done,4170) if extra else done),actual=state,
                  identicalSuffixInputs=expected==actual['commands']))


if __name__=='__main__':
    extend(desk.folder_path(sys.argv[1]),int(sys.argv[2]))
