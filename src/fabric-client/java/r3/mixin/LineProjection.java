package r3.mixin;
import net.minecraft.client.render.Camera;
import net.minecraft.client.render.GameRenderer;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;
import r3.Tas;

@Mixin(GameRenderer.class)
abstract class LineProjection {
    @Shadow private float movementFovMultiplier;
    @Shadow private float lastMovementFovMultiplier;

    @Inject(method="getFov",at=@At("HEAD"))
    private void beforeView(Camera camera,float delta,boolean world,CallbackInfoReturnable<Double> ci) {
        if(!world || !r3.FixedWorld.line()) return;
        float[] init=Tas.startProjection();
        if(init==null) return;
        lastMovementFovMultiplier=init[0];
        movementFovMultiplier=init[1];
        LineCamera y=(LineCamera)camera;
        y.r3PreviousEye(init[2]);
        y.r3Eye(init[3]);
    }

    @Inject(method="getFov",at=@At("RETURN"))
    private void afterView(Camera camera,float delta,boolean world,CallbackInfoReturnable<Double> ci) {
        if(world && r3.FixedWorld.line())
            Tas.projection(delta,lastMovementFovMultiplier,movementFovMultiplier,ci.getReturnValue());
    }
}
