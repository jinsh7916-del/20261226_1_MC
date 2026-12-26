package r3.mixin;
import net.minecraft.client.render.Camera;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.gen.Accessor;

@Mixin(Camera.class)
public interface LineCamera {
    @Accessor("cameraY") float r3Eye();
    @Accessor("lastCameraY") float r3PreviousEye();
    @Accessor("cameraY") void r3Eye(float v);
    @Accessor("lastCameraY") void r3PreviousEye(float v);
}
