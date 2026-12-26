package r3.mixin;

import java.util.function.BooleanSupplier;
import net.minecraft.server.integrated.IntegratedServer;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
import r3.Tas;

@Mixin(IntegratedServer.class)
abstract class TasServer {
    @Inject(method="tick", at=@At("HEAD"), cancellable=true)
    private void r3Permit(BooleanSupplier busy, CallbackInfo ci) {
        if(!Tas.serverBegin((IntegratedServer)(Object)this)) ci.cancel();
    }
    @Inject(method="tick", at=@At("RETURN"))
    private void r3Complete(BooleanSupplier busy, CallbackInfo ci) { Tas.serverEnd((IntegratedServer)(Object)this); }
}
