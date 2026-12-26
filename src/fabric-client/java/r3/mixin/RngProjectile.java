package r3.mixin;

import java.util.Random;
import net.minecraft.entity.Entity;
import net.minecraft.entity.projectile.ProjectileEntity;
import net.minecraft.entity.projectile.thrown.EnderPearlEntity;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Unique;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.Redirect;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
import r3.FixedRandom;
import r3.FixedWorld;

/** Observe the three original calls once each. setProperties includes the shooter's motion. */
@Mixin(ProjectileEntity.class)
abstract class RngProjectile {
    @Unique private double[] r3Samples;
    @Unique private int r3Index;

    @Redirect(method="setVelocity(DDDFF)V", at=@At(value="INVOKE", target="Ljava/util/Random;nextGaussian()D"), require=3)
    private double r3Gaussian(Random rng) {
        double value = rng.nextGaussian();
        Entity e = (Entity)(Object)this;
        if (FixedWorld.observing() && !e.world.isClient && e instanceof EnderPearlEntity) {
            if (r3Samples == null) r3Samples = new double[3];
            r3Samples[r3Index++ % 3] = value;
        }
        return value;
    }

    @Inject(method="setProperties", at=@At("RETURN"))
    private void r3Thrown(Entity shooter, float pitch, float yaw, float roll, float speed, float divergence, CallbackInfo ci) {
        if (r3Samples != null) FixedRandom.pearl((Entity)(Object)this, r3Samples);
    }
}
