package r3;

import net.minecraft.block.*;
import net.minecraft.client.MinecraftClient;
import net.minecraft.client.network.ClientPlayerEntity;
import net.minecraft.entity.Entity;
import net.minecraft.entity.LivingEntity;
import net.minecraft.entity.ItemEntity;
import net.minecraft.item.*;
import net.minecraft.util.hit.*;
import net.minecraft.util.math.*;
import net.minecraft.util.registry.Registry;
import java.util.*;
import static r3.Lab.fields;

/** All world and inventory samples are from the local client's replicated state. */
final class Observation {
    static int[] xyz(BlockPos p) { return new int[]{p.getX(),p.getY(),p.getZ()}; }
    static double[] xyz(Vec3d p) { return new double[]{p.x,p.y,p.z}; }
    static String block(BlockState s) { return Registry.BLOCK.getId(s.getBlock()).getPath(); }
    static String item(ItemStack s) { return Registry.ITEM.getId(s.getItem()).getPath(); }
    static String type(Entity e) { return Registry.ENTITY_TYPE.getId(e.getType()).getPath(); }

    static Map<String,Object> hit(MinecraftClient c) {
        HitResult r = c.crosshairTarget;
        if (r == null) return fields("type","NONE");
        Map<String,Object> m = fields("type",r.getType().name(),"point",xyz(r.getPos()));
        if (r.getType() == HitResult.Type.BLOCK) {
            BlockHitResult b = (BlockHitResult)r;
            m.put("pos",xyz(b.getBlockPos()));
            m.put("block",block(c.world.getBlockState(b.getBlockPos())));
            m.put("face",b.getSide().name());
        } else if (r.getType() == HitResult.Type.ENTITY) {
            Entity e = ((EntityHitResult)r).getEntity();
            m.put("id",e.getEntityId());
            m.put("entity",type(e));
        }
        return m;
    }

    static final class Ring {
        int frames, filled, portal, mask, centerMask;
        Ring(MinecraftClient c, Plan plan) {
            int i=0;
            for (Plan.Target t:plan.sequence) {
                BlockState s = c.world.getBlockState(t.frame);
                if (s.getBlock() == Blocks.END_PORTAL_FRAME) {
                    frames++;
                    if (s.get(EndPortalFrameBlock.EYE)) { filled++; mask |= 1 << i; }
                }
                i++;
            }
            for (int x=-1;x<=1;x++) for (int z=-1;z<=1;z++) {
                if (c.world.getBlockState(plan.center.add(x,0,z)).getBlock() == Blocks.END_PORTAL) {
                    portal++;
                    centerMask |= 1 << ((x+1)*3+z+1);
                }
            }
        }
    }

    static int total(ClientPlayerEntity p, Item item) {
        int n=0;
        for(int i=0;i<p.inventory.size();i++) {
            ItemStack stack = p.inventory.getStack(i);
            if(stack.getItem()==item) n+=stack.getCount();
        }
        return n;
    }

    static Map<String,Object> sample(MinecraftClient c, Plan plan, Ring ring) {
        ClientPlayerEntity p = c.player;
        List<Object> slots = new ArrayList<>(), entities = new ArrayList<>(), blocks = new ArrayList<>();
        for (int i=0;i<p.inventory.size();i++) {
            ItemStack s=p.inventory.getStack(i);
            if(!s.isEmpty()) slots.add(new Object[]{i,item(s),s.getCount(),s.getDamage()});
        }
        for (Entity e : c.world.getEntities(p,p.getBoundingBox().expand(12))) {
            Map<String,Object> info=fields("id",e.getEntityId(),"type",type(e),"feet",xyz(e.getPos()),"velocity",xyz(e.getVelocity()));
            if(e instanceof LivingEntity) {
                LivingEntity v=(LivingEntity)e;
                info.put("health",v.getHealth());
                info.put("baby",v.isBaby());
                info.put("main",item(v.getMainHandStack()));
                info.put("off",item(v.getOffHandStack()));
            } else if(e instanceof ItemEntity) {
                ItemStack st=((ItemEntity)e).getStack();
                info.put("item",item(st)); info.put("count",st.getCount());
            }
            entities.add(info);
        }
        BlockPos base = p.getBlockPos();
        for(int x=-2;x<=2;x++) for(int z=-2;z<=2;z++) for(int y=-1;y<=2;y++) {
            BlockState b = c.world.getBlockState(base.add(x,y,z));
            if(!b.isAir()) blocks.add(new Object[]{x,y,z,block(b)});
        }
        List<String> construction=new ArrayList<>();
        if(plan.construction!=null && c.world.getRegistryKey().getValue().toString().equals(plan.dimension))
            for(Plan.Leg leg:plan.construction) if(!leg.op.equals("walk"))
                construction.add(block(c.world.getBlockState(new BlockPos(Plan.vec(leg.point)))));
        ItemStack hand=p.getMainHandStack();
        return fields("source","client","world",plan.world,"worldTime",c.world.getTime(),
                "dimension",c.world.getRegistryKey().getValue().toString(),
                "mode",c.interactionManager.getCurrentGameMode().name(),
                "feet",xyz(p.getPos()),"eye",xyz(p.getCameraPosVec(1)),"velocity",xyz(p.getVelocity()),
                "yaw",p.yaw,"pitch",p.pitch,"health",p.getHealth(),"food",p.getHungerManager().getFoodLevel(),
                "construction",construction,"hurt",p.hurtTime,"focused",c.isWindowFocused(),
                "screen",c.currentScreen==null?"":c.currentScreen.getClass().getSimpleName(),
                "ground",p.isOnGround(),"collision",p.horizontalCollision,"selected",p.inventory.selectedSlot,
                "hand",item(hand),"count",hand.getCount(),"inventory",slots,"eyes",total(p,Items.ENDER_EYE),
                "hit",hit(c),"nearbyBlocks",blocks,"entities",entities,"frames",ring.frames,
                "filled",ring.filled,"mask",ring.mask,"portal",ring.portal,"centerMask",ring.centerMask);
    }
}
