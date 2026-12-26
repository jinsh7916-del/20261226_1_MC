package r3;

import net.minecraft.client.MinecraftClient;
import net.minecraft.client.options.*;
import net.minecraft.util.math.*;
import java.util.*;
import static r3.Observation.xyz;

/** Client input only. Vanilla still handles raycast, cooldowns, packets and movement physics. */
final class Controls {
    private final Lab lab;
    private final MinecraftClient c;
    private final Set<KeyBinding> held=new LinkedHashSet<>();
    Controls(Lab l) { lab=l; c=l.c; }

    void hold(KeyBinding k,boolean down) {
        if(down==held.contains(k)) return;
        k.setPressed(down);
        if(down) held.add(k); else held.remove(k);
        lab.event("key","key",k.getTranslationKey(),"down",down);
    }
    void forward(boolean down) { hold(c.options.keyForward,down); }
    void jump(boolean down) { hold(c.options.keyJump,down); }
    void release() {
        for(KeyBinding k:held) k.setPressed(false);
        held.clear();
    }
    boolean released() {
        return held.isEmpty() && !c.options.keyForward.isPressed() && !c.options.keyUse.isPressed()
                && !c.options.keyJump.isPressed() && !c.options.keyAttack.isPressed()
                && !c.options.keySneak.isPressed() && !c.options.keyBack.isPressed();
    }
    void tap(KeyBinding k) {
        if(k.isPressed() || !k.getDefaultKey().getTranslationKey().equals(k.getBoundKeyTranslationKey()))
            throw new IllegalStateException("unsafe_key_"+k.getTranslationKey());
        KeyBinding.onKeyPressed(k.getDefaultKey());
        lab.event("tap","key",k.getTranslationKey());
    }
    void select(int index) { tap(c.options.keysHotbar[index]); }
    void use() { tap(c.options.keyUse); }

    void look(float yaw,float pitch) {
        if(!Float.isFinite(yaw) || !Float.isFinite(pitch)) throw new IllegalArgumentException("bad_angle");
        c.player.yaw+=MathHelper.wrapDegrees(yaw-c.player.yaw);
        c.player.pitch=MathHelper.clamp(pitch,-90,90);
    }
    void aim(Vec3d target) {
        Vec3d d=target.subtract(c.player.getCameraPosVec(1));
        double h=Math.hypot(d.x,d.z);
        look(h<1e-7?c.player.yaw:(float)Math.toDegrees(Math.atan2(-d.x,d.z)),
             (float)-Math.toDegrees(Math.atan2(d.y,h)));
        lab.event("aim","point",xyz(target),"yaw",c.player.yaw,"pitch",c.player.pitch,"distance",d.length());
    }
}
