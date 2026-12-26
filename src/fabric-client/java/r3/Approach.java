package r3;

import net.minecraft.block.Blocks;
import net.minecraft.block.DoorBlock;
import net.minecraft.block.BlockState;
import net.minecraft.screen.GenericContainerScreenHandler;
import net.minecraft.screen.slot.SlotActionType;
import net.minecraft.client.network.ClientPlayerEntity;
import net.minecraft.item.Items;
import net.minecraft.util.hit.*;
import net.minecraft.util.math.*;
import static r3.Observation.*;

/** Execute one ordered list of observable waypoints, then hand off to FillFrames. */
final class Approach implements Skill {
    final Session lab;
    final Controls keys;
    private int index, age, still, blocked;
    private boolean launched, placed;
    private int blocksBefore;
    private int usedAt=-1, pearlSlot=-1, transferAt=-1;

    Approach(Session l) { lab=l; keys=l.controls; if(l.name.equals("continue")) index=l.plan.lootEnd+1; }
    private void next() {
        keys.jump(false); keys.forward(false);
        lab.event("arrived","leg",index,"feet",xyz(lab.c.player.getPos()),"ticks",age);
        age=still=blocked=0;
        usedAt=-1;
        launched=placed=false;
        index++;
    }
    public void step(Ring ring) {
        if(index==(lab.name.equals("loot")?lab.plan.lootEnd:lab.plan.legs.size())) {
            lab.complete(true,"positioned"); return;
        }
        Plan.Leg leg=lab.plan.legs.get(index);
        if(age++==0) lab.event("leg","leg",index,"op",leg.op,"point",leg.point);
        if(age>120) { lab.complete(false,"leg_timeout_"+index); return; }
        switch(leg.op) {
            case "walk": travel(leg.point,false); break;
            case "jump": travel(leg.point,true); break;
            case "pillar": pillar(leg.point); break;
            case "door": door(leg.point); break;
            case "loot": loot(leg.point); break;
            default: lab.complete(false,"unknown_leg_"+index);
        }
    }
    private boolean useBlock(BlockPos pos,Vec3d aim,String action) {
        // The block handles the click. Avoid a placeable block or throwable on a miss.
        if(lab.c.player.getMainHandStack().getItem()!=Items.FLINT_AND_STEEL
                && !lab.equip(Items.AIR)) return false;
        if(!launched) {
            launched=true; keys.aim(aim);
            return false;
        }
        HitResult hit=lab.c.crosshairTarget;
        if(hit==null || hit.getType()!=HitResult.Type.BLOCK
            || !((BlockHitResult)hit).getBlockPos().equals(pos)) {
            lab.complete(false,action+"_aim"); return false;
        }
        lab.event(action,"hit",hit(lab.c),"feet",xyz(lab.c.player.getPos()));
        keys.use();
        usedAt=age;
        return true;
    }
    private void door(double[] point) {
        BlockPos lower=new BlockPos(Plan.vec(point));
        BlockState b=lab.c.world.getBlockState(lower);
        if(b.getBlock()!=Blocks.OAK_DOOR) { lab.complete(false,"wrong_door"); return; }
        if(b.get(DoorBlock.OPEN)) {
            if(usedAt<0 || age-usedAt>=3) {
                lab.event("door_open","pos",xyz(lower));
                next();
            }
        } else if(usedAt<0) useBlock(lower.up(),Vec3d.ofCenter(lower.up()),"open_door");
        else if(age-usedAt>lab.plan.confirmTicks) lab.complete(false,"door_timeout");
    }
    private void loot(double[] point) {
        ClientPlayerEntity p=lab.c.player;
        if(usedAt<0) {
            if(total(p,Items.ENDER_PEARL)!=lab.before(Items.ENDER_PEARL) || total(p,Items.ENDER_EYE)!=lab.before(Items.ENDER_EYE)) {
                lab.complete(false,"loot_baseline"); return;
            }
            if(useBlock(Plan.block(lab.plan.chest),Plan.vec(point),"open_chest")) lab.host.awaitingChest=true;
            return;
        }
        if(!(p.currentScreenHandler instanceof GenericContainerScreenHandler)) {
            if(age-usedAt>lab.plan.confirmTicks || pearlSlot!=-1) lab.complete(false,"chest_closed");
            return;
        }
        GenericContainerScreenHandler box=(GenericContainerScreenHandler)p.currentScreenHandler;
        if(box.getInventory().size()!=27) { lab.complete(false,"wrong_chest"); return; }
        if(pearlSlot<0) {
            for(int i=0;i<27;i++) {
                if(box.getSlot(i).getStack().getItem()==Items.ENDER_PEARL && box.getSlot(i).getStack().getCount()==1) {
                    pearlSlot=i;
                    lab.event("chest_open","pearlSlot",i,"syncId",box.syncId);
                    break;
                }
            }
            if(age-usedAt>lab.plan.confirmTicks) lab.complete(false,"missing_pearl");
        } else if(transferAt<0 && age-usedAt>=12) {
            if(box.getSlot(pearlSlot).getStack().getItem()!=Items.ENDER_PEARL) {
                lab.complete(false,"chest_changed"); return;
            }
            lab.c.interactionManager.clickSlot(box.syncId,pearlSlot,0,SlotActionType.QUICK_MOVE,p);
            transferAt=age;
            lab.event("quick_move","slot",pearlSlot);
        } else if(transferAt>=0 && age-transferAt>=6) {
            if(!box.getSlot(pearlSlot).getStack().isEmpty() || total(p,Items.ENDER_PEARL)!=lab.before(Items.ENDER_PEARL)+1
                    || total(p,Items.ENDER_EYE)!=lab.before(Items.ENDER_EYE)) { lab.complete(false,"transfer_failed"); return; }
            lab.event("looted","pearls",total(p,Items.ENDER_PEARL),"eyes",total(p,Items.ENDER_EYE));
            p.closeHandledScreen();
            lab.host.awaitingChest=false;
            next();
        }
    }
    private void travel(double[] point,boolean jump) {
        ClientPlayerEntity p=lab.c.player;
        double dx=point[0]-p.getX(), dz=point[2]-p.getZ();
        double dist=Math.hypot(dx,dz), speed=Math.hypot(p.getVelocity().x,p.getVelocity().z);
        if(p.horizontalCollision) blocked++; else blocked=0;
        if(blocked>=4) { lab.complete(false,"obstacle_"+index); return; }
        if(jump && !launched) {
            if(!p.isOnGround()) return;
            keys.jump(true);
            launched=true;
        } else keys.jump(false);
        if(dist<.13 && p.isOnGround() && speed<.006) {
            keys.forward(false);
            if(++still>=2) {
                if(Math.abs(p.getY()-point[1])>.045) lab.complete(false,"wrong_height_"+index);
                else next();
            }
            return;
        }
        still=0;
        double projected=dist==0?0:(p.getVelocity().x*dx+p.getVelocity().z*dz)/dist;
        boolean advance=dist>.118 && dist>projected*(p.isOnGround()?2.20:3.20)+.095;
        if(advance) keys.look((float)Math.toDegrees(Math.atan2(-dx,dz)),jump?20:13);
        keys.forward(advance);
    }
    private void pillar(double[] target) {
        ClientPlayerEntity p=lab.c.player;
        BlockPos pos=new BlockPos(target[0],target[1]-1,target[2]);
        if(placed) {
            if(p.isOnGround() && Math.abs(p.getY()-target[1])<.01
                    && lab.c.world.getBlockState(pos).getBlock()==Blocks.COBBLESTONE
                    && total(p,Items.COBBLESTONE)==blocksBefore-1) next();
            else if(age>25) lab.complete(false,"pillar_unconfirmed");
            return;
        }
        if(!lab.equip(Items.COBBLESTONE)) return;
        if(usedAt<0) {
            blocksBefore=total(p,Items.COBBLESTONE); usedAt=age;
            keys.aim(Vec3d.ofBottomCenter(pos));
            return;
        }
        if(p.getMainHandStack().getItem()!=Items.COBBLESTONE) { lab.complete(false,"missing_block"); return; }
        HitResult r=lab.c.crosshairTarget;
        if(r==null || r.getType()!=HitResult.Type.BLOCK || !((BlockHitResult)r).getBlockPos().equals(pos.down())
                || ((BlockHitResult)r).getSide()!=Direction.UP) { lab.complete(false,"pillar_aim"); return; }
        if(!launched) { keys.jump(true); launched=true; return; }
        keys.jump(false);
        if(p.getY()>target[1]+.015) {
            lab.event("place","block","cobblestone","pos",xyz(pos),"hit",hit(lab.c));
            keys.use();
            placed=true;
        } else if(age-usedAt>12) lab.complete(false,"pillar_jump_failed");
    }
}
