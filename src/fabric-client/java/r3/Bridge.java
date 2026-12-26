package r3;

import net.minecraft.block.Blocks;
import net.minecraft.client.network.ClientPlayerEntity;
import net.minecraft.item.Items;
import net.minecraft.util.hit.*;
import net.minecraft.util.math.*;
import static r3.Observation.*;

/** A short eastbound sneak bridge, with an observed edge before every placement. */
final class Bridge implements Skill {
    final Session lab;
    final Controls keys;
    final BlockPos start;
    int index,still;
    long sent=-1;
    Bridge(Session l) { lab=l; keys=l.controls; start=new BlockPos(Plan.vec(l.start)).down(); }
    public void step(Ring ring) {
        ClientPlayerEntity p=lab.c.player;
        if(!p.isOnGround() || Math.abs(p.getY()-lab.start[1])>.02 || Math.abs(p.getZ()-lab.start[2])>.15) {
            lab.complete(false,"bridge_off_line"); return;
        }
        BlockPos support=start.add(index,0,0), target=support.east();
        if(sent>=0) {
            if(lab.tick-sent>=4 && lab.c.world.getBlockState(target).getBlock()==Blocks.COBBLESTONE
                    && total(p,Items.COBBLESTONE)==lab.before(Items.COBBLESTONE)-1-index) {
                lab.event("bridge_block","pos",xyz(target),"feet",xyz(p.getPos()));
                sent=-1; index++; still=0;
                if(index==3) lab.complete(true,"bridge_confirmed");
            } else if(lab.tick-sent>lab.plan.confirmTicks) lab.complete(false,"bridge_timeout");
            return;
        }
        if(!lab.equip(Items.COBBLESTONE)) return;
        if(!lab.c.world.getBlockState(target).isAir()) {
            lab.complete(false,"bridge_precondition"); return;
        }
        keys.hold(lab.c.options.keySneak,true);
        if(!p.isSneaking()) return;
        if(p.getX()<target.getX()+.11) {
            keys.look(90,76);
            keys.hold(lab.c.options.keyBack,true);
            return;
        }
        keys.hold(lab.c.options.keyBack,false);
        if(Math.abs(p.getVelocity().x)>.006) return;
        if(still++==0) { keys.aim(Vec3d.ofCenter(support).add(.5,.2,0)); return; }
        HitResult r=lab.c.crosshairTarget;
        if(r==null || r.getType()!=HitResult.Type.BLOCK || !((BlockHitResult)r).getBlockPos().equals(support)
                || ((BlockHitResult)r).getSide()!=Direction.EAST) {
            lab.complete(false,"bridge_face"); return;
        }
        lab.event("bridge_place","pos",xyz(target),"hit",hit(lab.c));
        keys.use(); sent=lab.tick;
    }
}
