package r3.mixin;

import java.util.Random;
import net.minecraft.block.Block;
import net.minecraft.item.ItemStack;
import net.minecraft.loot.context.LootContext;
import net.minecraft.server.world.ServerWorld;
import net.minecraft.util.ItemScatterer;
import net.minecraft.world.World;
import org.spongepowered.asm.mixin.Final;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Redirect;
import r3.FixedRandom;
import r3.FixedWorld;

@Mixin(Block.class)
abstract class RngBlock {
    @Redirect(method="getDroppedStacks*", at=@At(value="FIELD",
            target="Lnet/minecraft/server/world/ServerWorld;random:Ljava/util/Random;"), require=2)
    private static Random r3Loot(ServerWorld world) {
        return FixedWorld.randomized() ? FixedRandom.shared(world, "blockLoot") : world.random;
    }

    @Redirect(method="dropStack", at=@At(value="FIELD",
            target="Lnet/minecraft/world/World;random:Ljava/util/Random;"), require=3)
    private static Random r3Origin(World world) {
        return FixedWorld.randomized() && !world.isClient ? FixedRandom.shared(world, "drop") : world.random;
    }
}

@Mixin(LootContext.Builder.class)
abstract class RngLoot {
    @Shadow @Final private ServerWorld world;

    // Only the unseeded fallback in build(). Leave explicit loot seeds and supplied streams intact.
    @Redirect(method="build", at=@At(value="NEW", target="()Ljava/util/Random;"))
    private Random r3LootFallback() {
        return FixedWorld.randomized() ? FixedRandom.shared(world, "lootFallback") : new Random();
    }
}

@Mixin(ItemScatterer.class)
abstract class RngScatter {
    @Shadow @Final private static Random RANDOM;

    @Redirect(method="spawn(Lnet/minecraft/world/World;DDDLnet/minecraft/item/ItemStack;)V",
            at=@At(value="FIELD", target="Lnet/minecraft/util/ItemScatterer;RANDOM:Ljava/util/Random;"), require=7)
    private static Random r3Scatter(World world, double x, double y, double z, ItemStack stack) {
        return FixedWorld.randomized() && !world.isClient ? FixedRandom.shared(world, "scatter") : RANDOM;
    }
}
