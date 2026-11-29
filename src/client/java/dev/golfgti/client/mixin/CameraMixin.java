package dev.golfgti.client.mixin;

import dev.golfgti.entity.GolfEntity;
import net.minecraft.client.render.Camera;
import net.minecraft.entity.Entity;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.ModifyArg;

/** Pulls the third-person camera back far enough to see the whole car. */
@Mixin(Camera.class)
public abstract class CameraMixin {
	@Shadow
	private Entity focusedEntity;

	@ModifyArg(method = "update", at = @At(value = "INVOKE", target = "Lnet/minecraft/client/render/Camera;clipToSpace(F)F"))
	private float golfgti$pullBack(float distance) {
		return this.focusedEntity != null && this.focusedEntity.getVehicle() instanceof GolfEntity ? distance * 1.9f : distance;
	}
}
