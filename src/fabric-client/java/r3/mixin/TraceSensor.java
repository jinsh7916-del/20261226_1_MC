package r3.mixin;

import net.minecraft.entity.LivingEntity;
import net.minecraft.entity.ai.brain.sensor.Sensor;
import net.minecraft.server.world.ServerWorld;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.*;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
import r3.ServerTrace;

@Mixin(Sensor.class)
abstract class TraceSensor {
    @Inject(method="tick",at=@At(value="INVOKE",target="Lnet/minecraft/entity/ai/brain/sensor/Sensor;sense(Lnet/minecraft/server/world/ServerWorld;Lnet/minecraft/entity/LivingEntity;)V"))
    private void r3Sensed(ServerWorld world,LivingEntity entity,CallbackInfo ci) {
        ServerTrace.sense(entity,getClass().getSimpleName());
    }
}
