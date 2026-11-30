package dev.golfgti.client.render;

import dev.golfgti.entity.GolfEntity;
import net.minecraft.util.math.MathHelper;

/**
 * Bends the car's mesh according to its crush zones. It works on vertex positions alone (model space:
 * +x left, +z forward), so every body-fixed part, lamp overlays included, deforms the same way.
 */
public final class CrashDeform {
	// The crumple zones start at these planes; a total write-off also pushes into the cabin behind them
	private static float FRONT_START = 0.75f;
	private static float REAR_START = -1.35f;
	private static final float FRONT_DEPTH = 1.0f;
	private static final float REAR_DEPTH = 0.7f;
	private static final float SIDE_DEPTH = 0.42f;
	private static float BELT = 1.12f;
	private static final float ROOF_DROP = 0.5f;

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
	private float roof;

	/** Result of the last {@link #apply}: position, then a brightness factor for scuffed metal. */
	public float x;
	public float y;
	public float z;
	public float shade;

	/** The mesh being drawn: its extents, and where its crumple zones and glasshouse begin. */
	public static void setBounds(float nose, float tail, float width, float frontStart, float rearStart, float belt) {
		FRONT_START = frontStart;
		REAR_START = rearStart;
		BELT = belt;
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
		this.roof = car.getZoneDamage(GolfEntity.Z_ROOF);
		this.torn = cuts == null ? 0 : (car.isBroken(GolfEntity.P_FRONT_CLIP) ? CarMesh.SECTION_FRONT : 0) | (car.isBroken(GolfEntity.P_REAR_CLIP) ? CarMesh.SECTION_REAR : 0)
				| (car.isBroken(GolfEntity.P_ROOF) ? CarMesh.SECTION_ROOF : 0);
		if (this.torn != 0) {
			return true;
		}
		return this.frontLeft + this.frontRight + this.rearLeft + this.rearRight + this.sideLeft + this.sideRight + this.roof > 0f;
	}

	/** Where the shell parts (see CarMesh), or null for one that does not. */
	private static float[] cuts;
	/** Sections whose tear the metal next to is bent by: CarMesh's SECTION_FRONT, SECTION_REAR, SECTION_ROOF. */
	private int torn;

	public static void setCuts(float[] planes) {
		cuts = planes;
	}

	/** Reads the crush a piece of wreckage carried away with it, packed as the car keeps it, and which tear it has. */
	public boolean set(long packed, int tornAt) {
		this.torn = cuts != null ? tornAt : 0;
		return set(packed) || this.torn != 0;
	}

	private boolean set(long packed) {
		this.frontLeft = (packed >> GolfEntity.Z_FRONT_L * 8 & 255) / 255f;
		this.frontRight = (packed >> GolfEntity.Z_FRONT_R * 8 & 255) / 255f;
		this.rearLeft = (packed >> GolfEntity.Z_REAR_L * 8 & 255) / 255f;
		this.rearRight = (packed >> GolfEntity.Z_REAR_R * 8 & 255) / 255f;
		this.sideLeft = (packed >> GolfEntity.Z_SIDE_L * 8 & 255) / 255f;
		this.sideRight = (packed >> GolfEntity.Z_SIDE_R * 8 & 255) / 255f;
		this.roof = (packed >> GolfEntity.Z_ROOF * 8 & 255) / 255f;
		return packed != 0L;
	}

	private static float smooth(float t) {
		t = MathHelper.clamp(t, 0f, 1f);
		return t * t * (3f - 2f * t);
	}

	/** Repeatable noise in -1..1 that changes over a few centimetres, so that crushed metal looks torn, not smooth. */
	private static float crumple(float a, float b, float c) {
		return MathHelper.sin(a * 23.7f + b * 13.1f + c * 7.3f) * 0.6f + MathHelper.sin(a * 9.2f - b * 31.4f + c * 17.9f) * 0.4f;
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
				float w = (float) Math.pow(t, 1.6);
				// Above the bumper line the bonnet folds upwards into a peak; below it the valance is shoved under
				float high = MathHelper.clamp((py - 0.75f) / 0.3f, 0f, 1f);
				float fold = MathHelper.sin(t * MathHelper.PI);
				oz -= amount * w * FRONT_DEPTH * (1f + 0.12f * crumple(px, py, 0f));
				oy += amount * (fold * high * 0.24f - w * (1f - high) * 0.1f + w * 0.07f * crumple(px, pz, 1f));
				// The wings splay outwards as the nose shortens
				ox += amount * w * (0.07f * crumple(pz, py, 2f) + 0.12f * px / halfWidth * fold);
				crush = amount * MathHelper.sqrt(t);
			}
		} else if (pz < REAR_START) {
			float amount = MathHelper.lerp(leftness, this.rearRight, this.rearLeft);
			if (amount > 0f) {
				float t = Math.min(1f, (REAR_START - pz) / (REAR_START - tailZ));
				float w = (float) Math.pow(t, 1.6);
				// The roof edge gives less than the bumper and boot floor
				float low = 1f - 0.45f * MathHelper.clamp((py - 1.1f) / 0.6f, 0f, 1f);
				oz += amount * w * REAR_DEPTH * low * (1f + 0.12f * crumple(px, py, 3f));
				oy += amount * w * (0.07f * crumple(px, pz, 4f) + 0.08f * low * MathHelper.sin(t * MathHelper.PI));
				ox += amount * w * (0.06f * crumple(pz, py, 5f) + 0.08f * px / halfWidth);
				crush = amount * MathHelper.sqrt(t) * low;
			}
		}

		float side = px > 0f ? this.sideLeft : this.sideRight;
		if (side > 0f) {
			// Deepest at the middle of the door, fading out towards the axles, the roof and the centre line
			float w = smooth((Math.abs(px) - 0.4f) / (halfWidth - 0.4f))
					* (1f - smooth(Math.abs(pz + 0.1f) / 1.7f))
					* (1f - 0.6f * MathHelper.clamp((py - 0.75f) / 0.9f, 0f, 1f));
			ox -= Math.signum(px) * side * w * SIDE_DEPTH * (1f + 0.15f * crumple(pz, py, 6f));
			oy += side * w * 0.05f * crumple(pz, px, 7f);
			crush = Math.max(crush, side * w);
		}

		if (this.roof > 0f && py > BELT) {
			// The pillars buckle and the roof comes down towards the belt line, never quite evenly
			float h = smooth((py - BELT) / 0.5f);
			float uneven = 1f + 0.25f * MathHelper.sin(px * 2.3f + 0.7f) + 0.2f * MathHelper.sin(pz * 1.9f);
			oy -= this.roof * h * ROOF_DROP * uneven + this.roof * h * 0.04f * crumple(px, pz, 8f);
			ox += this.roof * h * (0.1f * MathHelper.sin(pz * 1.3f + 0.4f) + 0.03f * crumple(pz, py, 9f));
			oz += this.roof * h * 0.06f * MathHelper.sin(px * 1.7f);
			crush = Math.max(crush, this.roof * h);
		}

		float shade = 1f - 0.45f * Math.min(1f, crush);
		if (this.torn != 0) {
			// Metal does not part cleanly: beside a tear it is pulled out of shape and scraped bare
			float w = 0f;
			if ((this.torn & CarMesh.SECTION_FRONT) != 0) {
				w = Math.max(w, 1f - Math.abs(pz - cuts[0]) / 0.30f);
			}
			if ((this.torn & CarMesh.SECTION_REAR) != 0) {
				w = Math.max(w, 1f - Math.abs(pz - cuts[1]) / 0.30f);
			}
			if ((this.torn & CarMesh.SECTION_ROOF) != 0 && py > cuts[2] - 0.04f) {
				w = Math.max(w, 1f - Math.abs(py - cuts[2] - 0.13f) / 0.22f);
			}
			if (w > 0f) {
				w *= w;
				ox += w * (0.06f * crumple(pz, py, 11f) + 0.035f * Math.signum(px));
				oy += w * 0.055f * crumple(px, pz, 12f);
				oz += w * 0.07f * crumple(px, py, 13f);
				shade *= 1f - 0.4f * w;
			}
		}
		this.x = ox;
		this.y = oy;
		this.z = oz;
		this.shade = shade;
	}
}
