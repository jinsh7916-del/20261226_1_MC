package r3.mixin;

import java.util.*;
import java.util.function.BooleanSupplier;
import it.unimi.dsi.fastutil.ints.*;
import net.minecraft.entity.Entity;
import net.minecraft.server.world.ServerWorld;
import org.spongepowered.asm.mixin.*;
import org.spongepowered.asm.mixin.injection.*;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
import r3.FixedWorld;
import r3.ServerTrace;

@Mixin(ServerWorld.class)
abstract class TraceWorld {
    @Shadow @Final private Int2ObjectMap<Entity> entitiesById;

    // Reorder the existing linked map immediately before vanilla obtains its iterator.
    // All eligibility checks, removals, mounts and passenger recursion remain vanilla.
    @Inject(method="tick",at=@At(value="INVOKE",target="Lit/unimi/dsi/fastutil/ints/Int2ObjectMap;int2ObjectEntrySet()Lit/unimi/dsi/fastutil/objects/ObjectSet;"))
    private void r3Sort(BooleanSupplier time,CallbackInfo ci) {
        if(!FixedWorld.randomized()) return;
        var ordered=(Int2ObjectLinkedOpenHashMap<Entity>)entitiesById;
        List<Entity> list=new ArrayList<>(ordered.values());
        list.sort(Comparator.comparing(Entity::getUuidAsString));
        for(Entity e:list) ordered.getAndMoveToLast(e.getEntityId());
    }
    @Inject(method="tickEntity(Lnet/minecraft/entity/Entity;)V",at=@At(value="INVOKE",target="Lnet/minecraft/entity/Entity;tick()V"))
    private void r3Actual(Entity e,CallbackInfo ci) { ServerTrace.update(e); }
    @Inject(method="tickPassenger",at=@At(value="INVOKE",target="Lnet/minecraft/entity/Entity;tickRiding()V"))
    private void r3Passenger(Entity vehicle,Entity e,CallbackInfo ci) { ServerTrace.update(e); }
    @Inject(method="loadEntityUnchecked",at=@At(value="INVOKE",target="Lnet/minecraft/server/world/ServerChunkManager;loadEntity(Lnet/minecraft/entity/Entity;)V"))
    private void r3Load(Entity e,CallbackInfo ci) { ServerTrace.event("load",e); }
    @Inject(method="unloadEntity",at=@At("HEAD"))
    private void r3Unload(Entity e,CallbackInfo ci) { ServerTrace.event("unload",e); }
}
