package r3;

import net.minecraft.block.*;
import net.minecraft.item.*;
import net.minecraft.client.network.ClientPlayerEntity;
import net.minecraft.util.math.*;
import net.minecraft.util.hit.*;
import net.minecraft.world.RayTraceContext;
import static r3.Observation.*;

/** Walk a surveyed construction path. Only visible full support faces are eligible. */
final class BuildGate implements Skill {
    final Session lab;
    final Controls keys;
    final ClientPlayerEntity p;
    int step,age,still,blocked,before;
    boolean jumped,aimed;
    long sent=-1;
    BuildGate(Session s) { lab=s; keys=s.controls; p=s.c.player; }
    void next() {
        keys.release();
        lab.event("built_step","index",step,"feet",xyz(p.getPos()),"ticks",age);
        step++; age=still=blocked=0; jumped=aimed=false; sent=-1;
    }
    public void step(Ring ring) {
        if(step==lab.plan.construction.size()) { lab.complete(true,"gate_ready"); return; }
        Plan.Leg leg=lab.plan.construction.get(step);
        if(age++==0) lab.event("construction","index",step,"op",leg.op,"point",leg.point,"feet",xyz(p.getPos()));
        if(age>90 || p.getY()<41 || p.isOnFire() || p.getHealth()<8) { lab.complete(false,"build_guard_"+step); return; }
        if(leg.op.equals("walk")) { walk(leg.point); return; }
        BlockPos pos=new BlockPos(Plan.vec(leg.point));
        boolean pillar=leg.op.equals("pillar");
        Block b=leg.op.equals("obsidian")?Blocks.OBSIDIAN:Blocks.COBBLESTONE;
        Item item=b.asItem();
        BlockState state=lab.c.world.getBlockState(pos);
        if(sent>=0) {
            if(lab.tick-sent>lab.plan.confirmTicks) { lab.complete(false,"build_timeout_"+step); return; }
            if(lab.tick-sent>=3 && state.getBlock()==b && total(p,item)==before-1 && p.isOnGround()
                    && (!pillar || Math.abs(p.getY()-pos.getY()-1)<.02)) {
                lab.event("placed","index",step,"pos",xyz(pos),"block",block(state),"after",total(p,item));
                next();
            }
            return;
        }
        if(!state.isAir()) { lab.complete(false,"occupied_"+step+"_"+block(state)); return; }
        if(!lab.equip(item)) return;
        HitResult h=lab.c.crosshairTarget;
        if(!aimed || h==null || h.getType()!=HitResult.Type.BLOCK || !matches((BlockHitResult)h,pos,pillar)) {
            if(jumped || age>18) { lab.complete(false,"face_unconfirmed_"+step); return; }
            Vec3d point=pillar?Vec3d.ofBottomCenter(pos):visible(pos);
            if(point==null) { lab.complete(false,"no_support_"+step); return; }
            keys.aim(point); aimed=true; return;
        }
        if(pillar) {
            if(!jumped) { keys.jump(true); jumped=true; return; }
            keys.jump(false);
            if(p.getY()<pos.getY()+1.015) return;
        }
        if(p.getBoundingBox().intersects(new Box(pos))) { lab.complete(false,"body_in_way_"+step); return; }
        before=total(p,item);
        lab.event("place_gate","index",step,"pos",xyz(pos),"hand",item(p.getMainHandStack()),
                  "before",before,"hit",hit(lab.c),"feet",xyz(p.getPos()));
        keys.use(); sent=lab.tick;
    }
    boolean matches(BlockHitResult h,BlockPos pos,boolean upOnly) {
        return h.getBlockPos().offset(h.getSide()).equals(pos) && (!upOnly || h.getSide()==Direction.UP)
            && h.getPos().distanceTo(p.getCameraPosVec(1))<4.49;
    }
    Vec3d visible(BlockPos pos) {
        Vec3d eye=p.getCameraPosVec(1);
        double[] offsets={0,.31,-.31,.445,-.445};
        for(Direction face:Direction.values()) {
            BlockPos support=pos.offset(face.getOpposite());
            BlockState state=lab.c.world.getBlockState(support);
            if(!state.isFullCube(lab.c.world,support)) continue;
            Vec3d normal=new Vec3d(face.getOffsetX(),face.getOffsetY(),face.getOffsetZ());
            Vec3d center=Vec3d.ofCenter(support).add(normal.multiply(.5));
            if(eye.subtract(center).dotProduct(normal)<.03) continue;
            for(double a:offsets) for(double v:offsets) {
                Vec3d q=center.add(face.getOffsetX()==0?a:0,face.getOffsetY()==0?v:0,
                                   face.getOffsetZ()!=0?0:face.getOffsetX()!=0?a:v);
                if(eye.distanceTo(q)>4.43) continue;
                BlockHitResult ray=lab.c.world.rayTrace(new RayTraceContext(eye,q.add(q.subtract(eye).multiply(.005)),
                     RayTraceContext.ShapeType.OUTLINE,RayTraceContext.FluidHandling.NONE,p));
                if(ray.getType()==HitResult.Type.BLOCK && ray.getBlockPos().equals(support) && ray.getSide()==face) return q;
            }
        }
        return null;
    }
    void walk(double[] point) {
        double dx=point[0]-p.getX(),dz=point[2]-p.getZ();
        double d=Math.hypot(dx,dz),speed=Math.hypot(p.getVelocity().x,p.getVelocity().z);
        if(p.horizontalCollision) blocked++; else blocked=0;
        if(blocked>12) { lab.complete(false,"blocked_"+step); return; }
        if(!jumped && p.isOnGround() && point[1]>p.getY()+.5) { keys.jump(true); jumped=true; }
        else keys.jump(false);
        if(d<.135 && p.isOnGround() && speed<.006) {
            keys.forward(false);
            if(++still>=2) {
                if(Math.abs(point[1]-p.getY())>.05) lab.complete(false,"height_"+step);
                else next();
            }
            return;
        }
        still=0;
        double projected=d==0?0:(p.getVelocity().x*dx+p.getVelocity().z*dz)/d;
        boolean go=d>.118 && d>projected*(p.isOnGround()?2.2:3.2)+.095;
        if(go) keys.look((float)Math.toDegrees(Math.atan2(-dx,dz)),20);
        keys.forward(go);
    }
}
