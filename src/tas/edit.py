"""Half-open input intervals. A time edit invalidates downstream observations."""
from desk import *

def edit(clip, start, end, insert=None, cut=False):
    n=clip['length']
    require(0<=start<=end<=n,'bad half-open interval')
    if cut:
        return dict(length=end-start,commands=[dict(r,t=r['t']-start) for r in clip['commands'] if start<=r['t']<end],
                    sourceStart=start,requires='state, view and held keys immediately before sourceStart')
    insert=insert or dict(length=0,commands=[])
    offset=start-end+insert['length']
    result=[r.copy() for r in clip['commands'] if r['t']<start]
    for r in insert['commands']:
        require(0<=r['t']<insert['length'],'bad insertion index')
        result.append(dict(r,t=start+r['t']))
    result.extend(dict(r,t=r['t']+offset) for r in clip['commands'] if r['t']>=end)
    require(all(a['t']<b['t'] for a,b in zip(result,result[1:])),'merge operations on duplicate ticks')
    return dict(length=n+offset,commands=result,verifyFrom=start)

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('clip',type=Path)
    cli.add_argument('start',type=int)
    cli.add_argument('end',type=int)
    cli.add_argument('out',type=Path)
    g=cli.add_mutually_exclusive_group()
    g.add_argument('--insert',type=Path)
    g.add_argument('--cut',action='store_true')
    args=cli.parse_args()
    require(not args.out.exists(),'use a new output name')
    write(args.out,edit(read(args.clip),args.start,args.end,read(args.insert) if args.insert else None,args.cut))
