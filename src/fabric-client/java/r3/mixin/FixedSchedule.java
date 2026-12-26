package r3.mixin;

import java.util.Comparator;
import net.minecraft.server.world.ServerTickScheduler;
import net.minecraft.world.ScheduledTick;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.*;
import r3.FixedWorld;

/** I/O completion order otherwise decides which of two distant saved fluid ticks runs first. */
@Mixin(ServerTickScheduler.class)
abstract class FixedSchedule {
    @Redirect(method="<init>",at=@At(value="INVOKE",target="Lnet/minecraft/world/ScheduledTick;getComparator()Ljava/util/Comparator;"))
    private <T> Comparator<ScheduledTick<T>> r3ChunkTieBreak() {
        Comparator<ScheduledTick<T>> vanilla=ScheduledTick.getComparator();
        if(!FixedWorld.randomized()) return vanilla;
        return Comparator.<ScheduledTick<T>>comparingLong(a->a.time)
            .thenComparing(a->a.priority)
            .thenComparingInt(a->a.pos.getX()>>4)
            .thenComparingInt(a->a.pos.getZ()>>4)
            .thenComparing(vanilla);
    }
}
