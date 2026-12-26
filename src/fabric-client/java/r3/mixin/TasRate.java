package r3.mixin;

import net.minecraft.server.MinecraftServer;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.Constant;
import org.spongepowered.asm.mixin.injection.ModifyConstant;
import r3.Tas;

// Poll for permission more frequently. This never grants a tick.
@Mixin(MinecraftServer.class)
abstract class TasRate {
    @ModifyConstant(method="runServer", constant=@Constant(longValue=50L))
    private long r3Period(long period) { return Tas.controlled()?(r3.FixedWorld.observing() || r3.FixedWorld.line()?2L:5L):period; }
}
