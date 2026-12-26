package r3;

import net.minecraft.block.Blocks;
import net.minecraft.client.MinecraftClient;
import net.minecraft.item.Items;
import net.minecraft.util.hit.*;
import net.minecraft.util.math.*;
import java.util.*;
import static r3.Observation.*;

/** Ignite the portal underfoot and wait for the actual client world transition. */
final class PortalTravel implements Skill {
    private final Session lab;
    private final MinecraftClient c;
    private final boolean outbound;
    private int durability;
    private final BlockPos origin;
    private final String target;
    private long issued=-1;
    private boolean aimed, lit;

    PortalTravel(Session lab) {
        this.lab=lab; c=lab.c; outbound=lab.dimension("minecraft:overworld");
        origin=new BlockPos(Plan.vec(outbound?lab.start:lab.plan.gateFeet));
        target=outbound?"minecraft:the_nether":"minecraft:overworld";
        if(outbound) {
            issued=lab.tick;
            lab.host.destination=target; lit=true;
            lab.event("contact","feet",xyz(c.player.getPos()));
        }
    }

    public void step(Ring r) {
        if(issued<0) {
            if(!lab.equip(Items.FLINT_AND_STEEL)) return;
            if(!aimed) {
                aimed=true;
                durability=c.player.getMainHandStack().getDamage();
                for(int[] b:lab.plan.routeFrame) {
                    if(c.world.getBlockState(Plan.block(b)).getBlock()!=Blocks.OBSIDIAN) {
                        lab.complete(false,"incomplete_source_frame"); return;
                    }
                }
                if(!c.world.getBlockState(origin).isAir()) { lab.complete(false,"source_obstructed"); return; }
                lab.controls.aim(Vec3d.ofBottomCenter(origin));
                return;
            }
            if(lab.elapsed()<3) return;
            if(c.player.getMainHandStack().getItem()!=Items.FLINT_AND_STEEL || c.crosshairTarget==null
                    || c.crosshairTarget.getType()!=HitResult.Type.BLOCK
                    || !((BlockHitResult)c.crosshairTarget).getBlockPos().equals(origin.down())
                    || ((BlockHitResult)c.crosshairTarget).getSide()!=Direction.UP) {
                lab.complete(false,"ignition_guard"); return;
            }
            lab.event("ignite","feet",xyz(c.player.getPos()),"hit",hit(c));
            lab.controls.use();
            issued=lab.tick;
            return;
        }
        if(lab.tick-issued>190) { lab.complete(false,"portal_timeout"); return; }
        if(!lit) {
            if(c.world.getBlockState(origin).getBlock()==Blocks.NETHER_PORTAL && (c.player.getMainHandStack().isEmpty() || c.player.getMainHandStack().getDamage()==durability+1)) {
                lit=true; lab.host.destination=target;
                lab.event("lit","feet",xyz(c.player.getPos()),"damage",c.player.getMainHandStack().getDamage());
                lab.controls.look(c.player.yaw,12);
            } else if(lab.tick-issued>lab.plan.confirmTicks) lab.complete(false,"ignition_timeout");
            return;
        }
        if(!lab.dimension(target) || !c.player.isOnGround()) return;
        List<int[]> blocks=new ArrayList<>();
        BlockPos p=c.player.getBlockPos();
        int x=Integer.MAX_VALUE,y=x,z=x, maxX=Integer.MIN_VALUE,maxZ=maxX;
        for(int i=-4;i<=4;i++) for(int j=-3;j<=3;j++) for(int k=-4;k<=4;k++) {
            BlockPos b=p.add(i,j,k);
            if(c.world.getBlockState(b).getBlock()!=Blocks.NETHER_PORTAL) continue;
            blocks.add(xyz(b));
            x=Math.min(x,b.getX()); y=Math.min(y,b.getY()); z=Math.min(z,b.getZ());
            maxX=Math.max(maxX,b.getX()); maxZ=Math.max(maxZ,b.getZ());
        }
        if(blocks.size()!=6 || maxX-x+maxZ-z!=1) return;
        int[] anchor={x,y,z};
        String axis=maxX==x?"z":"x";
        lab.event("destination","feet",xyz(c.player.getPos()),"dimension",target,"anchor",anchor,
                  "axis",axis,"blocks",blocks,outbound?"ticksFromStationaryContact":"ticksFromIgnition",lab.tick-issued);
        lab.host.currentDimension=target;
        lab.host.destination=null;
        if(!Arrays.equals(anchor,lab.plan.expectedAnchor) || !axis.equals("z")) {
            lab.complete(false,"unplanned_exit"); return;
        }
        lab.complete(true,outbound?"first_nether_entry":"returned");
    }
}
