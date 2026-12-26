package r3.mixin;

import net.minecraft.entity.ItemEntity;
import net.minecraft.entity.ExperienceOrbEntity;
import net.minecraft.block.entity.AbstractFurnaceBlockEntity;
import net.minecraft.util.math.Vec3d;
import net.minecraft.world.World;
import net.minecraft.entity.passive.SquidEntity;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.*;
import r3.FixedWorld;
import r3.FixedRandom;

// Keep the real network ID. Only the low-speed movement phase and squid seed
// used an ID shared with client allocations and dependent on chunk I/O order.
@Mixin(ItemEntity.class)
abstract class FixedItemPhase {
    @Redirect(method="tick",at=@At(value="INVOKE",target="Lnet/minecraft/entity/ItemEntity;getEntityId()I"))
    private int r3Phase(ItemEntity item) {
        return FixedWorld.randomized() && !item.world.isClient ?
            item.getUuid().hashCode() & 0x7fffffff : item.getEntityId();
    }
}

@Mixin(SquidEntity.class)
abstract class FixedSquid {
    @Redirect(method="<init>",at=@At(value="INVOKE",target="Lnet/minecraft/entity/passive/SquidEntity;getEntityId()I"))
    private int r3Squid(SquidEntity squid) {
        return FixedWorld.randomized() && !squid.world.isClient ?
            squid.getUuid().hashCode() & 0x7fffffff : squid.getEntityId();
    }
}

@Mixin(ExperienceOrbEntity.class)
abstract class FixedOrb {
    @Redirect(method="tick",at=@At(value="INVOKE",target="Lnet/minecraft/entity/ExperienceOrbEntity;getEntityId()I"))
    private int r3Orb(ExperienceOrbEntity orb) {
        return FixedWorld.randomized() && !orb.world.isClient ?
            orb.getUuid().hashCode() & 0x7fffffff : orb.getEntityId();
    }
}

@Mixin(AbstractFurnaceBlockEntity.class)
abstract class FixedFurnace {
    @Redirect(method="dropExperience(Lnet/minecraft/world/World;Lnet/minecraft/util/math/Vec3d;IF)V",
            at=@At(value="INVOKE",target="Ljava/lang/Math;random()D"))
    private static double r3Fraction(World w,Vec3d pos,int count,float xp) {
        return FixedWorld.randomized() && !w.isClient ? FixedRandom.shared(w,"furnace").nextDouble() : Math.random();
    }
}
