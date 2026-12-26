package r3.mixin;

import net.minecraft.entity.Entity;
import net.minecraft.entity.player.PlayerEntity;
import net.minecraft.util.math.Vec3d;
import org.spongepowered.asm.mixin.*;
import org.spongepowered.asm.mixin.injection.*;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
import r3.FixedWorld;
import r3.ServerTrace;

@Mixin(Entity.class)
abstract class TracePush {
    @Unique private Vec3d r3Before;
    @Inject(method="pushAwayFrom",at=@At("HEAD"))
    private void r3BeforePush(Entity other,CallbackInfo ci) {
        Entity self=(Entity)(Object)this;
        if(FixedWorld.observing() && !self.world.isClient && (self instanceof PlayerEntity || other instanceof PlayerEntity))
            r3Before=(self instanceof PlayerEntity?self:other).getVelocity();
    }
    @Inject(method="pushAwayFrom",at=@At("RETURN"))
    private void r3AfterPush(Entity other,CallbackInfo ci) {
        if(r3Before!=null) {
            ServerTrace.push((Entity)(Object)this,other,r3Before);
            r3Before=null;
        }
    }
}
