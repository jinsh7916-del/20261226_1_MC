package r3;

import net.minecraft.block.Blocks;
import net.minecraft.client.MinecraftClient;
import net.minecraft.client.network.ClientPlayerEntity;
import net.minecraft.item.*;
import net.minecraft.util.hit.*;
import net.minecraft.util.math.*;
import static r3.Observation.*;

/** One side of the R3 ring. A use is never retried, including on an ambiguous acknowledgment. */
final class FillFrames implements Skill {
    private final Session lab;
    private final MinecraftClient c;
    private final Controls keys;
    private final Plan plan;
    private int next, slot=-1, stable, mask=-1, before, expected, shifted=-1, corrections;
    private boolean restoring, recovering;
    private long sent=-1, deadline=-1, lastConfirm=-1;
    private boolean disturbed, correcting;

    FillFrames(Session l) {
        lab=l; c=lab.c; keys=lab.controls; plan=lab.plan;
    }
    private void stop(String reason) { lab.complete(false,reason); }
    private boolean aligned(Plan.Target t) {
        if(c.crosshairTarget==null || c.crosshairTarget.getType()!=HitResult.Type.BLOCK) return false;
        BlockHitResult b=(BlockHitResult)c.crosshairTarget;
        return t.frame.equals(b.getBlockPos()) && b.getSide()==Direction.UP
            && b.getPos().distanceTo(Plan.vec(t.hit_top))<.035
            && b.getPos().distanceTo(c.player.getCameraPosVec(1))<=c.interactionManager.getReachDistance();
    }

    public void step(Ring r) {
        ClientPlayerEntity p=c.player;
        int eyes=total(p,Items.ENDER_EYE);
        int hand=p.getMainHandStack().getCount();
        if(r.frames!=12) { stop("frames_missing"); return; }
        for(net.minecraft.entity.Entity e:c.world.getEntities(p,p.getBoundingBox().expand(12)))
            if(type(e).equals("eye_of_ender")) { stop("thrown_eye"); return; }
        if(mask<0) {
            mask=r.mask; expected=eyes;
            if(eyes<12-r.filled) { stop("insufficient_eyes"); return; }
            lab.event("fill_start","side",plan.side,"mask",mask,"feet",xyz(p.getPos()),"eyes",eyes);
            deadline=lab.tick+48; lastConfirm=lab.tick;
        }
        if(mask==4095) {
            if(r.mask!=4095 || r.centerMask!=511 || eyes!=expected) { stop("portal_unstable"); return; }
            if(lab.tick-lastConfirm>=8) lab.complete(true,"portal_active");
            return;
        }
        while((mask&(1<<next))!=0) next++;
        Plan.Target t=plan.sequence.get(next);
        if(sent>=0) {
            int fullMask=mask|(1<<next);
            if((r.mask!=mask && r.mask!=fullMask) || eyes<expected-1 || eyes>expected
                    || (fullMask!=4095 && r.portal!=0) || p.inventory.selectedSlot!=slot) {
                stop("unexpected_transition"); return;
            }
            if(lab.tick-sent>plan.confirmTicks) { stop("confirm_timeout_"+(next+1)); return; }
            if(next==4 && (plan.mode.equals("missing") || plan.mode.equals("delay") && lab.tick-sent<7)) {
                if(lab.tick-sent==1) lab.event("withhold_ack","mask",r.mask,"mode",plan.mode);
                return;
            }
            if(r.mask==fullMask && eyes==expected-1 && hand==before-1
                    && (hand==0 || p.getMainHandStack().getItem()==Items.ENDER_EYE)
                    && r.portal==(fullMask==4095?9:0)) {
                lab.event("confirm","step",next+1,"target",xyz(t.frame),"after",hand,
                          "mask",r.mask,"active",r.portal,"lagTicks",lab.tick-sent,"feet",xyz(p.getPos()));
                lastConfirm=lab.tick; mask=fullMask; expected=eyes;
                sent=-1; deadline=lab.tick+48; stable=0;
                if(mask==4095) keys.aim(Vec3d.ofCenter(plan.center));
                if(next==4 && plan.mode.equals("resume") && lab.before(Items.ENDER_EYE)==plan.initialEyes)
                    lab.complete(true,"checkpoint");
                if(next==4 && plan.mode.equals("menu")) keys.tap(c.options.keyInventory);
                if(next==4 && plan.mode.equals("focus")) {
                    lab.event("focus_test");
                    org.lwjgl.glfw.GLFW.glfwIconifyWindow(c.getWindow().getHandle());
                }
            }
            return;
        }
        if(r.mask!=mask || r.portal!=0 || eyes!=expected) { stop("precondition_changed"); return; }
        if(lab.tick>deadline) { stop("aim_timeout_"+(next+1)); return; }
        double dx=plan.feet[0]-p.getX(), dz=plan.feet[2]-p.getZ(), d=Math.hypot(dx,dz);
        if(p.hurtTime>0 || recovering) {
            if(!recovering) {
                lab.event("injury","hurt",p.hurtTime,"health",p.getHealth());
                recovering=true; keys.release(); stable=0;
            }
            boolean along=plan.side.equals("west")?Math.abs(dx)<.2:Math.abs(dz)<.2;
            if(d>(along?1.18:.55) || p.getHealth()<12 || Math.abs(p.getY()-plan.feet[1])>.85) { stop("hurt"); return; }
            if(p.hurtTime>0 || !p.isOnGround() || Math.hypot(p.getVelocity().x,p.getVelocity().z)>.006) return;
            if(c.world.getBlockState(p.getBlockPos()).getBlock()!=Blocks.END_PORTAL_FRAME
                    || Math.abs(p.getY()-plan.feet[1])>.035) { stop("hurt"); return; }
            if(d>.24) {
                restoring=true; corrections++;
                lab.event("correct","feet",xyz(p.getPos()),"distance",d);
            }
            lab.event("recovered","health",p.getHealth(),"feet",xyz(p.getPos()));
            recovering=false; return;
        }
        if(next==5 && plan.mode.equals("shift") && shifted<6) {
            if(shifted<0) lab.event("shift_start","feet",xyz(p.getPos()));
            keys.look(0,15); keys.hold(c.options.keySneak,true);
            keys.forward(++shifted<6); return;
        }
        if(d>(restoring?1.18:.58) || Math.abs(p.getY()-plan.feet[1])>.035 || !p.isOnGround() || (d>.24 && mask==0)) {
            stop("position_drift"); return;
        }
        if(d>.24 && !restoring) {
            if(++corrections>2) { stop("position_drift"); return; }
            restoring=true; stable=0;
            lab.event("correct","feet",xyz(p.getPos()),"distance",d);
        }
        if(restoring) {
            if(c.world.getBlockState(p.getBlockPos()).getBlock()!=Blocks.END_PORTAL_FRAME) { stop("unsafe_return"); return; }
            keys.hold(c.options.keySneak,true);
            if(d>.11) { keys.look((float)Math.toDegrees(Math.atan2(-dx,dz)),10); keys.forward(true); return; }
            keys.forward(false); keys.hold(c.options.keySneak,false);
            restoring=false; lab.event("restored","feet",xyz(p.getPos())); return;
        }
        if(!lab.equip(Items.ENDER_EYE)) { stable=0; return; }
        slot=p.inventory.selectedSlot;
        if(p.isUsingItem() || Math.hypot(p.getVelocity().x,p.getVelocity().z)>.006) { stable=0; return; }
        if(!aligned(t)) {
            if(stable>0 || correcting)
                lab.event("reaim","step",next+1,"observed",hit(c),"target",xyz(t.frame));
            correcting=false;
            keys.aim(Plan.vec(t.hit_top));
            stable=0;
            return;
        }
        if(!disturbed && next==4 && plan.mode.equals("deflect")) {
            disturbed=true; correcting=true;
            keys.look(p.yaw+63,3);
            lab.event("deflect","step",next+1,"yaw",p.yaw,"pitch",p.pitch);
            return;
        }
        if(++stable<2 || (lastConfirm>=0 && lab.tick-lastConfirm<3)) return;
        if(c.world.getBlockState(t.frame).getBlock()!=Blocks.END_PORTAL_FRAME) { stop("frame_gone"); return; }
        lab.event("use","step",next+1,"target",xyz(t.frame),"hit",hit(c),"before",hand,
                  "yaw",p.yaw,"pitch",p.pitch,"feet",xyz(p.getPos()),"refYaw",t.yaw,"refPitch",t.pitch);
        keys.use();
        before=hand; sent=lab.tick;
    }
}
