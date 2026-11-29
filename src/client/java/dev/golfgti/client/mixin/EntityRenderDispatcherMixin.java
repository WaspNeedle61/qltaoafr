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

/**
 * Turns the occupants of a rolled-over car with it, about their heads, so that they stay in their seats, and draws
 * them a little smaller and lower: a seated figure is taller than the cabin, and its head would show through the roof.
 */
@Mixin(EntityRenderDispatcher.class)
public abstract class EntityRenderDispatcherMixin {
	private static final double SINK = 0.08;
	private static final float SCALE = 0.85f;

	@Unique
	private int golfgti$turned;

	@Inject(method = "render", at = @At("HEAD"))
	private <E extends Entity> void golfgti$turnWithCar(E entity, double x, double y, double z, float yaw, float tickDelta, MatrixStack matrices,
			VertexConsumerProvider vertexConsumers, int light, CallbackInfo ci) {
		boolean seated = entity.getVehicle() instanceof GolfEntity;
		Quaternionf tilt = seated ? RollTransform.of((GolfEntity) entity.getVehicle(), tickDelta) : null;
		// A marker per nesting level, so that the matching pop is only done for a push made here
		this.golfgti$turned = this.golfgti$turned << 1 | (seated ? 1 : 0);
		if (seated) {
			double eye = y + entity.getStandingEyeHeight();
			matrices.push();
			matrices.translate(x, eye, z);
			if (tilt != null) {
				matrices.multiply(tilt);
			}
			matrices.translate(0, -SINK, 0);
			// Shrunk about the hips, which stay on the seat
			double hips = y + 0.65 - eye;
			matrices.translate(0, hips, 0);
			float size = entity instanceof net.minecraft.entity.LivingEntity ? SCALE : 1f;
			matrices.scale(size, size, size);
			matrices.translate(0, -hips, 0);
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
