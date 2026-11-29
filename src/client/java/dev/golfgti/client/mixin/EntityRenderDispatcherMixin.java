package dev.golfgti.client.mixin;

import dev.golfgti.client.render.GolfRenderer;
import net.minecraft.entity.LivingEntity;
import net.minecraft.util.math.MathHelper;
import net.minecraft.util.math.RotationAxis;
import dev.golfgti.entity.GolfEntity;
import net.minecraft.client.render.VertexConsumerProvider;
import net.minecraft.client.render.entity.EntityRenderDispatcher;
import net.minecraft.client.util.math.MatrixStack;
import net.minecraft.entity.Entity;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Unique;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * Seats the occupants of a car in its body shell, wherever that has got to: leaning on its springs, nose down a
 * slope or lying on its roof. They sit on the cushions with their feet above the floor, drawn a little smaller, as
 * a seated figure is taller than the cabin, and are pressed down further under a roof that has been crushed.
 */
@Mixin(EntityRenderDispatcher.class)
public abstract class EntityRenderDispatcherMixin {
	private static final float SCALE = 0.85f;
	/** Height of the headlining over the seats. */
	private static final float HEADROOM = 1.59f;
	/** Height of the front and rear seat cushions above the car's origin. */
	private static final float[] CUSHION = {0.46f, 0.46f, 0.49f, 0.49f};

	@Unique
	private int golfgti$turned;

	@Inject(method = "render", at = @At("HEAD"))
	private <E extends Entity> void golfgti$turnWithCar(E entity, double x, double y, double z, float yaw, float tickDelta, MatrixStack matrices,
			VertexConsumerProvider vertexConsumers, int light, CallbackInfo ci) {
		GolfEntity car = entity.getVehicle() instanceof GolfEntity golf ? golf : null;
		int index = car != null ? car.getPassengerList().indexOf(entity) : -1;
		boolean seated = index >= 0 && index < CUSHION.length;
		// A marker per nesting level, so that the matching pop is only done for a push made here
		this.golfgti$turned = this.golfgti$turned << 1 | (seated ? 1 : 0);
		if (seated) {
			matrices.push();
			matrices.translate(x + MathHelper.lerp(tickDelta, car.lastRenderX, car.getX()) - MathHelper.lerp(tickDelta, entity.lastRenderX, entity.getX()),
					y + MathHelper.lerp(tickDelta, car.lastRenderY, car.getY()) - MathHelper.lerp(tickDelta, entity.lastRenderY, entity.getY()),
					z + MathHelper.lerp(tickDelta, car.lastRenderZ, car.getZ()) - MathHelper.lerp(tickDelta, entity.lastRenderZ, entity.getZ()));
			GolfRenderer.applyBodyFrame(car, tickDelta, matrices);
			double[] seat = GolfEntity.seat(index);
			matrices.translate(seat[0], CUSHION[index], seat[2]);
			// The figure brings its own heading, which is the car's
			matrices.multiply(RotationAxis.POSITIVE_Y.rotationDegrees(MathHelper.lerpAngleDegrees(tickDelta, car.prevYaw, car.getYaw())));
			// Where the figure meets the seat; monsters claim to sit lower than their legs allow
			float contact = (float) entity.getVehicleAttachmentPos(car).y;
			if (contact > 0.65f && contact < 0.75f) {
				contact = 0.6f;
			}
			if (entity instanceof LivingEntity) {
				// Small enough to clear the headlining, and squashed under a roof that has come down
				float above = Math.max(0.2f, entity.getHeight() * 1.04f - contact);
				float size = Math.min(SCALE, (HEADROOM - CUSHION[index]) / above);
				float squash = MathHelper.clamp(1f - GolfEntity.ROOF_CRUSH * car.getZoneDamage(GolfEntity.Z_ROOF) / (above * size), 0.4f, 1f);
				matrices.scale(size, size * squash, size);
			}
			matrices.translate(-x, -y - contact, -z);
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
