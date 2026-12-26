package r3.mixin;

import net.minecraft.client.Keyboard;
import org.lwjgl.glfw.GLFW;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
import r3.Tas;

@Mixin(Keyboard.class)
abstract class TasKeyboard {
    @Inject(method = "onKey", at = @At("HEAD"), cancellable = true)
    private void tasKey(long window, int key, int scanCode, int action, int modifiers, CallbackInfo ci) {
        if (!Tas.enabled()) return;
        if (key == GLFW.GLFW_KEY_F8 && action == GLFW.GLFW_PRESS) Tas.emergency = true;
        ci.cancel();
    }

    @Inject(method = "onChar", at = @At("HEAD"), cancellable = true)
    private void tasChar(CallbackInfo ci) {
        if (Tas.enabled()) ci.cancel();
    }
}
