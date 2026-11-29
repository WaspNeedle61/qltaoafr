package dev.golfgti.client.mixin;

import dev.golfgti.client.render.RollTransform;
import dev.golfgti.entity.GolfEntity;
import net.minecraft.client.render.Camera;
import net.minecraft.entity.Entity;
import net.minecraft.world.BlockView;
import org.joml.Quaternionf;
import org.joml.Vector3f;
import org.spongepowered.asm.mixin.Final;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.ModifyArg;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/** Pulls the third-person camera back far enough to see the whole car, and rolls the first-person view with it. */
@Mixin(Camera.class)
public abstract class CameraMixin {
	@Shadow
	private Entity focusedEntity;

	@Shadow
	@Final
	private Quaternionf rotation;

	@Shadow
	@Final
	private Vector3f horizontalPlane;

	@Shadow
	@Final
	private Vector3f verticalPlane;

	@Shadow
	@Final
	private Vector3f diagonalPlane;

	@ModifyArg(method = "update", at = @At(value = "INVOKE", target = "Lnet/minecraft/client/render/Camera;clipToSpace(F)F"))
	private float golfgti$pullBack(float distance) {
		return this.focusedEntity != null && this.focusedEntity.getVehicle() instanceof GolfEntity ? distance * 1.9f : distance;
	}

	@Inject(method = "update", at = @At("TAIL"))
	private void golfgti$rollOver(BlockView area, Entity focused, boolean thirdPerson, boolean inverseView, float tickDelta, CallbackInfo ci) {
		if (thirdPerson || focused == null || !(focused.getVehicle() instanceof GolfEntity car)) {
			return;
		}
		Quaternionf tilt = RollTransform.of(car, tickDelta);
		if (tilt != null) {
			// Seen from inside, the world turns over with the car
			this.rotation.premul(tilt);
			this.horizontalPlane.rotate(tilt);
			this.verticalPlane.rotate(tilt);
			this.diagonalPlane.rotate(tilt);
		}
	}
}
