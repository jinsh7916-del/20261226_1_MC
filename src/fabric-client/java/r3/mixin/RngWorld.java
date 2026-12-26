package r3.mixin;

import java.util.Collections;
import java.util.Comparator;
import java.util.List;
import java.util.Random;
import java.util.function.Supplier;
import net.minecraft.server.world.ChunkHolder;
import net.minecraft.server.world.ServerChunkManager;
import net.minecraft.server.world.ServerWorld;
import net.minecraft.util.profiler.Profiler;
import net.minecraft.util.registry.RegistryKey;
import net.minecraft.world.ChunkRegion;
import net.minecraft.world.MutableWorldProperties;
import net.minecraft.world.World;
import net.minecraft.world.dimension.DimensionType;
import org.spongepowered.asm.mixin.Final;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Redirect;
import r3.FixedRandom;
import r3.FixedWorld;

@Mixin(World.class)
abstract class RngWorld implements FixedRandom.BlockClock {
    @Shadow protected int lcgBlockSeed;
    @Override public int r3BlockSeed() { return lcgBlockSeed; }

    @Redirect(method="<init>", at=@At(value="NEW", target="()Ljava/util/Random;", ordinal=0))
    private Random r3BlockClock(MutableWorldProperties properties, RegistryKey<World> key,
            RegistryKey<DimensionType> type, DimensionType dim, Supplier<Profiler> profiler,
            boolean client, boolean debug, long seed) {
        return FixedRandom.newWorld(key.getValue().toString(), client, true);
    }

    @Redirect(method="<init>", at=@At(value="NEW", target="()Ljava/util/Random;", ordinal=1))
    private Random r3WorldRandom(MutableWorldProperties properties, RegistryKey<World> key,
            RegistryKey<DimensionType> type, DimensionType dim, Supplier<Profiler> profiler,
            boolean client, boolean debug, long seed) {
        return FixedRandom.newWorld(key.getValue().toString(), client, false);
    }
}

@Mixin(ChunkRegion.class)
abstract class RngRegion {
    @Shadow @Final private int centerChunkX;
    @Shadow @Final private int centerChunkZ;
    @Shadow @Final private int width;

    @Redirect(method="<init>", at=@At(value="INVOKE", target="Lnet/minecraft/server/world/ServerWorld;getRandom()Ljava/util/Random;"))
    private Random r3Region(ServerWorld world) {
        return FixedWorld.randomized() ? FixedRandom.region(world, centerChunkX, centerChunkZ, width) : world.getRandom();
    }
}

@Mixin(ServerChunkManager.class)
abstract class RngChunks {
    @Shadow @Final private ServerWorld world;

    @Redirect(method="tickChunks", at=@At(value="INVOKE", target="Ljava/util/Collections;shuffle(Ljava/util/List;)V"))
    private void r3Shuffle(List<ChunkHolder> holders) {
        if (!FixedWorld.randomized()) {
            Collections.shuffle(holders);
            return;
        }
        // This list is a fresh copy made by tickChunks. All holders still participate.
        holders.sort(Comparator.comparingLong(h -> h.getPos().toLong()));
        Collections.shuffle(holders, FixedRandom.shared(world, "chunks"));
    }
}
