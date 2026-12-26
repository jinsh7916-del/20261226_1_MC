package r3.mixin;

import net.minecraft.client.MinecraftClient;
import net.minecraft.client.Mouse;
import net.minecraft.client.render.RenderTickCounter;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.Redirect;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
import r3.Lab;
import r3.Tas;

@Mixin(MinecraftClient.class)
abstract class ClientHooks {
    // The exit packet can arrive while the last accepted input is still in
    // transit. Finish its single matching server tick before vanilla pauses.
    @Redirect(method="render", at=@At(value="INVOKE",
        target="Lnet/minecraft/client/gui/screen/Screen;isPauseScreen()Z"))
    private boolean r3PauseAfterExit(net.minecraft.client.gui.screen.Screen screen) {
        return !(screen instanceof net.minecraft.client.gui.screen.CreditsScreen && Tas.finishingPortalTick())
                && screen.isPauseScreen();
    }
    @Redirect(method="render", at=@At(value="INVOKE",
        target="Lnet/minecraft/client/render/RenderTickCounter;beginRenderTick(J)I"))
    private int r3Clock(RenderTickCounter counter, long now) {
        int ticks=counter.beginRenderTick(now);
        // An open screen otherwise retains a hit point interpolated using wall-clock time.
        if (Tas.controlled() && r3.FixedWorld.fenced()) counter.tickDelta=1.0F;
        // The end poem scrolls in Screen.render at lastFrameDuration. Its
        // independent recorder takes one 50 ms UI frame per swap, while the
        // integrated server and the player's input clock remain paused.
        if (Tas.controlled() && r3.FixedWorld.line() &&
                MinecraftClient.getInstance().currentScreen instanceof net.minecraft.client.gui.screen.CreditsScreen)
            counter.lastFrameDuration=Tas.poemDelta();
        return Tas.controlled()?1:ticks;
    }
    @Redirect(method="handleInputEvents", at=@At(value="INVOKE",
        target="Lnet/minecraft/client/Mouse;isCursorLocked()Z"))
    private boolean r3HeldMining(Mouse mouse) { return Tas.controlled() || mouse.isCursorLocked(); }
    @Redirect(method="handleInputEvents", at=@At(value="INVOKE",
        target="Lnet/minecraft/client/gui/screen/Screen;hasControlDown()Z"))
    private boolean r3Control() { return !Tas.enabled() && net.minecraft.client.gui.screen.Screen.hasControlDown(); }

    @Inject(method="tick", at=@At("HEAD"), cancellable=true)
    private void r3Tick(CallbackInfo ci) {
        MinecraftClient c=(MinecraftClient)(Object)this;
        if(Tas.enabled()) { if(!Tas.begin(c)) ci.cancel(); }
        else Lab.tick(c);
    }
    @Inject(method="tick", at=@At("RETURN"))
    private void r3Tail(CallbackInfo ci) { if(Tas.enabled()) Tas.end(); }
    @Inject(method="handleInputEvents", at=@At("HEAD"))
    private void r3Input(CallbackInfo ci) { if(Tas.enabled()) Tas.input(); else Lab.input(); }
    @Inject(method="render", at=@At(value="INVOKE",
            target="Lnet/minecraft/client/util/Window;swapBuffers()V"))
    private void r3Frame(boolean tick, CallbackInfo ci) { if(Tas.enabled()) Tas.frame(); else Lab.render(); }
    @Inject(method="onWindowFocusChanged", at=@At("HEAD"))
    private void r3Focus(boolean focused, CallbackInfo ci) {
        if(!focused) { if(Tas.enabled()) Tas.lostFocus(); else Lab.lostFocus(); }
    }
}
