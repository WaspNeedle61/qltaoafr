package dev.golfgti.client.mixin;

import dev.golfgti.client.render.RollTransform;
import dev.golfgti.entity.GolfEntity;
import net.minecraft.client.render.VertexConsumerProvider;
import net.minecraft.client.render.entity.EntityRenderDispatcher;
import net.minecraft.client.util.math.MatrixStack;
import net.minecraft.entity.Entity;
import org.joml.Quaternionf;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Unique;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/** Turns the occupants of a rolled-over car with it, about their heads, so that they stay in their seats. */
@Mixin(EntityRenderDispatcher.class)
public abstract class EntityRenderDispatcherMixin {
	@Unique
	private int golfgti$turned;

	@Inject(method = "render", at = @At("HEAD"))
	private <E extends Entity> void golfgti$turnWithCar(E entity, double x, double y, double z, float yaw, float tickDelta, MatrixStack matrices,
			VertexConsumerProvider vertexConsumers, int light, CallbackInfo ci) {
		Quaternionf tilt = entity.getVehicle() instanceof GolfEntity car ? RollTransform.of(car, tickDelta) : null;
		// A marker per nesting level, so that the matching pop is only done for a push made here
		this.golfgti$turned = this.golfgti$turned << 1 | (tilt != null ? 1 : 0);
		if (tilt != null) {
			double eye = y + entity.getStandingEyeHeight();
			matrices.push();
			matrices.translate(x, eye, z);
			matrices.multiply(tilt);
			matrices.translate(-x, -eye, -z);
		}
	}

	@Inject(method = "render", at = @At("RETURN"))
	private <E extends Entity> void golfgti$restore(E entity, double x, double y, double z, float yaw, float tickDelta, MatrixStack matrices,
			VertexConsumerProvider vertexConsumers, int light, CallbackInfo ci) {
		if ((this.golfgti$turned & 1) != 0) {
			matrices.pop();
		}
		this.golfgti$turned >>>= 1;
	}
}
