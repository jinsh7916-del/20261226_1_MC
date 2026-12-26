package r3;

import net.minecraft.item.Items;
import net.minecraft.client.network.ClientPlayerEntity;
import static r3.Observation.*;

/** A single stationary lake crossing. Landings are measured, never corrected by position writes. */
final class Pearl implements Skill {
    final Session lab;
    long sent=-1;
    int landed;
    Pearl(Session l) { lab=l; }
    public void step(Ring r) {
        ClientPlayerEntity p=lab.c.player;
        if(sent<0) {
            if(!lab.equip(Items.ENDER_PEARL)) return;
            if(!p.isOnGround() || Math.hypot(p.getVelocity().x,p.getVelocity().z)>.001
                || p.getMainHandStack().getItem()!=Items.ENDER_PEARL || p.getPos().distanceTo(Plan.vec(lab.plan.start))>.01) {
                lab.complete(false,"pearl_not_ready"); return;
            }
            float yaw=lab.plan.throwAngles[0], pitch=lab.plan.throwAngles[1];
            if(lab.elapsed()<5 || Math.abs(p.yaw-yaw)>.01 || Math.abs(p.pitch-pitch)>.01) {
                lab.controls.look(yaw,pitch); return;
            }
            lab.event("throw","before",lab.before(Items.ENDER_PEARL),"feet",xyz(p.getPos()),"yaw",p.yaw,"pitch",p.pitch,"velocity",xyz(p.getVelocity()));
            lab.controls.use(); sent=lab.tick; return;
        }
        if(lab.tick-sent>110 || p.getY()<37) { lab.complete(false,"pearl_no_landing"); return; }
        if(p.getZ()>lab.plan.start[2]+15 && p.isOnGround() && total(p,Items.ENDER_PEARL)==lab.before(Items.ENDER_PEARL)-1) {
            if(landed++==0) lab.event("contact_candidate","feet",xyz(p.getPos()),"health",p.getHealth(),
                    "ticksAfterUse",lab.tick-sent,"belowCenter",block(lab.c.world.getBlockState(p.getBlockPos().down())));
            if(landed>=12) {
                boolean ok=p.getY()>=42 && p.getY()<=44;
                lab.event("landed","feet",xyz(p.getPos()),"health",p.getHealth(),"ticksAfterUse",lab.tick-sent-11,
                        "confirmedAfter",12,"belowCenter",block(lab.c.world.getBlockState(p.getBlockPos().down())));
                lab.complete(ok,ok?"pearl_landed":"pearl_outside_band");
            }
        } else landed=0;
    }
}
