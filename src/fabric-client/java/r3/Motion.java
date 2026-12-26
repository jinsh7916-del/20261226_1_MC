package r3;

import net.minecraft.client.network.ClientPlayerEntity;

/** Fixture for walking, detecting a collision, and the operator's STOP file. */
final class Motion implements Skill {
    final Session lab;
    int braking=-1;
    Motion(Session lab) { this.lab=lab; }
    public void step(Observation.Ring r) {
        ClientPlayerEntity p=lab.c.player;
        double dx=p.getX()-lab.start[0];
        boolean wall=lab.plan.mode.equals("wall");
        if(braking>=0) {
            if(lab.elapsed()-braking>=8) {
                boolean ok=Math.abs(p.getVelocity().x)<0.003 && (wall?dx>5.1 && dx<5.25:dx>1.7 && dx<2.5);
                lab.complete(ok,ok?(wall?"wall_stop":"walk_stop"):"motion_out_of_range");
            }
            return;
        }
        if(p.horizontalCollision || (lab.plan.mode.equals("walk") && dx>=1.72)) {
            lab.controls.forward(false);
            lab.event("brake","collision",p.horizontalCollision,"dx",dx);
            if(wall!=p.horizontalCollision) { lab.complete(false,"unexpected_wall"); return; }
            braking=lab.elapsed();
        } else if(lab.elapsed()>42 || Math.abs(p.getZ()-lab.start[2])>.15) {
            lab.complete(false,"motion_guard");
        } else {
            lab.controls.look(-90,12);
            lab.controls.forward(true);
        }
    }
}
