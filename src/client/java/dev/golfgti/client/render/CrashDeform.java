package dev.golfgti.client.render;

import dev.golfgti.entity.GolfEntity;
import net.minecraft.util.math.MathHelper;

/**
 * Bends the car's mesh according to its crush zones. It works on vertex positions alone (model space:
 * +x left, +z forward), so every body-fixed part, lamp overlays included, deforms the same way.
 */
public final class CrashDeform {
	// The cabin ends at these planes; the crumple zones lie beyond them
	private static final float FRONT_START = 1.0f;
	private static final float REAR_START = -1.5f;
	private static final float FRONT_DEPTH = 0.5f;
	private static final float REAR_DEPTH = 0.4f;
	private static final float SIDE_DEPTH = 0.26f;

	// Body extents, measured from the mesh when it loads
	private static float noseZ = 2.35f;
	private static float tailZ = -2.45f;
	private static float halfWidth = 1.0f;
	private float frontLeft;
	private float frontRight;
	private float rearLeft;
	private float rearRight;
	private float sideLeft;
	private float sideRight;

	/** Result of the last {@link #apply}: position, then a brightness factor for scuffed metal. */
	public float x;
	public float y;
	public float z;
	public float shade;

	public static void setBounds(float nose, float tail, float width) {
		noseZ = Math.max(nose, FRONT_START + 0.5f);
		tailZ = Math.min(tail, REAR_START - 0.5f);
		halfWidth = Math.max(width, 0.7f);
	}

	/** Reads the car's damage. Returns false if the body is straight and nothing needs bending. */
	public boolean set(GolfEntity car) {
		this.frontLeft = car.getZoneDamage(GolfEntity.Z_FRONT_L);
		this.frontRight = car.getZoneDamage(GolfEntity.Z_FRONT_R);
		this.rearLeft = car.getZoneDamage(GolfEntity.Z_REAR_L);
		this.rearRight = car.getZoneDamage(GolfEntity.Z_REAR_R);
		this.sideLeft = car.getZoneDamage(GolfEntity.Z_SIDE_L);
		this.sideRight = car.getZoneDamage(GolfEntity.Z_SIDE_R);
		return this.frontLeft + this.frontRight + this.rearLeft + this.rearRight + this.sideLeft + this.sideRight > 0f;
	}

	private static float smooth(float t) {
		t = MathHelper.clamp(t, 0f, 1f);
		return t * t * (3f - 2f * t);
	}

	public void apply(float px, float py, float pz) {
		float ox = px;
		float oy = py;
		float oz = pz;
		float crush = 0f;
		// 1 on the left edge of the car, 0 on the right
		float leftness = smooth(px / (halfWidth * 1.4f) + 0.5f);

		if (pz > FRONT_START) {
			float amount = MathHelper.lerp(leftness, this.frontRight, this.frontLeft);
			if (amount > 0f) {
				float t = Math.min(1f, (pz - FRONT_START) / (noseZ - FRONT_START));
				float w = t * t;
				// Above the bumper line the bonnet buckles upwards; below it the valance folds under
				float high = MathHelper.clamp((py - 0.75f) / 0.3f, 0f, 1f);
				oz -= amount * w * FRONT_DEPTH;
				oy += amount * (4f * t * (1f - t) * high * 0.13f - w * (1f - high) * 0.06f + w * 0.05f * MathHelper.sin(px * 9.1f + pz * 6.3f));
				ox += amount * w * (0.05f * MathHelper.sin(pz * 11.3f + py * 7.7f) - 0.07f * px / halfWidth);
				crush = amount * MathHelper.sqrt(t);
			}
		} else if (pz < REAR_START) {
			float amount = MathHelper.lerp(leftness, this.rearRight, this.rearLeft);
			if (amount > 0f) {
				float t = Math.min(1f, (REAR_START - pz) / (REAR_START - tailZ));
				float w = t * t;
				// The tailgate and roof edge give less than the bumper and boot floor
				float low = 1f - 0.5f * MathHelper.clamp((py - 1.1f) / 0.6f, 0f, 1f);
				oz += amount * w * REAR_DEPTH * low;
				oy += amount * w * (0.05f * MathHelper.sin(px * 8.3f + pz * 5.9f) - 0.04f * (1f - low));
				ox += amount * w * (0.04f * MathHelper.sin(pz * 12.1f + py * 6.9f) - 0.05f * px / halfWidth);
				crush = amount * MathHelper.sqrt(t) * low;
			}
		}

		float side = px > 0f ? this.sideLeft : this.sideRight;
		if (side > 0f) {
			// Deepest at the middle of the door, fading out towards the axles, the roof and the centre line
			float w = smooth((Math.abs(px) - 0.45f) / (halfWidth - 0.45f))
					* (1f - smooth(Math.abs(pz + 0.1f) / 1.5f))
					* (1f - 0.75f * MathHelper.clamp((py - 0.75f) / 0.9f, 0f, 1f));
			ox -= Math.signum(px) * side * w * (SIDE_DEPTH + 0.03f * MathHelper.sin(pz * 13.1f + py * 9.3f));
			oy += side * w * 0.03f * MathHelper.sin(pz * 8.7f + 1f);
			crush = Math.max(crush, side * w);
		}

		this.x = ox;
		this.y = oy;
		this.z = oz;
		this.shade = 1f - 0.4f * Math.min(1f, crush);
	}
}
