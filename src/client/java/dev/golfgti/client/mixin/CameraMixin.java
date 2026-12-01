package dev.golfgti.client.mixin;

import dev.golfgti.client.config.GolfGtiConfig;
import dev.golfgti.client.render.MirrorRenderer;
import dev.golfgti.client.render.RollTransform;
import net.minecraft.util.math.Vec3d;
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

	@Shadow
	private boolean thirdPerson;

	@Shadow
	private float yaw;

	@Shadow
	private float pitch;

	@Shadow
	protected abstract void setPos(Vec3d pos);

	@ModifyArg(method = "update", at = @At(value = "INVOKE", target = "Lnet/minecraft/client/render/Camera;clipToSpace(F)F"))
	private float golfgti$pullBack(float distance) {
		// Far enough back to see the whole of it, lorries included
		return this.focusedEntity != null && this.focusedEntity.getVehicle() instanceof GolfEntity car
				? distance * (1.9f + 0.5f * (float) Math.max(0.0, car.spec.nose - car.spec.tail - 4.73)) * GolfGtiConfig.get().thirdPersonDistance / 100f : distance;
	}

	@Inject(method = "update", at = @At("TAIL"))
	private void golfgti$rollOver(BlockView area, Entity focused, boolean thirdPerson, boolean inverseView, float tickDelta, CallbackInfo ci) {
		if (MirrorRenderer.isRendering()) {
			// The eye behind the mirror glass; whoever is looking into it is part of the picture
			Quaternionf turned = MirrorRenderer.rotation();
			setPos(MirrorRenderer.eye());
			this.rotation.set(turned);
			this.horizontalPlane.set(0f, 0f, -1f).rotate(turned);
			this.verticalPlane.set(0f, 1f, 0f).rotate(turned);
			this.diagonalPlane.set(-1f, 0f, 0f).rotate(turned);
			this.yaw = MirrorRenderer.yaw();
			this.pitch = MirrorRenderer.pitch();
			this.thirdPerson = true;
			return;
		}
		if (thirdPerson || focused == null || !(focused.getVehicle() instanceof GolfEntity car)) {
			return;
		}
		Quaternionf tilt = RollTransform.of(car, tickDelta);
		if (tilt != null && GolfGtiConfig.get().cameraRoll) {
			// Seen from inside, the world turns over with the car
			this.rotation.premul(tilt);
			this.horizontalPlane.rotate(tilt);
			this.verticalPlane.rotate(tilt);
			this.diagonalPlane.rotate(tilt);
		}
	}
}
