package r3;

import java.util.Map;

/** A policy sees the completed step plus the latest local client snapshot. Null ends the plan. */
final class Controller {
    interface Policy { String choose(int index, Result previous, Map<String,Object> observation); }
    static final class Result {
        final String name, reason;
        final boolean success;
        final Map<String,Object> observation;
        Result(Session s, Map<String,Object> state) {
            name=s.name; success=s.success; reason=s.reason; observation=state;
        }
    }
    private final Lab lab;
    private final Policy policy;
    private Session current;
    private Skill skill;
    private Result previous;
    private int index;
    private String next;
    private Map<String,Object> observed;
    Controller(Lab lab, Policy policy) { this.lab=lab; this.policy=policy; }
    void step(Observation.Ring ring,Map<String,Object> state) {
        observed=state;
        if(current==null) {
            if(index==0) next=policy.choose(0,null,state);
            if(next==null) { lab.finish(false,"empty_program"); return; }
            current=new Session(lab,next);
            lab.event("skill_start","index",index,"name",next,"feet",current.start);
            skill=Skill.create(current);
        }
        current.tick=lab.tick;
        if(current.elapsed()>1200) current.complete(false,"skill_timeout");
        else skill.step(ring);
        if(current==null || current.reason==null) return;
        record();
        if(!previous.success) { lab.finish(false,previous.reason); return; }
        next=policy.choose(index,previous,state);
        if(next==null) lab.finish(true,previous.reason);
    }
    private void record() {
        lab.controls.release();
        previous=new Result(current,observed);
        lab.event("skill_end","index",index++,"name",current.name,"success",current.success,
            "reason",current.reason,"ticks",lab.tick-current.firstTick,"stateTick",observed.get("tick"),
            "feet",observed.get("feet"),"released",lab.controls.released());
        current=null; skill=null;
    }
    void abort(String reason) {
        if(current!=null) {
            current.success=false; current.reason=reason;
            record();
        }
    }
}
