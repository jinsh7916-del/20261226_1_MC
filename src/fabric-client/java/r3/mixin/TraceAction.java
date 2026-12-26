package r3.mixin;

import net.minecraft.network.packet.c2s.play.*;
import net.minecraft.server.network.ServerPlayNetworkHandler;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.*;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
import r3.FixedWorld;
import r3.ServerTrace;

@Mixin(ServerPlayNetworkHandler.class)
abstract class TraceAction {
    // RETURN is on the server thread. Network-thread invocations throw OffThreadException.
    @Inject(method="onPlayerAction",at=@At("RETURN"))
    private void r3Dig(PlayerActionC2SPacket packet,CallbackInfo ci) {
        if(FixedWorld.observing()) ServerTrace.action(packet.getAction().name(),packet.getPos(),packet.getDirection());
    }
    @Inject(method="onPlayerInteractBlock",at=@At("RETURN"))
    private void r3Use(PlayerInteractBlockC2SPacket packet,CallbackInfo ci) {
        if(FixedWorld.observing()) {
            var hit=packet.getBlockHitResult();
            ServerTrace.action("USE",hit.getBlockPos(),hit.getSide());
        }
    }
}
