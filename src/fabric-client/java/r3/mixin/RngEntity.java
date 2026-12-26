package r3.mixin;

import java.util.Optional;
import java.util.Random;
import net.minecraft.entity.Entity;
import net.minecraft.entity.EntityType;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.world.SpawnHelper;
import net.minecraft.world.World;
import net.minecraft.world.WorldAccess;
import net.minecraft.world.biome.Biome;
import org.spongepowered.asm.mixin.Final;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Redirect;
import r3.FixedRandom;
import r3.FixedWorld;

@Mixin(Entity.class)
abstract class RngEntity implements FixedRandom.Holder {
    @Shadow @Final protected Random random;
    @Override public Random r3Random() { return random; }

    // Before the base class generates a UUID, ItemEntity assigns velocity, or any subclass reads random.
    @Redirect(method="<init>", at=@At(value="NEW", target="()Ljava/util/Random;"))
    private Random r3NewRandom(EntityType<?> type, World world) {
        return FixedRandom.newEntity(type, world);
    }
}

@Mixin(EntityType.class)
abstract class RngEntityType {
    @Redirect(method="loadEntityFromTag", at=@At(value="INVOKE", target="Lnet/minecraft/entity/EntityType;getEntityFromTag(Lnet/minecraft/nbt/CompoundTag;Lnet/minecraft/world/World;)Ljava/util/Optional;"))
    private static Optional<Entity> r3Loaded(CompoundTag tag, World world) {
        if (!FixedWorld.randomized() || world.isClient || !tag.containsUuid("UUID"))
            return EntityType.getEntityFromTag(tag, world);
        return FixedRandom.at("nbt/" + tag.getUuid("UUID"), () -> EntityType.getEntityFromTag(tag, world));
    }
}

@Mixin(SpawnHelper.class)
abstract class RngSpawn {
    @Redirect(method="populateEntities", at=@At(value="INVOKE", target="Lnet/minecraft/entity/EntityType;create(Lnet/minecraft/world/World;)Lnet/minecraft/entity/Entity;"))
    private static Entity r3Population(EntityType<?> type, World world, WorldAccess access, Biome biome,
                                       int chunkX, int chunkZ, Random random) {
        if (!FixedWorld.randomized()) return type.create(world);
        return FixedRandom.at("population/" + chunkX + "/" + chunkZ, () -> type.create(world));
    }
}
