"""Pure checks for time windows, actions and inventory in both client trace formats."""
import math
from build import require


def by_event(events, name):
    return [e for e in events if e['event']==name]


def one(events,name):
    found=by_event(events,name)
    require(len(found)==1, f"expected one {name}, got {len(found)}")
    return found[0]


def window(samples, first, last):
    states={s["tick"]:s for s in samples}
    require(first<=last and last-first<=2400 and all(t in states for t in range(first,last+1)),
            f"insufficient evidence for ticks {first}..{last}")
    return [states[t] for t in range(first,last+1)]


def count(s,item):
    return sum(slot[2] for slot in s['inventory'] if slot[1]==item)


def at(s,slot,item):
    return sum(x[2] for x in s['inventory'] if x[0]==slot and x[1]==item)


def spent(before,after,item,n=1):
    k=before['selected']
    require(k==after['selected'] and before['hand']==item and before['count']==at(before,k,item)
            and at(before,k,item)-at(after,k,item)==n and count(before,item)-count(after,item)==n,
            'wrong selected stack or inventory delta for '+item)


def check_fill(plan, events, samples, result):
    start=by_event(events,'fill_start')[0]
    used=by_event(events,'use')
    acks=by_event(events,'confirm')
    taps=[e for e in by_event(events,'tap') if e['key']=='key.use' and e['tick']>=start['tick']]
    states={s['tick']:s for s in samples}
    require(len(states)==len(samples), 'duplicate tick')
    initial=states[start['tick']]
    mask=initial['mask']
    require(len(plan['sequence'])==12 and 0<=mask<4095 and initial['frames']==12 and initial['portal']==0,
            'invalid initial ring')
    targets=[(i,t) for i,t in enumerate(plan['sequence']) if not mask&(1<<i)]
    require(len(targets)==len(used)==len(acks)==len(taps) and len(set(tuple(u['target']) for u in used))==len(used),
            'missing or repeated eye')
    last=start['tick']-1
    for (i,tgt),u,a,tap in zip(targets,used,acks,taps):
        require(last<u['tick']==tap['tick']<a['tick'] and a['tick']-u['tick']==a['lagTicks']<=plan['confirmTicks'],
                'unpaired input or expired confirmation')
        idle=window(samples,last+1,u['tick'])
        require(all(s['frames']==12 and s['mask']==mask and s['filled']==mask.bit_count()
                    and s['eyes']==count(s,'ender_eye')==initial['eyes']-len([b for b in acks if b['tick']<=last])
                    and s['portal']==s['centerMask']==0 for s in idle),'changed ring between interactions')
        interval=window(samples,u['tick'],a['tick'])
        before,after=interval[0],interval[-1]
        require(u['step']==a['step']==i+1 and u['target']==a['target']==tgt['frame'] and
                u['hit']==before['hit'] and u['hit'].get('pos')==tgt['frame'] and u['hit']['type']=='BLOCK'
                and u['hit']['block']=='end_portal_frame' and u['hit']['face']=='UP'
                and math.dist(u['hit']['point'],tgt['hit_top'])<.035
                and math.dist(before['eye'],u['hit']['point'])<=4.5,'bad aim')
        require(before['mask']==mask and before['portal']==before['centerMask']==0 and before['frames']==12
                and before['count']==u['before'] and after['count']==a['after']==u['before']-1, 'wrong hand at eye')
        spent(before,after,'ender_eye')
        expected=mask|(1<<i)
        advanced=False
        for s in interval:
            require((not advanced or s['mask']==expected) and (s['mask']==4095 or s['centerMask']==0)
                    and s['centerMask'] in (0,511),'transient ring change')
            advanced|=s['mask']==expected
            require(s['mask'] in (mask,expected) and s['frames']==12 and s['filled']==s['mask'].bit_count()
                    and s['eyes']==count(s,'ender_eye') and s['portal']==s['centerMask'].bit_count()
                    and s['dimension']=='minecraft:overworld', 'unexpected ring transition')
        mask=expected
        require(after['mask']==a['mask']==mask and after['portal']==a['active']==(9 if mask==4095 else 0),
                'portal transition mismatch')
        last=a['tick']
    require(result['tick']>=last+8,'insufficient stability period')
    for s in window(samples,last,result['tick']):
        require(s['centerMask']==511 and s['portal']==9 and s['frames']==s['filled']==12 and s['mask']==4095
                and s['eyes']==count(s,'ender_eye')==count(initial,'ender_eye')-len(used)
                and s['dimension']=='minecraft:overworld','portal or inventory did not persist')
    require(not any(e['type']=='eye_of_ender' for s in samples for e in s['entities']), 'thrown eye')
    if plan['mode']=='deflect':
        bad=one(events,'deflect')
        fix=next(e for e in by_event(events,'reaim') if e['tick']>bad['tick'])
        require(fix['tick']<used[4]['tick'] and fix['observed']==states[fix['tick']]['hit']
                and fix['observed'].get('pos')!=fix['target'],'deflection not observed')
    return dict(uses=len(used),confirms=len(acks),active=9,thrownEyes=0,duplicates=0,lagTicks=[a['lagTicks'] for a in acks],
                fillMs=acks[-1]['ms']-start['ms'], firstUseToLastAckMs=acks[-1]['ms']-used[0]['ms'],
                maxReach=max(math.dist(states[e['tick']]['eye'],e['hit']['point']) for e in used))


def check_pearl(events,samples):
    launch=one(events,'throw')
    land=by_event(events,'landed')[-1]
    end=land['tick'] if 'confirmedAfter' in land else land['tick']+11
    require(land.get('confirmedAfter',12)==12 and end<=events[-1]['tick'],'insufficient landing evidence')
    stable=window(samples,end-11,end)
    s0=window(samples,launch['tick'],launch['tick'])[0]
    require(launch['tick']<end-11 and end-11-launch['tick']==land['ticksAfterUse']
            and math.dist(s0['feet'],launch['feet'])<.01 and abs(s0['yaw']-launch['yaw'])<.01
            and abs(s0['pitch']-launch['pitch'])<.01 and s0['ground'] and math.hypot(*s0['velocity'][::2])<.001
            and math.dist(stable[-1]['feet'],land['feet'])<.05,'inconsistent pearl timing')
    require(sum(e['tick']==launch['tick'] and e['key']=='key.use' for e in by_event(events,'tap'))==1,'missing pearl input')
    for s in stable:
        require(s['ground'] and 42<=s['feet'][1]<=44 and s['feet'][2]>s0['feet'][2]+15
                and s['dimension']==s0['dimension']=='minecraft:the_nether' and s['health']>0
                and abs(s['feet'][1]-stable[-1]['feet'][1])<.01,'unstable pearl landing')
        spent(s0,s,'ender_pearl')
    # Ground contact and coming to rest are different observations. Permit only
    # decelerating motion with position displacement explained by prior velocity.
    speed=lambda s: math.hypot(*s['velocity'][::2])
    for a,b in zip(stable,stable[1:]):
        distance=math.dist(a['feet'],b['feet'])
        predicted=[a['feet'][i]+a['velocity'][i] for i in (0,2)]
        require(distance<.12 and speed(b)<=speed(a)+.001 and
                math.dist(predicted,b['feet'][::2])<.006,'unexplained landing motion')
    require(all(speed(s)<.006 and math.dist(s['feet'],stable[-1]['feet'])<.01 for s in stable[-4:]),
            'pearl handoff not stationary')
    return dict(landing=land,landingConfirmed=end,remainingPearls=count(stable[-1],'ender_pearl'),
                settlingDistance=math.dist(stable[0]['feet'],stable[-1]['feet']))


def check_barter(events,samples):
    offer=one(events,'offer')
    accept=one(events,'gold_accepted')
    drop=one(events,'barter_drop')
    t=drop['tick']
    require(offer['tick']<accept['tick']<t and 100<=t-offer['tick']<=180 and drop['ticks']==t-offer['tick'],
            'barter timing')
    rows=window(samples,offer['tick'],t)
    first=rows[0]
    mob=accept['id']
    require(first['hit']==offer['hit'] and first['hit']['id']==mob and first['hit']['entity']=='piglin',
            'wrong piglin')
    def active(s):
        pigs=[a for a in s['entities'] if a['type']=='piglin' and not a['baby']]
        require(len(pigs)==1 and pigs[0]['id']==mob,'uncertain piglin attribution')
        return pigs[0]
    taken=rows[accept['tick']-offer['tick']]
    spent(first,taken,'gold_ingot')
    require(active(first)['off']!='gold_ingot' and active(taken)['off']=='gold_ingot','unconfirmed gold')
    known={e['id'] for s in samples if s['tick']<t for e in s['entities']}
    new=[e for e in rows[-1]['entities'] if e['type']=='item' and e['id'] not in known
         and math.dist(e['feet'],active(rows[-1])['feet'])<2.3]
    require(len(new)==1, 'uncertain drop attribution')
    entity=new[0]
    item,n=entity['item'],entity['count']
    require(n>0 and (item,n)==(drop['item'],drop['count']) and drop.get('id',entity['id'])==entity['id']
            and math.dist(entity['feet'],drop['feet'])<.02,'incorrect drop')
    base=count(rows[-1],item)
    pickup=None
    for s in window(samples,t,samples[-1]['tick']):
        require(not any(a['type']=='item' and a.get('item')==item and a['id']!=entity['id'] for a in s['entities']),
                'uncertain competing drop')
        if count(s,item)==base+n and all(a['id']!=entity['id'] for a in s['entities']):
            pickup=s['tick']
            break
    require(pickup and pickup>t,'insufficient pickup evidence')
    require(all(count(s,item)==base+n for s in samples if pickup<=s['tick']<=events[-1]['tick']),
            'reward did not persist')
    if by_event(events,'pickup'):
        got=one(events,'pickup')
        require((got['tick'],got['id'],got['item'],got['count'])==(pickup,entity['id'],item,n),'pickup mismatch')
    return dict(drop=drop,entityId=entity['id'],pickupTick=pickup,delta=n)


def check_sessions(plan,events,samples,result):
    starts=by_event(events,"skill_start")
    ends=by_event(events,"skill_end")
    names=plan["skills"]
    require(starts and len(starts)==len(ends) and len(starts)<=len(names)
            and (not result["success"] or len(starts)==len(names)),"incomplete program")
    states={s["tick"]:s for s in samples}
    earlier=one(events,"start")["tick"]-1
    durations=[]
    for i,(a,b) in enumerate(zip(starts,ends)):
        require(a["name"]==b["name"]==names[i] and a["index"]==b["index"]==i and b["released"]
                and earlier<a["tick"]<=b["tick"] and b["ticks"]==b["tick"]-a["tick"]
                and b["success"]==(i<len(ends)-1 or result["success"])
                and states[a["tick"]]["feet"]==a["feet"] and states[b["stateTick"]]["feet"]==b["feet"]
                and (not b["success"] or b["stateTick"]==b["tick"]), "invalid session "+str(i))
        earlier=b["tick"]
        durations.append(dict(name=a["name"],ticks=b["ticks"],ms=b["ms"]-a["ms"],reason=b["reason"]))
    require(ends[-1]["tick"]==result["tick"] and ends[-1]["reason"]==result["reason"],"controller result mismatch")
    require(not any(e['event'] in ('tap','key','aim','swap','craft_click','quick_move')
                    for e in events[events.index(ends[-1])+1:]),"input after last skill")
    return durations


def check_recipe(events,samples):
    recipe=one(events,"recipe")
    made=one(events,"crafted")
    rows=window(samples,recipe['tick'],made['tick'])
    clicks=by_event(events,'craft_click')
    require(len(clicks)>=5 and all(a['tick']<b['tick'] for a,b in zip(clicks,clicks[1:]))
            and clicks[-1]['slot']==0 and clicks[-1]['action']=='QUICK_MOVE'
            and clicks[-1]['item']=='ender_eye' and all(c['action']=='PICKUP' for c in clicks[:-1])
            and recipe['tick']<clicks[0]['tick'] and made['tick']>=clicks[-1]['tick']+7
            and all(s['screen']=='InventoryScreen' for s in rows if s['tick']>=clicks[0]['tick']),"invalid crafting actions")
    require(0<made["made"]==recipe["needed"]==12-rows[0]["filled"]-rows[0]["eyes"],"invalid recipe size")
    for resource,key,sign in (("ender_eye","eyes",1),("ender_pearl","pearls",-1),("blaze_powder","powder",-1)):
        require(count(rows[0],resource)==recipe[key] and count(rows[-1],resource)==made[key]
                and made[key]-recipe[key]==sign*made['made'],"craft delta "+resource)
    return made["made"]


def check_placement(s,a,pos,item):
    spent(s,a,item)
    ray=s['hit']
    offsets={'UP':(0,1,0),'DOWN':(0,-1,0),'EAST':(1,0,0),'WEST':(-1,0,0),'NORTH':(0,0,-1),'SOUTH':(0,0,1)}
    require(ray['type']=='BLOCK' and math.dist(s['eye'],ray['point'])<=4.5
            and [v+d for v,d in zip(ray['pos'],offsets[ray['face']])]==pos,"invalid face or reach")


def check_build(plan,events,samples):
    actions=by_event(events,'place_gate')
    acks=by_event(events,'placed')
    scripted=[(i,s) for i,s in enumerate(plan["construction"]) if s["op"]!="walk"]
    require(len(actions)==len(acks)==len(scripted) and len({tuple(e["pos"]) for e in actions})==len(actions),
            "incomplete or duplicate gate placement")
    obs={tuple(p) for p in plan["routeFrame"]}
    require(len(obs)==10 and {tuple(e["pos"]) for e in actions if e["hand"]=="obsidian"}==obs,"wrong gate")
    last=one(events,'landed')['tick']
    for j,((i,step),u,a) in enumerate(zip(scripted,actions,acks)):
        pos=step["point"]
        item="obsidian" if tuple(pos) in obs else "cobblestone"
        require(last<u['tick']<a['tick']<=u['tick']+plan['confirmTicks']
                and u["pos"]==a["pos"]==pos and u["index"]==a["index"]==i and u["hand"]==a["block"]==item,
                "gate order or material")
        rows=window(samples,u['tick'],a['tick'])
        s,t=rows[0],rows[-1]
        check_placement(s,t,pos,item)
        require(s['hit']==u['hit'] and s['construction'][j] in ('air','cave_air') and t['construction'][j]==item
                and count(s,item)==u['before'] and count(t,item)==a['after'] and all(r["dimension"]=="minecraft:the_nether"
                for r in rows),"bad placement evidence")
        last=a['tick']
    tap=[e["tick"] for e in by_event(events,'tap') if e["key"]=="key.use"]
    expected=[e["tick"] for e in events if e["event"] in ("throw","place_gate","ignite","place","use")]
    require(tap==expected and len(tap)==len(actions)+15,"unexplained or missing use")
    ignite=one(events,'ignite')
    lit=one(events,'lit')
    pillar=one(events,'place')
    states={s["tick"]:s for s in samples}
    s=states[ignite['tick']]
    require(last<ignite['tick']<lit['tick']<one(events,'destination')['tick']<pillar['tick']<one(events,'recipe')['tick']
            and s['hit']==ignite['hit'] and s['hit']['face']=='UP' and tuple(s['hit']['pos']) in obs
            and s['hand']=='flint_and_steel' and lit['damage']==1
            and s['construction']==[a["block"] for a in acks],"invalid ignition")
    first=states[pillar['tick']]
    end=next(e for e in by_event(events,'arrived') if e['tick']>pillar['tick'])
    check_placement(first,states[end['tick']],pillar['pos'],'cobblestone')
    return len(actions)-10


def check_fault(plan,events,samples,result):
    mode=plan["mode"]
    rows={s['tick']:s for s in samples}
    report={}
    if mode in ("shift","hit-row"):
        correct=one(events,"correct")
        restored=one(events,"restored")
        distance=math.dist(rows[correct["tick"]]["feet"],plan["feet"])
        require(distance>.24 and abs(distance-correct["distance"])<.01 and correct["tick"]<restored["tick"]
                and math.dist(rows[restored["tick"]]["feet"],plan["feet"])<.12
                and any(e["key"]=="key.forward" and e["down"] and correct["tick"]<=e["tick"]<restored["tick"]
                        for e in by_event(events,"key")),"unverified return")
        if mode=="shift":
            require(by_event(events,"confirm")[4]["tick"]<one(events,"shift_start")["tick"]<correct["tick"]
                    and restored["tick"]<by_event(events,"use")[5]["tick"],"unexpected displacement timing")
        report.update(offset=distance,restoredTick=restored["tick"])
    if mode in ("hit","hit-row"):
        inj=one(events,"injury")
        start=one(events,"start")["tick"]
        require(rows[inj["tick"]]["hurt"]>0 and rows[inj["tick"]]["health"]<rows[start]["health"]
                and any(e['type']=='arrow' for s in samples if start<=s["tick"]<inj["tick"] for e in s["entities"]),
                "no real impact")
        if mode=="hit-row":
            rec=one(events,"recovered")
            require(inj['tick']<rec['tick'] and rows[rec['tick']]['ground'] and rows[rec['tick']]['hurt']==0,"unsafe recovery")
        require(not any(inj["tick"]<=e["tick"]<=report.get("restoredTick",result['tick'])
                        for e in by_event(events,"use")),"use during impact")
        report["injury"]=inj
    if mode in ("delay","missing"):
        gate=one(events,"withhold_ack")
        use=by_event(events,'use')[4]
        require(gate['tick']==use['tick']+1 and gate['mode']==mode and rows[gate['tick']]['mask']==31,"no real fifth eye")
        if mode=="delay":
            require(by_event(events,'confirm')[4]['lagTicks']==7,"no delayed acknowledgement")
        else:
            require(result['tick']-use['tick']==plan['confirmTicks']+1 and len(by_event(events,'confirm'))==4,"missing timeout")
    if mode=="resume":
        require([e['mask'] for e in by_event(events,'fill_start')]==[0,31],"missing checkpoint")
    if mode in ("menu","focus","missing","hit","stop","f8") and plan['task']=="fill":
        expected={"menu":"unexpected_menu","focus":"focus_lost","missing":"confirm_timeout_5",
                  "hit":"hurt","stop":"emergency_stop","f8":"emergency_stop"}[mode]
        uses=by_event(events,"use")
        n=len(uses)
        require(not result["success"] and result["reason"]==expected and 0<n<12 and (mode=="hit" or n==5)
                and [e["tick"] for e in by_event(events,"tap") if e["key"]=="key.use"]==[e["tick"] for e in uses]
                and [e["step"] for e in uses]==list(range(1,n+1)) and samples[-1]["mask"]==(1<<n)-1
                and samples[-1]["eyes"]==plan['initialEyes']-n and samples[-1]["portal"]==0,"unsafe interruption")
        if mode=="menu":
            require(result['screen']=="InventoryScreen","menu never opened")
        if mode=="focus":
            require(one(events,"focus_test")['tick']<=one(events,"lost_focus")['tick']==result['tick'],"no loss of focus")
        report.update(uses=n,stopped=expected)
    return report


def check_inputs(plan,events,samples,result):
    first=one(events,'start')['tick']
    rows=[s for s in samples if first<=s['tick']<=result['tick']]
    require(rows and rows[0]['tick']==first and rows[0]['feet']==one(events,'start')['feet'] and
            rows[0]['dimension']==plan['dimension'] and rows[0]['eyes']==plan['initialEyes']
            and count(rows[0],'ender_pearl')==plan['initialPearls'],'wrong initial state')
    if result['success']:
        require(result['tick']==rows[-1]['tick'] and all(s['focused'] and s['health']>0 for s in rows),'incomplete active window')
    else:
        require(result['tick']-rows[-1]['tick']<=1,'missing stop context')
    states={s['tick']:s for s in rows}
    use={'throw','place_gate','ignite','place','use','cast_input','bridge_place','offer','open_chest','open_door'}
    for key,allowed in (('key.use',use),('key.attack',{'strike'})):
        actual=[e['tick'] for e in by_event(events,'tap') if e['key']==key]
        declared=[e['tick'] for e in events if e['event'] in allowed]
        require(actual==declared and len(set(actual))==len(actual),'extra or missing '+key)
    for e in events:
        if e['event'] in use|{'strike','tap','aim','key','craft_click','swap','quick_move'}:
            require(e['tick'] in states and (states[e['tick']]['phase']=='measure' or e['tick']==first)
                    and states[e['tick']]['focused'],
                    "input during unavailable client state")
    transitions=[(a,b) for a,b in zip(rows,rows[1:]) if a["dimension"]!=b["dimension"]]
    gaps=[(a,b) for a,b in zip(rows,rows[1:]) if b["tick"]!=a["tick"]+1]
    if "travel" in plan["skills"] and result["success"]:
        dest=one(events,'destination')
        require(len(transitions)==1 and all(one(events,"lit")['tick']<=a["tick"]<b["tick"]<=dest["tick"]
                and b["tick"]-a["tick"]<=40 for a,b in gaps+transitions),"unexpected dimension or tick gap")
        state=states[dest['tick']]
        expected="minecraft:the_nether" if plan['task']=='cast' else 'minecraft:overworld'
        require(state["dimension"]==dest["dimension"]==expected and dest["feet"]==state["feet"] and state["ground"],
                "invalid exit state")
    else:
        require(not transitions and not gaps,"missing measurements")
    for swap in by_event(events,"swap"):
        tick=swap['tick']
        before=states[tick]
        after=states[tick+1]
        item=swap['item']
        require(before['screen']=='InventoryScreen' and 9<=swap['from']<36 and 0<=swap['to']<9
                and count(before,item)==count(after,item)
                and at(before,swap['from'],item)==at(after,swap['to'],item)>0, "unconfirmed swap")
    return sum(b['tick']-a['tick']-1 for a,b in gaps)


def check_c04(plan,events,samples):
    actions=by_event(events,"cast_input")
    n=3 if plan["mode"]=="three" else 5
    expected=["WATER"]+["SCOOP","POUR"]*n+["TOP"]*(5-n)+["DRAIN","LIGHT"]
    require([a['stage'] for a in actions]==expected,"cast action order")
    states={s["tick"]:s for s in samples}
    hand={"WATER":"water_bucket","SCOOP":"bucket","POUR":"lava_bucket","TOP":"obsidian",
          "DRAIN":"bucket","LIGHT":"fire_charge"}
    ack={"WATER":"placed_water","SCOOP":"scooped","POUR":"cast","TOP":"placed_top","DRAIN":"drained","LIGHT":"lit"}
    for a in actions:
        action=a["stage"]
        confirm=next(e for e in events if e['event']==ack[action] and e['tick']>a['tick'])
        s,t=states[a["tick"]],states[confirm["tick"]]
        require(a['hand']==s['hand']==hand[action] and a['actual']==a['target'] and
                s['selected']==t['selected'] and math.dist(a["point"],s['eye'])<=5,"invalid C04 target")
        if action in ('TOP','LIGHT'):
            spent(s,t,hand[action])
        else:
            expected_after={'WATER':'bucket','POUR':'bucket','SCOOP':'lava_bucket','DRAIN':'water_bucket'}
            require(t['hand']==expected_after[action] and count(s,hand[action])-count(t,hand[action])==1
                    and count(t,t['hand'])-count(s,t['hand'])==1,"unverified bucket transition")
    one(events,"cleared_dam")
    one(events,"dry")
