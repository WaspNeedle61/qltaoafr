package dev.golfgti.client.render;

import dev.golfgti.entity.GolfEntity;
import net.minecraft.util.math.MathHelper;
import org.joml.Quaternionf;

/** The rotation that takes an upright car to its rolled-over attitude, in world axes. */
public final class RollTransform {
	private RollTransform() {
	}

	/** Returns null while the car is on its wheels. */
	public static Quaternionf of(GolfEntity car, float tickDelta) {
		float roll = MathHelper.lerpAngleDegrees(tickDelta, car.prevRoll, car.getRoll());
		float tumble = MathHelper.lerpAngleDegrees(tickDelta, car.prevTumblePitch, car.getTumblePitch());
		if (roll == 0f && tumble == 0f) {
			return null;
		}
		float yaw = MathHelper.lerpAngleDegrees(tickDelta, car.prevYaw, car.getYaw()) * MathHelper.RADIANS_PER_DEGREE;
		return new Quaternionf().rotateY(-yaw).rotateX(-tumble * MathHelper.RADIANS_PER_DEGREE).rotateZ(roll * MathHelper.RADIANS_PER_DEGREE).rotateY(yaw);
	}
}
