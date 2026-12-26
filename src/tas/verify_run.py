"""Read-only comparisons against the saved world, input journal and logical frame index."""
from collections import Counter
import csv
from replay import stream, tape
from desk import *
from video import decode
sys.path.insert(0,str(ROOT/'tools/survey'))
import source

def video_check(f):
    frames=list(csv.DictReader((f/'frames.csv').open(encoding='ascii')))
    n=read(f/'result.json')['ticks']
    track=f/'window.mp4'
    ensure_ffmpeg()
    info=decode(track)
    info.update(bytes=track.stat().st_size,sha256=sha(track),frames=len(frames),expected=n+1,
                complete=info['decoded']==n+1==len(frames) and info['distinct']>50 and
                all(i==int(r['frame'])==int(r['tick']) and int(r['ms'])==50*i for i,r in enumerate(frames)))
    return info

def items(s):
    result=Counter()
    for _,item,n,_ in s['inventory']: result[item]+=n
    return result

def audit(f,clip=None,full=False,video=True):
    result=read(f/'result.json')
    n=result['ticks']
    data=read(clip) if clip else read(f/'fixed.json')
    run=read(f/'run.json')
    world=f/'instance/saves/R3Lab'
    pre=list(stream(f/'states.jsonl'))
    end=result['state']
    s=pre[:n]+[end]
    events=list(stream(f/'events.jsonl'))
    attempts=[e for e in events if e['event']=='request' and e['q']['op']=='play']
    inputs=list(stream(f/'inputs.jsonl'))
    expected={r['t']:r for r in data['commands']}
    firstInput=next((i for i,r in enumerate(inputs) if expected.get(i,dict(t=i))!=r),None)
    checks=dict(clock=all(i==r['t']==r['serverTick']-s[0]['serverTick']==r['serverTime']-s[0]['serverTime'] for i,r in enumerate(s)),
                inputJournal=firstInput is None and len(inputs)==n==len(pre)==data['length'],
                peacefulSurvival=all(r['mode']=='SURVIVAL' and r['difficulty']=='PEACEFUL' and r['health']>0 for r in s),
                noSetup=not read(f/'plan.json')['prepare'] and not any(e['event']=='fixture_only' for e in events),
                natural=run['source']=='natural' or (run['source']=='restore' and Path(run['checkpoint']).resolve().name=='birth'),
                stopped=result['released'] and result['reason']=='stop',
                emptyStart=not s[0]['inventory'] and s[0]['dimension']=='minecraft:overworld')
    info=dict(source=f.name,mod=run['mod'],ticks=n,seconds=n/20,firstInputMismatch=firstInput,
              stopReason=result['reason'],pendingInput=expected.get(n),rejectedPreStates=max(0,len(pre)-n),
              submissions=len(attempts),singleSubmission=len(attempts)==1 and attempts[0]['t']==0 and
              attempts[0]['q'].get('commands')==data['commands'] and attempts[0]['q'].get('length')==data['length']
              and 'until' not in attempts[0]['q'] and not any(e.get('interrupted') for e in events),
              serverStart=s[0]['serverTime'],serverEnd=end['serverTime'],endFeet=end['feet'],dimension=end['dimension'],
              checks=checks,inputsSHA256=sha(f/'inputs.jsonl'),statesSHA256=sha(f/'states.jsonl'))
    marks=info['milestones']={}
    def at(tag,test):
        hit=next((r for r in s if test(r)),None)
        if hit is not None: marks[tag]=hit['t']
        checks[tag]=hit is not None
        return hit
    def have(tag,**counts):
        return at(tag,lambda r:all(items(r)[k]>=v for k,v in counts.items()))
    def box(tag,pos):
        return at(tag,lambda r:r['screen']=='GenericContainerScreen' and r['hit'].get('pos')==pos)
    have('firstLog',spruce_log=1)
    have('woodenPick',wooden_pickaxe=1)
    have('sixOre',iron_ore=6)
    have('dualFurnace',furnace=2)
    have('sixIngots',iron_ingot=6)
    have('ironTools',bucket=1,iron_pickaxe=1)
    box('C02',[244,71,-222])
    have('villageFood',bread=7,apple=8)
    have('beds',white_bed=1,yellow_bed=3)
    have('water',water_bucket=1)
    box('C04',[165,51,-321])
    have('C04Loot',fire_charge=1,obsidian=2,iron_nugget=11,flint=4,gold_nugget=14)
    have('spark',flint_and_steel=1)
    have('gold',gold_block=3)
    at('nether',lambda r:r['dimension']=='minecraft:the_nether')
    for label,pos in [('east',[47,56,69]),('westCage',[-32,56,91])]:
        at(label,lambda r:r['hit'].get('pos')==pos and r['hit'].get('block')=='spawner')
    post=at('C37',lambda r:r['dimension']=='minecraft:the_nether' and r['hit'].get('block')=='chest'
            and r['hit'].get('pos')==[-165,82,59])
    if post: info['inventoryAtC37']=items(post)
    info['lavaPickups']=[i for i in range(1,n) if s[i]['hand']=='lava_bucket' and s[i-1]['hand']!='lava_bucket']
    checks['five']=len(info['lavaPickups'])==5
    lvl=source.nbt(world/'level.dat')['Data']
    player=lvl['Player']
    checks['seed']=lvl['WorldGenSettings']['seed']==1764513580
    checks['savedDim']=player['Dimension']==end['dimension']
    inv=Counter()
    for e in player.get('Inventory',[]): inv[e['id'].split(':')[-1]]+=e['Count']
    info['savedInventory']=inv
    checks['retained']=inv['gold_block']==3 and inv['white_bed']==1 and inv['yellow_bed']==3
    checks['savedInventory']=inv==items(end)
    checks['C04Empty']=checks['C04Loot'] and not source.tile(0,165,51,-321,world).get('Items')
    route=read(TABLE)['stages'][1]
    form=route['five_pour_reference']
    supports=form['platform']+form['dams']+[form['south_support']]
    faces=dict(UP=(0,1,0),DOWN=(0,-1,0),WEST=(-1,0,0),EAST=(1,0,0),SOUTH=(0,0,1),NORTH=(0,0,-1))
    info['formwork']=[]
    for i in range(marks.get('spark',n),next(iter(info['lavaPickups']),n)):
        hit=s[i]['hit']
        if s[i]['hand']!='cobblestone' or hit.get('face') not in faces or 'pos' not in hit: continue
        target=[a+b for a,b in zip(hit['pos'],faces[hit['face']])]
        if target in supports and items(s[i])['cobblestone']==items(s[i+1])['cobblestone']+1:
            info['formwork'].append(dict(t=i,position=target))
    checks['formwork']=sorted(e['position'] for e in info['formwork'])==sorted(supports)
    checks['savedFive']=checks['five'] and all(source.name(0,*p,world)=='obsidian' for p in route['five_pour_reference']['cast_order'])
    checks['portal']=checks['nether'] and all(source.name(0,x,y,-320,world)=='nether_portal' for x in (167,168) for y in range(51,54))
    checks['mined']=checks['gold'] and all(source.name(0,*p,world)!='gold_block' for p in route['gold_blocks'])
    checks['cooled']=checks['C04'] and all(source.name(0,x,48,-314,world)=='obsidian' for x in (166,167))
    checks['cages']=checks['westCage'] and all(source.name(-1,*xyz,world)=='spawner' for xyz in ([47,56,69],[-32,56,91]))
    if full and any('handoff' in r for r in inputs):
        box('C37Open',[-165,82,59])
        h=next(i for i,r in enumerate(inputs) if 'handoff' in r)
        marks['assisted']=h
        checks['handoff']=sum('handoff' in r for r in inputs)==1 and sum(e['event']=='development_handoff_complete' for e in events)==1
        given=items(s[min(h+5,n)])-items(s[h])
        info['development']=given
        checks['supply']=given==Counter(ender_pearl=13,blaze_powder=12,obsidian=3) and not (items(s[h])-items(s[min(h+5,n)]))
        receipt=read(f/'development-handoff.json') if (f/'development-handoff.json').exists() else {}
        checks['receipt']=receipt.get('t')==h and receipt.get('before')==s[h] and receipt.get('commands')==[
            'give @s minecraft:ender_pearl 13','give @s minecraft:blaze_powder 12','give @s minecraft:obsidian 3']
        have('tenObsidian',obsidian=10)
        at('thrown',lambda r:r['t']>h and items(r)['ender_pearl']==12)
        landing=at('landed',lambda r:r['t']>h and r['ground'] and r['dimension']=='minecraft:the_nether' and r['feet'][2]>86 and r['feet'][1] in (42,43))
        if landing: info['landing']=landing['feet']
        at('returned',lambda r:r['t']>h and r['dimension']=='minecraft:overworld')
        at('eyes',lambda r:r['eyes']==12)
        at('active',lambda r:r['portal']==9 and r['mask']==4095)
        at('end',lambda r:r['dimension']=='minecraft:the_end')
        checks['savedEnd']=player['Dimension']=='minecraft:the_end' and player['Health']>0
        checks['savedRing']=checks['active'] and all(source.name(0,x,33,z,world)=='end_portal' for x in range(-1326,-1323) for z in range(732,735))
        checks['tenPlaced']=checks['landed'] and all(source.name(-1,*pos,world)=='obsidian' for pos in read(ROUTE)['return_portal_options']['A_low']['frame'])
        checks['pad']=source.name(-1,-165,81,62,world)=='netherrack'
        check_blocks=read(f/'plan.json')['sequence']
        if checks['active']:
            frames=[source.blk(0,*step['frame'],world) for step in check_blocks]
            info['savedEyes']=sum(b['Name']=='minecraft:end_portal_frame' and b['Properties']['eye']=='true' for b in frames)
        checks['savedEyes']=info.get('savedEyes')==12
        if checks['returned']:
            info['returnBlocks']=dict(
                support=sum(source.name(-1,*step['point'],world)=='netherrack'
                    for step in read(ROOT/'tas/return/low-plan.json')['construction'] if step['op'] in ('pillar','support')),
                nether=sum(source.name(-1,x,y,90,world)=='nether_portal' for x in (-167,-166) for y in (43,44,45)),
                overworld=sum(source.name(0,-1336,y,z,world)=='nether_portal' for y in (31,32,33) for z in (731,732)))
        checks['returnBlocks']=info.get('returnBlocks')==dict(support=7,nether=6,overworld=6)
        if checks['active']:
            from return_route import compare
            west=next(sec['t'] for sec in data['sections'] if sec['name']=='west')
            c=compare(f,west)
            info['westFirstDifference']=c['firstDeviation']
            checks['westReference']=c['firstDeviation'] is None
            checks['westGuards']=c['measuredTicks']==170 and len(c['guards'])==18 and all(g['ok'] for g in c['guards'])
    elif full:
        checks['handoff']=False
    else:
        checks['unassisted']=not any('handoff' in r for r in inputs)
    if video:
        info['video']=video_check(f)
        checks['video']=info['video']['complete']
    info['passed']=all(checks.values())
    write(f/'verification.json',info)
    return info

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('run')
    cli.add_argument('--file',type=Path)
    cli.add_argument('--full',action='store_true')
    args=cli.parse_args()
    data=audit(folder_path(args.run),args.file,args.full)
    print(data['milestones'],data.get('video'),[k for k,v in data['checks'].items() if not v])
    sys.exit(0 if data['passed'] else 1)
