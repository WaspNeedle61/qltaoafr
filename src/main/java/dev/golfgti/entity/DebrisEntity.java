package dev.golfgti.entity;

import net.minecraft.entity.Entity;
import net.minecraft.entity.EntityType;
import net.minecraft.entity.MovementType;
import net.minecraft.entity.data.DataTracker;
import net.minecraft.entity.data.TrackedData;
import net.minecraft.entity.data.TrackedDataHandlerRegistry;
import net.minecraft.nbt.NbtCompound;
import net.minecraft.util.math.MathHelper;
import net.minecraft.util.math.Vec3d;
import net.minecraft.world.World;

/**
 * A panel or wheel torn off a car. It flies, bounces, slides (or rolls, if it is a wheel) to a stop and is
 * cleared away after a minute and a half.
 */
public class DebrisEntity extends Entity {
	public static final int WHEEL = 0;
	public static final int BONNET = 1;
	public static final int BUMPER_FRONT = 2;
	public static final int BUMPER_REAR = 3;
	public static final int DOOR_L = 4;
	public static final int DOOR_R = 5;
	public static final int HATCH = 6;
	public static final int MIRROR_L = 7;
	public static final int MIRROR_R = 8;
	public static final int EXHAUST = 9;
	/** Mesh part names, by kind. */
	private static final String[] PART_NAMES = {"wheel", "bonnet", "bumper_front", "bumper_rear", "door_l", "door_r", "hatch", "mirror_l", "mirror_r", "exhaust"};
	private static final int LIFETIME = 1800;

	private static final TrackedData<Integer> KIND = DataTracker.registerData(DebrisEntity.class, TrackedDataHandlerRegistry.INTEGER);
	private static final TrackedData<Integer> COLOR = DataTracker.registerData(DebrisEntity.class, TrackedDataHandlerRegistry.INTEGER);
	private static final TrackedData<Float> CHARRED = DataTracker.registerData(DebrisEntity.class, TrackedDataHandlerRegistry.FLOAT);

	private int lerpSteps;
	private double lerpX;
	private double lerpY;
	private double lerpZ;

	// Client-side animation: degrees turned while in motion, and how far it has settled flat (0 to 1)
	public float tumble;
	public float prevTumble;
	public float lay;
	public float prevLay;

	public DebrisEntity(EntityType<? extends DebrisEntity> type, World world) {
		super(type, world);
	}

	public void setup(int kind, int color, float charred) {
		this.dataTracker.set(KIND, kind);
		this.dataTracker.set(COLOR, color);
		this.dataTracker.set(CHARRED, charred);
	}

	@Override
	protected void initDataTracker(DataTracker.Builder builder) {
		builder.add(KIND, WHEEL);
		builder.add(COLOR, GolfEntity.DEFAULT_COLOR);
		builder.add(CHARRED, 0f);
	}

	public int getKind() {
		return MathHelper.clamp(this.dataTracker.get(KIND), 0, PART_NAMES.length - 1);
	}

	public String getPartName() {
		return PART_NAMES[getKind()];
	}

	public int getColor() {
		return this.dataTracker.get(COLOR);
	}

	public float getCharred() {
		return this.dataTracker.get(CHARRED);
	}

	@Override
	public void tick() {
		super.tick();
		if (getWorld().isClient) {
			if (this.lerpSteps > 0) {
				double t = 1.0 / this.lerpSteps;
				setPosition(MathHelper.lerp(t, getX(), this.lerpX), MathHelper.lerp(t, getY(), this.lerpY), MathHelper.lerp(t, getZ(), this.lerpZ));
				this.lerpSteps--;
			}
			double dx = getX() - this.prevX;
			double dy = getY() - this.prevY;
			double dz = getZ() - this.prevZ;
			float moved = (float) Math.sqrt(dx * dx + dy * dy + dz * dz);
			this.prevTumble = this.tumble;
			this.prevLay = this.lay;
			if (moved > 0.02f) {
				// A wheel rolls at the speed it travels; a panel just flails
				this.tumble += getKind() == WHEEL ? moved / GolfEntity.WHEEL_RADIUS * MathHelper.DEGREES_PER_RADIAN : 12f + moved * 40f;
				this.lay = Math.max(0f, this.lay - 0.3f);
			} else {
				this.lay = Math.min(1f, this.lay + 0.12f);
			}
			return;
		}

		Vec3d velocity = getVelocity();
		Vec3d wanted = new Vec3d(velocity.x, velocity.y - 0.06, velocity.z);
		if (isTouchingWater()) {
			wanted = new Vec3d(wanted.x * 0.8, Math.max(wanted.y, -0.05), wanted.z * 0.8);
		}
		setVelocity(wanted);
		move(MovementType.SELF, wanted);
		Vec3d after = getVelocity();
		// What it runs into throws it back with less than half its speed
		double vx = after.x == 0 && wanted.x != 0 ? -wanted.x * 0.4 : after.x;
		double vz = after.z == 0 && wanted.z != 0 ? -wanted.z * 0.4 : after.z;
		double vy = after.y;
		if (isOnGround()) {
			vy = wanted.y < -0.18 ? -wanted.y * 0.35 : 0;
			double friction = getKind() == WHEEL ? 0.96 : 0.7;
			vx *= friction;
			vz *= friction;
		} else {
			vx *= 0.99;
			vz *= 0.99;
		}
		setVelocity(vx, vy, vz);
		if (this.age > LIFETIME) {
			discard();
		}
	}

	@Override
	public void updateTrackedPositionAndAngles(double x, double y, double z, float yaw, float pitch, int interpolationSteps) {
		this.lerpX = x;
		this.lerpY = y;
		this.lerpZ = z;
		this.lerpSteps = Math.max(interpolationSteps, 3);
	}

	@Override
	protected MoveEffect getMoveEffect() {
		return MoveEffect.NONE;
	}

	@Override
	public boolean isAttackable() {
		return false;
	}

	@Override
	protected void writeCustomDataToNbt(NbtCompound nbt) {
		nbt.putInt("Kind", getKind());
		nbt.putInt("Color", getColor());
		nbt.putFloat("Charred", getCharred());
		nbt.putInt("Age", this.age);
	}

	@Override
	protected void readCustomDataFromNbt(NbtCompound nbt) {
		setup(nbt.getInt("Kind"), nbt.getInt("Color"), nbt.getFloat("Charred"));
		this.age = nbt.getInt("Age");
	}
}
