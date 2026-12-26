package r3.mixin;

import net.minecraft.entity.ai.pathing.EntityNavigation;
import net.minecraft.entity.ai.pathing.SwimNavigation;
import net.minecraft.world.World;
import net.minecraft.entity.mob.MobEntity;
import net.minecraft.util.Util;
import org.spongepowered.asm.mixin.*;
import org.spongepowered.asm.mixin.injection.*;
import r3.FixedWorld;

@Mixin(EntityNavigation.class)
abstract class FixedNavigation {
    @Shadow @Final protected MobEntity entity;
    @Redirect(method="checkTimeouts",at=@At(value="INVOKE",target="Lnet/minecraft/util/Util;getMeasuringTimeMs()J"),require=2)
    private long r3PathClock() {
        return FixedWorld.randomized() && !entity.world.isClient ? entity.world.getTime()*50L : Util.getMeasuringTimeMs();
    }
}

@Mixin(SwimNavigation.class)
abstract class FixedSwimNavigation extends EntityNavigation {
    protected FixedSwimNavigation(MobEntity mob,World world) { super(mob,world); }
    @Redirect(method="checkTimeouts",at=@At(value="INVOKE",target="Lnet/minecraft/util/Util;getMeasuringTimeMs()J"),require=2)
    private long r3SwimClock() {
        return FixedWorld.randomized() && !world.isClient ? world.getTime()*50L : Util.getMeasuringTimeMs();
    }
}
