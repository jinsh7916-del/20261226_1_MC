package r3.mixin;

import com.mojang.authlib.GameProfile;
import net.minecraft.client.texture.PlayerSkinProvider;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/** Keep the synthetic singleplayer fixture on the bundled skin. */
@Mixin(PlayerSkinProvider.class)
abstract class LocalSkin {
    @Inject(method="loadSkin(Lcom/mojang/authlib/GameProfile;Lnet/minecraft/client/texture/PlayerSkinProvider$SkinTextureAvailableCallback;Z)V",
        at=@At("HEAD"),cancellable=true)
    private void r3DefaultSkin(GameProfile profile, PlayerSkinProvider.SkinTextureAvailableCallback callback,
                               boolean secure, CallbackInfo ci) {
        if(System.getProperty("r3.dir")!=null && "R3Local".equals(profile.getName())) ci.cancel();
    }
}
