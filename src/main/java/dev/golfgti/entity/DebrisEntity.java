package dev.golfgti.entity;

import java.util.List;
import net.minecraft.entity.Entity;
import net.minecraft.util.Hand;
import net.minecraft.util.ActionResult;
import net.minecraft.sound.SoundEvents;
import net.minecraft.item.Items;
import net.minecraft.item.ItemStack;
import net.minecraft.entity.player.PlayerEntity;
import net.minecraft.entity.EntityPose;
import net.minecraft.entity.EntityDimensions;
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
 * A panel or wheel torn off a car. It flies, bounces, slides (or rolls, if it is a wheel) to a stop and then lies
 * in the road as a solid obstacle: it can be stood on, walked into and shoved along, a car knocks it out of the
 * way, and using it picks it up for scrap. Left alone it is cleared away after twenty minutes.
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
	// Whole sections of the shell
	public static final int FRONT_CLIP = 10;
	public static final int REAR_CLIP = 11;
	public static final int ROOF = 12;
	// The back doors of a four-door car
	public static final int DOOR_RL = 13;
	public static final int DOOR_RR = 14;
	/** In a section's record of what was still on it: the exhaust had already gone. */
	public static final int NO_EXHAUST = 1 << 30;
	/** Mesh part names, by kind. */
	private static final String[] PART_NAMES = {"wheel", "bonnet", "bumper_front", "bumper_rear", "door_l", "door_r", "hatch", "mirror_l", "mirror_r", "exhaust", "front_clip", "rear_clip", "roof", "door_rl", "door_rr"};
	private static final int LIFETIME = 24000;
	/** For this many ticks after it comes off, wreckage takes no notice of vehicles. */
	private static final int CLEARING = 12;
	/** Width and height of each kind lying on the ground. */
	private static final float[][] SIZES = {{0.7f, 0.3f}, {1.3f, 0.2f}, {1.4f, 0.3f}, {1.4f, 0.3f}, {1.1f, 0.2f}, {1.1f, 0.2f}, {1.2f, 0.2f}, {0.3f, 0.2f}, {0.3f, 0.2f}, {0.9f, 0.25f}, {1.9f, 1.0f}, {1.9f, 1.25f}, {1.7f, 0.45f}, {1.1f, 0.2f}, {1.1f, 0.2f}};
	/** Iron nuggets of scrap in each kind. */
	private static final int[] SCRAP = {4, 5, 3, 3, 5, 5, 5, 1, 1, 2, 18, 22, 9, 5, 5};

	private static final TrackedData<Integer> KIND = DataTracker.registerData(DebrisEntity.class, TrackedDataHandlerRegistry.INTEGER);
	private static final TrackedData<Integer> COLOR = DataTracker.registerData(DebrisEntity.class, TrackedDataHandlerRegistry.INTEGER);
	/** Which vehicle it came off, and so which mesh it is drawn from. */
	private static final TrackedData<String> MODEL = DataTracker.registerData(DebrisEntity.class, TrackedDataHandlerRegistry.STRING);
	private static final TrackedData<Float> CHARRED = DataTracker.registerData(DebrisEntity.class, TrackedDataHandlerRegistry.FLOAT);
	/** For a section of the shell: the car's broken parts when it tore off, and how the car was crushed. */
	private static final TrackedData<Integer> SHELL_PARTS = DataTracker.registerData(DebrisEntity.class, TrackedDataHandlerRegistry.INTEGER);
	private static final TrackedData<Long> CRUSH = DataTracker.registerData(DebrisEntity.class, TrackedDataHandlerRegistry.LONG);
	/** Of the car it came off: the number by which its shell tears, and what the customs workshop had fitted. */
	private static final TrackedData<Integer> TEAR = DataTracker.registerData(DebrisEntity.class, TrackedDataHandlerRegistry.INTEGER);
	private static final TrackedData<Long> MODS = DataTracker.registerData(DebrisEntity.class, TrackedDataHandlerRegistry.LONG);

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

	public void setup(int kind, int color, float charred, VehicleSpec from) {
		this.dataTracker.set(MODEL, from.id);
		this.dataTracker.set(KIND, kind);
		this.dataTracker.set(COLOR, color);
		this.dataTracker.set(CHARRED, charred);
	}

	@Override
	protected void initDataTracker(DataTracker.Builder builder) {
		builder.add(KIND, WHEEL);
		builder.add(COLOR, VehicleSpec.GOLF.color);
		builder.add(MODEL, VehicleSpec.GOLF.id);
		builder.add(CHARRED, 0f);
		builder.add(SHELL_PARTS, 0);
		builder.add(CRUSH, 0L);
		builder.add(TEAR, 0);
		builder.add(MODS, 0L);
	}

	@Override
	public void onTrackedDataSet(TrackedData<?> data) {
		super.onTrackedDataSet(data);
		if (KIND.equals(data) || MODEL.equals(data)) {
			calculateDimensions();
		}
	}

	@Override
	public EntityDimensions getDimensions(EntityPose pose) {
		float[] size = SIZES[getKind()];
		if (isShell()) {
			VehicleSpec from = VehicleSpec.byId(getModel());
			if (from.tears) {
				size = TornBody.lying(from, getKind());
			}
		}
		return EntityDimensions.fixed(size[0], size[1]);
	}

	/** At rest it is an obstacle; in flight it passes through things rather than trapping them. */
	@Override
	public boolean isCollidable() {
		return this.age > 10 && getVelocity().horizontalLengthSquared() < 0.01;
	}

	/** Fresh off a car it is still inside that car's box, and has to get out of it rather than be stopped by it. */
	@Override
	public boolean collidesWith(Entity other) {
		return !(this.age < CLEARING && other instanceof GolfEntity) && super.collidesWith(other);
	}

	@Override
	public boolean isPushable() {
		return true;
	}

	@Override
	public boolean canHit() {
		return !isRemoved();
	}

	@Override
	public ActionResult interact(PlayerEntity player, Hand hand) {
		if (getWorld().isClient) {
			return ActionResult.SUCCESS;
		}
		// Burnt wreckage is worth less
		int scrap = Math.max(1, Math.round(SCRAP[getKind()] * (1f - 0.5f * getCharred())));
		player.getInventory().offerOrDrop(new ItemStack(Items.IRON_NUGGET, scrap));
		playSound(SoundEvents.ENTITY_ITEM_PICKUP, 0.6f, 0.7f);
		discard();
		return ActionResult.CONSUME;
	}

	public void setOrigin(int tear, long mods) {
		this.dataTracker.set(TEAR, tear);
		this.dataTracker.set(MODS, mods);
	}

	public int getTear() {
		return this.dataTracker.get(TEAR);
	}

	public long getMods() {
		return this.dataTracker.get(MODS);
	}

	public void setShell(int parts, long crush) {
		this.dataTracker.set(SHELL_PARTS, parts);
		this.dataTracker.set(CRUSH, crush);
	}

	/** Kilograms: a torn section weighs what it took off the vehicle; a panel or wheel, what it is. */
	public double mass() {
		if (isShell()) {
			VehicleSpec from = VehicleSpec.byId(getModel());
			int section = getKind() == FRONT_CLIP ? GolfEntity.P_FRONT_CLIP : getKind() == REAR_CLIP ? GolfEntity.P_REAR_CLIP : GolfEntity.P_ROOF;
			return Math.max(30, from.mass * TornBody.share(from, section));
		}
		return getKind() == WHEEL ? 18 : 12;
	}

	/** A whole section of the body rather than a panel. */
	public boolean isShell() {
		return getKind() >= FRONT_CLIP && getKind() <= ROOF;
	}

	public int getShellParts() {
		return this.dataTracker.get(SHELL_PARTS);
	}

	public long getCrush() {
		return this.dataTracker.get(CRUSH);
	}

	public String getModel() {
		return this.dataTracker.get(MODEL);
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
				this.tumble += getKind() == WHEEL ? moved / VehicleSpec.byId(getModel()).wheelRadius * MathHelper.DEGREES_PER_RADIAN
						: isShell() ? 3f + moved * 14f : 12f + moved * 40f;
				this.lay = Math.max(0f, this.lay - 0.3f);
			} else {
				this.lay = Math.min(1f, this.lay + 0.12f);
			}
			return;
		}

		// A car does not stop for wreckage: it knocks it on down the road
		// Not in its first moments, when it is still inside the car it came off and would be carried along with it
		for (GolfEntity car : this.age < CLEARING ? List.<GolfEntity>of() : getWorld().getEntitiesByClass(GolfEntity.class, getBoundingBox().expand(0.15), Entity::isAlive)) {
			double carX = car.getX() - car.prevX;
			double carZ = car.getZ() - car.prevZ;
			if (carX * carX + carZ * carZ > 0.01) {
				if (isShell()) {
					// Half a car is shoved along, not flicked aside
					double carry = car.mass() / (car.mass() + mass());
					setVelocity(carX * carry, getVelocity().y, carZ * carry);
					continue;
				}
				setVelocity(carX * 1.15 + (this.random.nextDouble() - 0.5) * 0.1, 0.22, carZ * 1.15 + (this.random.nextDouble() - 0.5) * 0.1);
			}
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
			// A wheel rolls on, a panel slides some way on its paint, half a car digs in sooner
			double friction = getKind() == WHEEL ? 0.96 : isShell() ? 0.8 : 0.86;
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
		nbt.putString("Model", getModel());
		nbt.putInt("ShellParts", getShellParts());
		nbt.putLong("Crush", getCrush());
		nbt.putInt("Tear", getTear());
		nbt.putLong("Mods", getMods());
		nbt.putInt("Color", getColor());
		nbt.putFloat("Charred", getCharred());
		nbt.putInt("Age", this.age);
	}

	@Override
	protected void readCustomDataFromNbt(NbtCompound nbt) {
		setup(nbt.getInt("Kind"), nbt.getInt("Color"), nbt.getFloat("Charred"), VehicleSpec.byId(nbt.getString("Model")));
		setShell(nbt.getInt("ShellParts"), nbt.getLong("Crush"));
		setOrigin(nbt.getInt("Tear"), nbt.getLong("Mods"));
		this.age = nbt.getInt("Age");
	}
}
