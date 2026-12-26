package r3.mixin;

import net.minecraft.client.Mouse;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
import r3.Tas;

@Mixin(Mouse.class)
abstract class TasMouse {
    // Ignore desktop events, including wheel selection and real GUI clicks, between logical ticks.
    @Inject(method = {"onCursorPos", "onMouseButton", "onMouseScroll", "updateMouse"},
            at = @At("HEAD"), cancellable = true)
    private void tasMouse(CallbackInfo ci) {
        if (Tas.enabled()) ci.cancel();
    }
}
