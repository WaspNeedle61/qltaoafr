package dev.golfgti.client.mixin;

import dev.golfgti.client.GearLever;
import net.minecraft.client.MinecraftClient;
import net.minecraft.entity.Entity;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/** With the gear lever in the driver's hand the mouse moves the lever, not the head. */
@Mixin(Entity.class)
public abstract class EntityLookMixin {
	@Inject(method = "changeLookDirection", at = @At("HEAD"), cancellable = true)
	private void golfgti$moveLever(double cursorDeltaX, double cursorDeltaY, CallbackInfo ci) {
		if (GearLever.isHeld() && (Object) this == MinecraftClient.getInstance().player && GearLever.drag(cursorDeltaX, cursorDeltaY)) {
			ci.cancel();
		}
	}
}
