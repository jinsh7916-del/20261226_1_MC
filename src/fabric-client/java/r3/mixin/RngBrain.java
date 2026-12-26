package r3.mixin;

import com.mojang.serialization.Dynamic;
import java.util.Collections;
import java.util.List;
import java.util.Random;
import net.minecraft.entity.LivingEntity;
import net.minecraft.entity.ai.brain.Brain;
import net.minecraft.entity.ai.brain.sensor.Sensor;
import net.minecraft.entity.ai.brain.task.WanderIndoorsTask;
import net.minecraft.entity.passive.VillagerEntity;
import net.minecraft.server.world.ServerWorld;
import net.minecraft.util.collection.WeightedList;
import org.spongepowered.asm.mixin.Final;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.Redirect;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
import r3.FixedRandom;
import r3.FixedWorld;

@Mixin(LivingEntity.class)
abstract class RngLiving {
    @Shadow protected abstract Brain<?> deserializeBrain(Dynamic<?> data);

    @Redirect(method="<init>", at=@At(value="INVOKE", target="Ljava/lang/Math;random()D"), require=3)
    private double r3Appearance() {
        return FixedRandom.livingAngle((LivingEntity)(Object)this);
    }

    @Redirect(method={"<init>", "readCustomDataFromTag"}, at=@At(value="INVOKE",
            target="Lnet/minecraft/entity/LivingEntity;deserializeBrain(Lcom/mojang/serialization/Dynamic;)Lnet/minecraft/entity/ai/brain/Brain;"), require=2)
    private Brain<?> r3MakeBrain(LivingEntity entity, Dynamic<?> data) {
        if (!FixedWorld.randomized()) return deserializeBrain(data);
        FixedRandom.enter(entity);
        try { return deserializeBrain(data); }
        finally { FixedRandom.leave(entity); }
    }
}

@Mixin(VillagerEntity.class)
abstract class RngVillager {
    @Redirect(method="reinitializeBrain", at=@At(value="INVOKE",
            target="Lnet/minecraft/entity/ai/brain/Brain;copy()Lnet/minecraft/entity/ai/brain/Brain;"))
    private Brain<?> r3CopyBrain(Brain<?> original) {
        if (!FixedWorld.randomized()) return original.copy();
        VillagerEntity owner = (VillagerEntity)(Object)this;
        FixedRandom.enter(owner);
        try { return original.copy(); }
        finally { FixedRandom.leave(owner); }
    }
}

@Mixin(Sensor.class)
abstract class RngSensor {
    @Redirect(method="<init>(I)V", at=@At(value="INVOKE", target="Ljava/util/Random;nextInt(I)I"))
    private int r3SenseTimer(Random original, int bound) {
        return FixedRandom.brainSource(original, "sensor").nextInt(bound);
    }
}

@Mixin(Brain.class)
abstract class RngBrain {
    @Inject(method="tick", at=@At("HEAD"))
    private void r3BrainStart(ServerWorld world, LivingEntity entity, CallbackInfo ci) {
        if (FixedWorld.randomized()) FixedRandom.enter(entity);
    }

    @Inject(method="tick", at=@At("RETURN"))
    private void r3BrainEnd(ServerWorld world, LivingEntity entity, CallbackInfo ci) {
        if (FixedWorld.randomized()) FixedRandom.leave(entity);
    }
}

@Mixin(WeightedList.class)
abstract class RngWeighted {
    @Shadow @Final private Random random;

    @Redirect(method="shuffle()Lnet/minecraft/util/collection/WeightedList;", at=@At(value="FIELD",
            target="Lnet/minecraft/util/collection/WeightedList;random:Ljava/util/Random;"))
    private Random r3Weighted(WeightedList<?> self) {
        return FixedRandom.brainSource(random, "weights");
    }
}

@Mixin(WanderIndoorsTask.class)
abstract class RngIndoors {
    @Redirect(method="run", at=@At(value="INVOKE", target="Ljava/util/Collections;shuffle(Ljava/util/List;)V"))
    private void r3Indoors(List<?> candidates) {
        Random source = FixedRandom.brainSource(null, "indoors");
        if (source == null) Collections.shuffle(candidates);
        else Collections.shuffle(candidates, source);
    }
}
