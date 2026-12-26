package r3.mixin;

import java.util.concurrent.Executor;
import java.util.function.BooleanSupplier;
import net.minecraft.server.world.ServerChunkManager;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.*;
import r3.FixedWorld;

@Mixin(ServerChunkManager.class)
abstract class FixedChunks {
    @ModifyVariable(method="<init>",at=@At("HEAD"),argsOnly=true,ordinal=0)
    private static Executor r3Worker(Executor vanilla) {
        return FixedWorld.randomized()?new FixedWorld.Serial():vanilla;
    }

    // Use a deterministic unload budget, not the time left on the rendering PC.
    @ModifyVariable(method="tick(Ljava/util/function/BooleanSupplier;)V",at=@At("HEAD"),argsOnly=true)
    private BooleanSupplier r3Budget(BooleanSupplier vanilla) {
        return FixedWorld.randomized()?()->true:vanilla;
    }
}
