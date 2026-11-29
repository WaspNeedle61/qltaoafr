package dev.golfgti.entity;

import dev.golfgti.GolfGti;
import dev.golfgti.net.CarActionPayload;
import dev.golfgti.net.CarImpactPayload;
import dev.golfgti.net.CarStatePayload;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.function.Consumer;
import net.minecraft.block.Block;
import net.minecraft.block.BlockState;
import net.minecraft.block.Blocks;
import net.minecraft.entity.Dismounting;
import net.minecraft.entity.Entity;
import net.minecraft.entity.EntityDimensions;
import net.minecraft.entity.EntityPose;
import net.minecraft.entity.EntityType;
import net.minecraft.entity.LivingEntity;
import net.minecraft.entity.MovementType;
import net.minecraft.entity.damage.DamageSource;
import net.minecraft.entity.data.DataTracker;
import net.minecraft.entity.data.TrackedData;
import net.minecraft.entity.data.TrackedDataHandlerRegistry;
import net.minecraft.entity.player.PlayerEntity;
import net.minecraft.inventory.SimpleInventory;
import net.minecraft.item.DyeItem;
import net.minecraft.item.ItemStack;
import net.minecraft.item.Items;
import net.minecraft.nbt.NbtCompound;
import net.minecraft.nbt.NbtElement;
import net.minecraft.particle.BlockStateParticleEffect;
import net.minecraft.particle.ParticleTypes;
import net.minecraft.registry.RegistryKeys;
import net.minecraft.registry.tag.FluidTags;
import net.minecraft.screen.GenericContainerScreenHandler;
import net.minecraft.screen.SimpleNamedScreenHandlerFactory;
import net.minecraft.server.network.ServerPlayerEntity;
import net.minecraft.server.world.ServerWorld;
import net.minecraft.sound.SoundEvents;
import net.minecraft.text.Text;
import net.minecraft.util.ActionResult;
import net.minecraft.util.Hand;
import net.minecraft.util.ItemScatterer;
import net.minecraft.util.hit.BlockHitResult;
import net.minecraft.util.hit.HitResult;
import net.minecraft.util.math.BlockPos;
import net.minecraft.util.math.Box;
import net.minecraft.util.math.MathHelper;
import net.minecraft.util.math.Vec3d;
import net.minecraft.world.GameRules;
import net.minecraft.world.RaycastContext;
import net.minecraft.world.World;
import net.minecraft.world.event.GameEvent;
import org.jetbrains.annotations.Nullable;

/**
 * Volkswagen Golf Mk2 GTI 8V. The drivetrain uses the real car's figures (1.8 l, 112 PS, 020 five-speed);
 * the body is scaled 1.2x so Minecraft players fit inside.
 *
 * <p>The driver's client simulates the car and reports drivetrain state with {@link CarStatePayload};
 * switches (ignition, lights, signals...) are owned by the server and changed through {@link CarActionPayload}.
 *
 * <p>Crashes are detected where the car is simulated, from the velocity a collision took away, and reported with
 * {@link CarImpactPayload}. The server turns them into crush damage per body zone, broken parts and engine wear.
 */
public class GolfEntity extends Entity {
	public static final int ENGINE_OFF = 0;
	public static final int ENGINE_CRANKING = 1;
	public static final int ENGINE_RUNNING = 2;

	public static final int LIGHTS_OFF = 0;
	public static final int LIGHTS_PARKING = 1;
	public static final int LIGHTS_LOW = 2;

	// Switch flags (server-owned)
	public static final int F_HIGH_BEAM = 1;
	public static final int F_LEFT = 2;
	public static final int F_RIGHT = 4;
	public static final int F_HAZARD = 8;
	public static final int F_HORN = 16;
	public static final int F_WIPERS = 32;
	public static final int F_HANDBRAKE = 64;
	public static final int F_AUTO_SHIFT = 128;

	// Drive flags (driver-owned)
	public static final int D_BRAKE = 1;
	public static final int D_SKID = 2;
	public static final int D_WHEELSPIN = 4;

	// Crush zones: front and rear corners, and the two sides between the axles
	public static final int Z_FRONT_L = 0;
	public static final int Z_FRONT_R = 1;
	public static final int Z_REAR_L = 2;
	public static final int Z_REAR_R = 3;
	public static final int Z_SIDE_L = 4;
	public static final int Z_SIDE_R = 5;
	public static final int ZONES = 6;

	// Broken parts (server-owned)
	public static final int P_HEAD_L = 1;
	public static final int P_HEAD_R = 1 << 1;
	public static final int P_TAIL_L = 1 << 2;
	public static final int P_TAIL_R = 1 << 3;
	public static final int P_WINDSCREEN = 1 << 4;
	public static final int P_REAR_GLASS = 1 << 5;
	public static final int P_GLASS_L = 1 << 6;
	public static final int P_GLASS_R = 1 << 7;
	public static final int P_RADIATOR = 1 << 8;
	public static final int P_FUEL_LEAK = 1 << 9;
	public static final int P_FIRE = 1 << 10;
	/** Flat tyres: this bit shifted by the wheel index (front left, front right, rear left, rear right). */
	public static final int P_TYRE = 1 << 11;
	private static final int P_TYRES = P_TYRE * 15;

	/** Below this change of speed (m/s) a bump leaves no mark. */
	private static final float MIN_IMPACT = 2.5f;
	/** Downward speed (blocks per tick) from which a landing hurts the car: a drop of about four blocks. */
	private static final float MIN_LANDING = 0.75f;

	public static final float IDLE_RPM = 900f;
	public static final float LIMIT_RPM = 6800f;
	public static final float TANK_LITRES = 55f;
	public static final int DEFAULT_COLOR = 0xC4161C;
	public static final int BLINK_PERIOD = 14;

	private static final double[] RATIOS = {0, 3.45, 2.12, 1.44, 1.13, 0.89};
	private static final double REVERSE_RATIO = 3.17;
	private static final double FINAL_DRIVE = 3.67;
	private static final double DRIVELINE_EFFICIENCY = 0.9;
	private static final double MASS = 1000;
	private static final double TIRE_RADIUS = 0.29;
	private static final double RPM_PER_RAD = 9.5493;
	private static final double G = 9.81;
	private static final double DRAG = 0.40;
	private static final double CLUTCH_RPM = 1250;
	private static final double MAX_STEER = Math.toRadians(36);
	private static final float[][] TORQUE_CURVE = {{0, 60}, {900, 105}, {2000, 140}, {3100, 155}, {4000, 151}, {5500, 143}, {6500, 116}, {7200, 70}};

	// Scaled body geometry, kept in step with tools/gen_assets.py
	public static final double WHEELBASE = 2.97;
	public static final float WHEEL_RADIUS = 0.348f;
	public static final double FRONT_AXLE_Z = 1.428;
	public static final double REAR_AXLE_Z = -1.542;
	public static final double TRACK_X = 0.858;
	private static final double[][] SEATS = {{0.456, 0.33, -0.18}, {-0.456, 0.33, -0.18}, {0.432, 0.36, -1.26}, {-0.432, 0.36, -1.26}};
	private static final double[] EXHAUST = {-0.54, 0.29, -2.46};

	private static final TrackedData<Integer> ENGINE = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.INTEGER);
	private static final TrackedData<Integer> LIGHTS = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.INTEGER);
	private static final TrackedData<Integer> FLAGS = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.INTEGER);
	private static final TrackedData<Integer> COLOR = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.INTEGER);
	private static final TrackedData<Float> FUEL = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.FLOAT);
	private static final TrackedData<Float> ODOMETER = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.FLOAT);
	private static final TrackedData<Integer> GEAR = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.INTEGER);
	private static final TrackedData<Integer> DRIVE_FLAGS = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.INTEGER);
	private static final TrackedData<Float> RPM = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.FLOAT);
	private static final TrackedData<Float> SPEED = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.FLOAT);
	private static final TrackedData<Float> STEER = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.FLOAT);
	private static final TrackedData<Float> THROTTLE = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.FLOAT);
	/** Crush depth per zone, eight bits each. */
	private static final TrackedData<Long> DAMAGE = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.LONG);
	private static final TrackedData<Integer> PARTS = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.INTEGER);
	private static final TrackedData<Float> ENGINE_HEALTH = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.FLOAT);

	/** Set by the client entrypoint; sends the locally simulated state to the server. */
	public static Consumer<GolfEntity> clientStateSender = car -> {
	};

	/** Set by the client entrypoint; reports a crash the local driver's simulation detected. */
	public static ImpactSender clientImpactSender = (forward, lateral, vertical) -> {
	};

	@FunctionalInterface
	public interface ImpactSender {
		void send(float forward, float lateral, float vertical);
	}

	// Driver inputs, written by the client key handler each tick
	public float inThrottle;
	public float inBrake;
	public float inSteer;

	// Drivetrain state; authoritative on the simulating side, mirrored from the tracker elsewhere
	private int gear;
	private float rpm;
	private float speed;
	private float steer;
	private float throttle;
	private int driveFlags;
	private float brake;
	private double shiftTimer;
	private double autoShiftCooldown;
	private int reverseHold;
	/** Yaw rate in degrees per tick left over from an off-centre impact. */
	private float spin;
	private int impactCooldown;

	// Server bookkeeping
	private int crankTicks;
	private float damageTaken;
	private float recentSpeed;
	private int impactGuard;
	private int fireTicks;
	private final Set<BlockPos> glow = new HashSet<>();
	private final SimpleInventory trunk = new SimpleInventory(27);

	// Interpolation for sides that do not simulate
	private int lerpSteps;
	private double lerpX;
	private double lerpY;
	private double lerpZ;
	private double lerpYaw;
	private double lerpPitch;
	private float yawDelta;
	private float lastYaw;

	// Client-side animation
	public float wheelRot;
	public float prevWheelRot;
	public float prevSteer;
	public float prevRpm;
	public float wiperPhase;
	public float prevWiperPhase;
	public float bodyPitch;
	public float prevBodyPitch;
	public float bodyRoll;
	public float prevBodyRoll;
	public double visualY = Double.NaN;
	public double prevVisualY;
	public float terrainPitch;
	public float prevTerrainPitch;
	private int blinkStart;
	private boolean wasSignalling;
	private float animSpeed;

	public GolfEntity(EntityType<? extends GolfEntity> type, World world) {
		super(type, world);
		this.intersectionChecked = true;
	}

	@Override
	protected void initDataTracker(DataTracker.Builder builder) {
		builder.add(ENGINE, ENGINE_OFF);
		builder.add(LIGHTS, LIGHTS_OFF);
		builder.add(FLAGS, F_HANDBRAKE);
		builder.add(COLOR, DEFAULT_COLOR);
		builder.add(FUEL, 30f);
		builder.add(ODOMETER, 0f);
		builder.add(GEAR, 0);
		builder.add(DRIVE_FLAGS, 0);
		builder.add(RPM, 0f);
		builder.add(SPEED, 0f);
		builder.add(STEER, 0f);
		builder.add(THROTTLE, 0f);
		builder.add(DAMAGE, 0L);
		builder.add(PARTS, 0);
		builder.add(ENGINE_HEALTH, 1f);
	}

	// ------------------------------------------------------------------ state access

	public int getEngineState() {
		return this.dataTracker.get(ENGINE);
	}

	public boolean isEngineRunning() {
		return getEngineState() == ENGINE_RUNNING;
	}

	public int getLights() {
		return this.dataTracker.get(LIGHTS);
	}

	public int getFlags() {
		return this.dataTracker.get(FLAGS);
	}

	public boolean hasSwitch(int flag) {
		return (getFlags() & flag) != 0;
	}

	private void setSwitch(int flag, boolean on) {
		int flags = getFlags();
		this.dataTracker.set(FLAGS, on ? flags | flag : flags & ~flag);
	}

	public int getColor() {
		return this.dataTracker.get(COLOR);
	}

	public float getFuel() {
		return this.dataTracker.get(FUEL);
	}

	public float getOdometer() {
		return this.dataTracker.get(ODOMETER);
	}

	public int getGear() {
		return this.gear;
	}

	public float getRpm() {
		return this.rpm;
	}

	/** Signed forward speed in metres (blocks) per second. */
	public float getSpeed() {
		return this.speed;
	}

	public float getSteer() {
		return this.steer;
	}

	public float getThrottle() {
		return this.throttle;
	}

	public boolean hasDriveFlag(int flag) {
		return (this.driveFlags & flag) != 0;
	}

	/** Crush depth of a body zone, 0 (straight) to 1 (written off). */
	public float getZoneDamage(int zone) {
		return (this.dataTracker.get(DAMAGE) >>> (zone * 8) & 0xFF) / 255f;
	}

	private float[] zones() {
		float[] zones = new float[ZONES];
		for (int i = 0; i < ZONES; i++) {
			zones[i] = getZoneDamage(i);
		}
		return zones;
	}

	private void setZones(float[] zones) {
		long packed = 0;
		for (int i = 0; i < ZONES; i++) {
			packed |= (long) Math.round(MathHelper.clamp(zones[i], 0f, 1f) * 255f) << (i * 8);
		}
		this.dataTracker.set(DAMAGE, packed);
	}

	/** Average crush over all zones, 0 to 1. */
	public float getBodyDamage() {
		float sum = 0;
		for (float zone : zones()) {
			sum += zone;
		}
		return sum / ZONES;
	}

	public int getParts() {
		return this.dataTracker.get(PARTS);
	}

	public boolean isBroken(int part) {
		return (getParts() & part) != 0;
	}

	public boolean isTyreFlat(int wheel) {
		return isBroken(P_TYRE << wheel);
	}

	/** 1 is a healthy engine; it loses power as this drops and stops for good at 0. */
	public float getEngineHealth() {
		return this.dataTracker.get(ENGINE_HEALTH);
	}

	public boolean isDamaged() {
		return this.dataTracker.get(DAMAGE) != 0L || getParts() != 0 || getEngineHealth() < 1f;
	}

	public boolean isHighBeamOn() {
		return getLights() == LIGHTS_LOW && hasSwitch(F_HIGH_BEAM);
	}

	public boolean isSignalling(boolean left) {
		return hasSwitch(F_HAZARD) || hasSwitch(left ? F_LEFT : F_RIGHT);
	}

	/** True during the lit half of the indicator relay cycle. */
	public boolean isBlinkLit() {
		return (this.age - this.blinkStart) % BLINK_PERIOD < BLINK_PERIOD / 2;
	}

	public boolean isReverseLightOn() {
		return this.gear < 0 && getEngineState() != ENGINE_OFF;
	}

	/** Front wheel angle in degrees, positive to the left. */
	public float getWheelAngle(float tickDelta) {
		float s = MathHelper.lerp(tickDelta, this.prevSteer, this.steer);
		return (float) Math.toDegrees(s * maxSteerAngle(Math.abs(this.speed), 1.0));
	}

	// ------------------------------------------------------------------ tick

	@Override
	public void tick() {
		this.prevSteer = this.steer;
		this.prevRpm = this.rpm;
		super.tick();

		if (isLogicalSideForUpdatingMovement()) {
			this.lerpSteps = 0;
			updateTrackedPosition(getX(), getY(), getZ());
			if (getControllingPassenger() == null) {
				this.inThrottle = 0;
				this.inBrake = 0;
				this.inSteer = 0;
			}
			simulate();
			if (getWorld().isClient) {
				clientStateSender.accept(this);
			} else {
				pushTrackers();
			}
		} else {
			if (this.lerpSteps > 0) {
				lerpPosAndRotation(this.lerpSteps, this.lerpX, this.lerpY, this.lerpZ, this.lerpYaw, this.lerpPitch);
				this.lerpSteps--;
			}
			pullTrackers();
			setVelocity(Vec3d.ZERO);
		}

		this.yawDelta = MathHelper.wrapDegrees(getYaw() - this.lastYaw);
		this.lastYaw = getYaw();
		if (getWorld().isClient) {
			clientTick();
		} else {
			serverTick();
		}
		checkBlockCollision();
	}

	private void pushTrackers() {
		this.dataTracker.set(GEAR, this.gear);
		this.dataTracker.set(DRIVE_FLAGS, this.driveFlags);
		this.dataTracker.set(RPM, this.rpm);
		this.dataTracker.set(SPEED, this.speed);
		this.dataTracker.set(STEER, this.steer);
		this.dataTracker.set(THROTTLE, this.throttle);
	}

	private void pullTrackers() {
		this.gear = this.dataTracker.get(GEAR);
		this.driveFlags = this.dataTracker.get(DRIVE_FLAGS);
		this.rpm = this.dataTracker.get(RPM);
		this.speed = this.dataTracker.get(SPEED);
		this.steer = this.dataTracker.get(STEER);
		this.throttle = this.dataTracker.get(THROTTLE);
	}

	public void applyDriverState(CarStatePayload state) {
		this.gear = MathHelper.clamp(state.gear(), -1, 5);
		this.rpm = MathHelper.clamp(state.rpm(), 0f, 8000f);
		this.speed = MathHelper.clamp(state.speed(), -80f, 80f);
		this.steer = MathHelper.clamp(state.steer(), -1f, 1f);
		this.throttle = MathHelper.clamp(state.throttle(), 0f, 1f);
		this.driveFlags = state.flags() & 7;
		pushTrackers();
	}

	// ------------------------------------------------------------------ physics

	private static double torqueAt(double rpm) {
		for (int i = 1; i < TORQUE_CURVE.length; i++) {
			if (rpm <= TORQUE_CURVE[i][0]) {
				float[] a = TORQUE_CURVE[i - 1];
				float[] b = TORQUE_CURVE[i];
				return a[1] + (b[1] - a[1]) * (rpm - a[0]) / (b[0] - a[0]);
			}
		}
		return 0;
	}

	/** Pumping and friction losses with the throttle closed, in N·m. */
	private static double engineBrakeTorque(double rpm) {
		return 18 + 0.011 * rpm;
	}

	private static double maxSteerAngle(double absSpeed, double grip) {
		// Full lock when slow; at speed the wheel only turns a little past the tyres' grip limit
		return Math.min(MAX_STEER, Math.atan(1.3 * Math.max(grip, 0.3) * G * WHEELBASE / Math.max(absSpeed * absSpeed, 1.0)));
	}

	private double totalRatio(int g) {
		return g == 0 ? 0 : (g < 0 ? -REVERSE_RATIO : RATIOS[g]) * FINAL_DRIVE;
	}

	private double surfaceGrip() {
		float slip = getWorld().getBlockState(getVelocityAffectingPos()).getBlock().getSlipperiness();
		if (slip > 0.9f) {
			return 0.15;
		}
		if (slip > 0.7f) {
			return 0.45;
		}
		return getWorld().hasRain(getBlockPos().up(2)) ? 0.8 : 1.0;
	}

	/** Moves the gear lever one slot along R-N-1-2-3-4-5. Called on the simulating side. */
	public boolean shift(int direction) {
		int target = MathHelper.clamp(this.gear + direction, -1, 5);
		if (target == this.gear) {
			return false;
		}
		if (target < 0 && this.speed > 1.5f || target > 0 && this.speed < -1.5f) {
			return false;
		}
		if (target > 0 && Math.abs(this.speed) / TIRE_RADIUS * RPM_PER_RAD * totalRatio(target) > 7200) {
			return false;
		}
		this.gear = target;
		this.shiftTimer = target != 0 && Math.abs(this.speed) > 1 ? 0.22 : 0.05;
		this.autoShiftCooldown = 0.6;
		return true;
	}

	private void autoShift(boolean running) {
		float absSpeed = Math.abs(this.speed);
		if (this.gear <= 0) {
			boolean wantsForward = this.gear == 0 ? this.inThrottle > 0 : this.inThrottle > 0 && absSpeed < 0.5f;
			if (wantsForward) {
				this.gear = 1;
				this.reverseHold = 0;
			} else if (this.gear == 0 && this.inBrake > 0 && absSpeed < 0.5f && ++this.reverseHold > 8) {
				this.gear = -1;
			}
			return;
		}
		if (this.inBrake > 0 && this.inThrottle == 0 && absSpeed < 0.3f) {
			if (++this.reverseHold > 8) {
				this.gear = -1;
			}
			return;
		}
		this.reverseHold = 0;
		if (!running || this.autoShiftCooldown > 0) {
			return;
		}
		if (this.gear < 5 && this.rpm > 2600 + 3900 * this.throttle) {
			shift(1);
		} else if (this.gear > 1) {
			double lowerRpm = this.rpm * RATIOS[this.gear - 1] / RATIOS[this.gear];
			if (this.rpm < 1500 || this.throttle > 0.9f && this.rpm < 3200 && lowerRpm < 5600) {
				shift(-1);
			}
		}
	}

	private void simulate() {
		boolean running = isEngineRunning();
		boolean handbrake = hasSwitch(F_HANDBRAKE);
		boolean auto = hasSwitch(F_AUTO_SHIFT) && getControllingPassenger() != null;
		if (auto) {
			autoShift(running);
		}
		// In reverse the automatic mode swaps the pedals so "back" keeps meaning "go backwards"
		boolean swapped = auto && this.gear < 0;
		float wantThrottle = swapped ? this.inBrake : this.inThrottle;
		float wantBrake = swapped ? this.inThrottle : this.inBrake;
		this.throttle += MathHelper.clamp(wantThrottle - this.throttle, -0.3f, 0.2f);
		this.brake += MathHelper.clamp(wantBrake - this.brake, -0.4f, 0.3f);
		float steerRate = this.inSteer == 0 || Math.signum(this.inSteer) != Math.signum(this.steer) ? 0.22f : 0.14f;
		this.steer += MathHelper.clamp(this.inSteer - this.steer, -steerRate, steerRate);

		Vec3d vel = getVelocity();
		double yaw = Math.toRadians(getYaw());
		double fx = -Math.sin(yaw);
		double fz = Math.cos(yaw);
		double vF = (vel.x * fx + vel.z * fz) * 20;
		double vL = (vel.x * fz - vel.z * fx) * 20;
		boolean ground = isOnGround();
		boolean water = isTouchingWater();
		double grip = ground ? surfaceGrip() * damagedGrip() : 0;
		double thr = running ? this.throttle : 0;
		double power = enginePower();
		double pull = steeringPull();
		double rolling = 0.013 * rollingDrag();
		double r = this.rpm;
		int flags = this.brake > 0.1f ? D_BRAKE : 0;

		final int steps = 4;
		final double dt = 0.05 / steps;
		for (int i = 0; i < steps; i++) {
			double absV = Math.abs(vF);
			double total = totalRatio(this.gear);
			double drive = 0;
			double hold = 0;
			if (this.shiftTimer > 0) {
				this.shiftTimer -= dt;
			}
			if (this.gear != 0 && this.shiftTimer <= 0) {
				double wheelRpm = vF / TIRE_RADIUS * RPM_PER_RAD * total;
				if (!running) {
					// Parked in gear: the wheels have to turn the dead engine over
					r = MathHelper.clamp(Math.abs(wheelRpm), 0, 7000);
					hold = (70 + 0.02 * r) * Math.abs(total) / TIRE_RADIUS;
				} else if (wheelRpm < CLUTCH_RPM) {
					// Clutch slipping: pulling away, or coasting below idle speed
					if (thr > 0.02) {
						r += (1300 + thr * 1700 - r) * Math.min(1, 8 * dt);
						drive = torqueAt(r) * thr * power * total * DRIVELINE_EFFICIENCY / TIRE_RADIUS;
					} else {
						r += (IDLE_RPM - r) * Math.min(1, 6 * dt);
					}
				} else {
					r = wheelRpm;
					double torque = r >= LIMIT_RPM ? -engineBrakeTorque(r) : torqueAt(r) * thr * power - engineBrakeTorque(r) * (1 - thr);
					drive = torque * total * DRIVELINE_EFFICIENCY / TIRE_RADIUS;
				}
			} else {
				double target = running ? IDLE_RPM + thr * (LIMIT_RPM + 300 - IDLE_RPM) : 0;
				double rate = (target > r ? 9000 * (0.3 + thr) : 3500) * dt;
				r += MathHelper.clamp(target - r, -rate, rate);
				if (r > LIMIT_RPM) {
					r = LIMIT_RPM - 350;
				}
			}

			// Front-wheel drive: the driven axle carries a little under 60% of the weight
			double traction = grip * MASS * G * 0.58;
			if (Math.abs(drive) > traction) {
				if (Math.abs(drive) > traction * 1.04 && absV < 14) {
					flags |= D_WHEELSPIN;
				}
				drive = Math.signum(drive) * traction;
			}
			double resist = DRAG * vF * vF;
			if (ground) {
				resist += rolling * MASS * G + this.brake * grip * MASS * G + (handbrake ? 0.42 * grip * MASS * G : 0) + Math.min(hold, traction);
			}
			if (water) {
				resist += 2500 + 600 * absV;
			}
			vF += drive / MASS * dt;
			double dec = resist / MASS * dt;
			vF = Math.abs(vF) <= dec ? 0 : vF - Math.signum(vF) * dec;

			if (ground) {
				// Bent suspension and flat tyres drag the car to one side once it is rolling
				double wheel = MathHelper.clamp(this.steer + pull * Math.min(1, absV / 4), -1, 1);
				double yawRate = vF * Math.tan(wheel * maxSteerAngle(absV, grip)) / WHEELBASE;
				boolean rearLoose = handbrake && absV > 3;
				if (rearLoose && Math.abs(vL) > 0.5) {
					yawRate *= 1.6;
				}
				double d = yawRate * dt;
				yaw -= d;
				// The heading turned; the momentum did not. Whatever the tyres cannot pull back is a slide.
				double c = Math.cos(d);
				double s = Math.sin(d);
				double nf = vF * c + vL * s;
				vL = -vF * s + vL * c;
				vF = nf;
				double lateral = grip * G * (rearLoose ? 0.35 : 1.0) * dt;
				vL -= MathHelper.clamp(vL, -lateral, lateral);
			}
		}
		if (this.autoShiftCooldown > 0) {
			this.autoShiftCooldown -= 0.05;
		}
		if (ground && Math.abs(vL) > 1.2) {
			flags |= D_SKID;
		}
		this.rpm = (float) r;
		this.speed = (float) vF;
		this.driveFlags = flags;

		if (this.spin != 0) {
			yaw += Math.toRadians(this.spin);
			this.spin = Math.abs(this.spin) < 0.1f ? 0 : this.spin * 0.78f;
		}
		fx = -Math.sin(yaw);
		fz = Math.cos(yaw);
		double vy = vel.y - (hasNoGravity() ? 0 : 0.08);
		if (water) {
			vy = Math.max(vy, -0.12);
		}
		setYaw((float) Math.toDegrees(yaw));
		Vec3d motion = new Vec3d((fx * vF + fz * vL) / 20, vy, (fz * vF - fx * vL) / 20);
		Vec3d limited = limitByOverhangs(motion, fx, fz);
		setVelocity(limited);
		move(MovementType.SELF, getVelocity());
		detectImpact(motion, limited, fx, fz, ground);
		Vec3d after = getVelocity();
		setVelocity(after.x, after.y * 0.98, after.z);
	}

	/**
	 * A crash is whatever velocity the collision took out of the car in one tick. Its direction in the car's
	 * frame says where the body was hit.
	 */
	private void detectImpact(Vec3d wanted, Vec3d limited, double fx, double fz, boolean wasOnGround) {
		if (this.impactCooldown > 0) {
			this.impactCooldown--;
			return;
		}
		Vec3d after = getVelocity();
		float forward = 0;
		float lateral = 0;
		// Only a collision counts: soul sand and honey also slow the car within a tick. An axis that was
		// blocked loses all its speed, even if the car could still close a gap to the obstacle this tick.
		boolean hitX = limited.x != wanted.x || this.horizontalCollision && after.x == 0 && limited.x != 0;
		boolean hitZ = limited.z != wanted.z || this.horizontalCollision && after.z == 0 && limited.z != 0;
		double dx = hitX ? -wanted.x * 20 : 0;
		double dz = hitZ ? -wanted.z * 20 : 0;
		forward = (float) (dx * fx + dz * fz);
		lateral = (float) (dx * fz - dz * fx);
		float vertical = !wasOnGround && isOnGround() && wanted.y < 0 ? (float) -wanted.y : 0;
		float severity = MathHelper.sqrt(forward * forward + lateral * lateral);
		if (severity < MIN_IMPACT && vertical < MIN_LANDING) {
			return;
		}
		this.impactCooldown = 5;
		if (severity >= MIN_IMPACT) {
			// Steel is not elastic: a little rebound, and a hit away from the centre of mass turns the car
			setVelocity(hitX ? -wanted.x * 0.1 : after.x, after.y, hitZ ? -wanted.z * 0.1 : after.z);
			float end = -forward / severity;
			this.spin = MathHelper.clamp(this.spin - lateral * end * 0.9f, -14f, 14f);
		}
		if (getWorld().isClient) {
			clientImpactSender.send(forward, lateral, vertical);
		} else {
			applyImpact(forward, lateral, vertical, true);
		}
	}

	private int flatTyres() {
		return Integer.bitCount(getParts() & P_TYRES);
	}

	private double damagedGrip() {
		return Math.max(0.4, 1.0 - 0.2 * getBodyDamage() - 0.12 * flatTyres());
	}

	/** Rolling resistance multiplier: flat tyres and bodywork rubbing on the wheels. */
	private double rollingDrag() {
		return 1.0 + 3.0 * flatTyres()
				+ 6.0 * Math.max(getZoneDamage(Z_FRONT_L), getZoneDamage(Z_FRONT_R))
				+ 3.0 * Math.max(getZoneDamage(Z_REAR_L), getZoneDamage(Z_REAR_R));
	}

	/** Steering offset from bent suspension and flat tyres, positive to the left. */
	private double steeringPull() {
		double pull = (getZoneDamage(Z_FRONT_L) - getZoneDamage(Z_FRONT_R)) * 0.15;
		pull += (isTyreFlat(0) ? 0.12 : 0) - (isTyreFlat(1) ? 0.12 : 0);
		pull += (isTyreFlat(2) ? 0.05 : 0) - (isTyreFlat(3) ? 0.05 : 0);
		return pull;
	}

	/** Share of its torque a damaged engine still delivers this tick; a badly hurt one misfires. */
	private double enginePower() {
		float health = getEngineHealth();
		if (health <= 0.05f) {
			return 0;
		}
		double power = 0.3 + 0.7 * health;
		if (health < 0.55f && this.random.nextFloat() < (0.55f - health) * 0.6f) {
			power *= 0.1;
		}
		return power;
	}

	/**
	 * The hitbox is a square around the cabin, so the nose and tail get their own collision probes.
	 * They sit above step height: kerbs and single blocks are climbed, walls stop the car.
	 */
	private Vec3d limitByOverhangs(Vec3d motion, double fx, double fz) {
		if (motion.x == 0 && motion.z == 0) {
			return motion;
		}
		Vec3d horizontal = new Vec3d(motion.x, 0, motion.z);
		for (double offset : new double[] {1.7, -1.7}) {
			double cx = getX() + fx * offset;
			double cz = getZ() + fz * offset;
			Box probe = new Box(cx - 0.7, getY() + 1.15, cz - 0.7, cx + 0.7, getY() + 1.5, cz + 0.7);
			horizontal = Entity.adjustMovementForCollisions(this, horizontal, probe, getWorld(), List.of());
			// Turning on the spot can swing a probe into a wall, and a box that already overlaps a block is no
			// longer stopped by it. Such an end may back out but not push further in.
			if (getWorld().getBlockCollisions(this, probe.offset(horizontal).contract(0.08, 0, 0.08)).iterator().hasNext()) {
				double inward = (horizontal.x * fx + horizontal.z * fz) * Math.signum(offset);
				if (inward > 0) {
					horizontal = horizontal.subtract(fx * inward * Math.signum(offset), 0, fz * inward * Math.signum(offset));
				}
			}
		}
		return new Vec3d(horizontal.x, motion.y, horizontal.z);
	}

	@Override
	public float getStepHeight() {
		return 1.0f;
	}

	@Override
	protected MoveEffect getMoveEffect() {
		return MoveEffect.EVENTS;
	}

	// ------------------------------------------------------------------ server

	private void serverTick() {
		int engine = getEngineState();
		if (engine == ENGINE_CRANKING && --this.crankTicks <= 0) {
			// A damaged engine may need several attempts
			float health = getEngineHealth();
			boolean fires = getFuel() > 0 && getFluidHeight(FluidTags.WATER) < 0.9 && health > 0.05f && this.random.nextFloat() < 0.35f + health * 1.3f;
			this.dataTracker.set(ENGINE, fires ? ENGINE_RUNNING : ENGINE_OFF);
			if (fires && getControllingPassenger() == null) {
				this.rpm = 1400;
			}
		} else if (engine == ENGINE_RUNNING) {
			double kw = torqueAt(this.rpm) * this.throttle * this.rpm / 9549.0;
			float fuel = getFuel() - (float) ((0.00028 + kw * 0.000105) / 20);
			this.dataTracker.set(FUEL, Math.max(0f, fuel));
			if (fuel <= 0 || getFluidHeight(FluidTags.WATER) > 0.9) {
				this.dataTracker.set(ENGINE, ENGINE_OFF);
				playSound(SoundEvents.BLOCK_FIRE_EXTINGUISH, 0.6f, 0.7f);
			}
		}
		float absSpeed = Math.abs(this.speed);
		if (absSpeed > 0.05f) {
			this.dataTracker.set(ODOMETER, getOdometer() + absSpeed / 20000f);
		}
		if (getControllingPassenger() == null && hasSwitch(F_HORN)) {
			setSwitch(F_HORN, false);
		}

		this.recentSpeed = Math.max(absSpeed, this.recentSpeed * 0.9f);
		if (this.impactGuard > 0) {
			this.impactGuard--;
		}
		tickDamage();

		if (absSpeed > 3f) {
			runOver(absSpeed);
		}
		if (this.age % 2 == 0) {
			updateGlow();
		}
		if (this.damageTaken > 0) {
			this.damageTaken -= 0.25f;
		}
	}

	private void runOver(float absSpeed) {
		double yaw = Math.toRadians(getYaw());
		double dir = Math.signum(this.speed);
		double fx = -Math.sin(yaw) * dir;
		double fz = Math.cos(yaw) * dir;
		Box zone = getBoundingBox().expand(0.1, 0, 0.1).offset(fx * 1.3, 0, fz * 1.3);
		DamageSource source = new DamageSource(
				getWorld().getRegistryManager().get(RegistryKeys.DAMAGE_TYPE).entryOf(GolfGti.RUN_OVER), this, getControllingPassenger());
		for (Entity entity : getWorld().getOtherEntities(this, zone, e -> e instanceof LivingEntity && e.isAlive() && !e.isSpectator() && !isConnectedThroughVehicle(e))) {
			if (entity.damage(source, (absSpeed - 2f) * 0.7f)) {
				entity.addVelocity(fx * absSpeed * 0.05, 0.25 + absSpeed * 0.01, fz * absSpeed * 0.05);
				entity.velocityModified = true;
				// A body dents the panel it lands on, the bigger the worse
				float blow = Math.min(absSpeed * 0.3f * Math.min(1.5f, entity.getWidth()), 9f);
				applyImpact((float) -dir * blow, (this.random.nextFloat() - 0.5f) * blow * 0.4f, 0, false);
			}
		}
	}

	// ------------------------------------------------------------------ crash damage

	/** A crash reported by the driver's client. The claim is bounded by what the server saw the car doing. */
	public void applyDriverImpact(CarImpactPayload impact) {
		if (this.impactGuard > 0) {
			return;
		}
		this.impactGuard = 3;
		float limit = this.recentSpeed * 1.2f + 5f;
		float forward = Float.isFinite(impact.forward()) ? MathHelper.clamp(impact.forward(), -limit, limit) : 0;
		float lateral = Float.isFinite(impact.lateral()) ? MathHelper.clamp(impact.lateral(), -limit, limit) : 0;
		float vertical = Float.isFinite(impact.vertical()) ? MathHelper.clamp(impact.vertical(), 0f, 3.9f) : 0;
		applyImpact(forward, lateral, vertical, true);
	}

	private static int brokenBy(float[] zones) {
		float nose = Math.max(zones[Z_FRONT_L], zones[Z_FRONT_R]);
		float tail = Math.max(zones[Z_REAR_L], zones[Z_REAR_R]);
		return (zones[Z_FRONT_L] > 0.3f ? P_HEAD_L : 0) | (zones[Z_FRONT_R] > 0.3f ? P_HEAD_R : 0)
				| (zones[Z_REAR_L] > 0.3f ? P_TAIL_L : 0) | (zones[Z_REAR_R] > 0.3f ? P_TAIL_R : 0)
				| (nose > 0.55f ? P_WINDSCREEN : 0) | (tail > 0.55f ? P_REAR_GLASS : 0)
				| (zones[Z_SIDE_L] > 0.4f ? P_GLASS_L : 0) | (zones[Z_SIDE_R] > 0.4f ? P_GLASS_R : 0)
				| (nose > 0.5f ? P_RADIATOR : 0) | (tail > 0.7f ? P_FUEL_LEAK : 0);
	}

	/**
	 * Applies the change of velocity (m/s, in the car's frame: forward and to the left) that a collision forced on
	 * the car, plus the downward speed of a landing in blocks per tick. Soft hits, such as a mob, are not solid.
	 */
	private void applyImpact(float forward, float lateral, float vertical, boolean solid) {
		if (getWorld().isClient || isRemoved()) {
			return;
		}
		float severity = MathHelper.sqrt(forward * forward + lateral * lateral);
		float[] zones = zones();
		int parts = getParts();
		float health = getEngineHealth();
		float hurt = 0;
		float contactF = 0;
		float contactL = 0;

		if (severity >= MIN_IMPACT) {
			// Crush grows a little faster than speed: about a quarter at 30 km/h, half at 50, total near 85
			float crush = (float) Math.pow(Math.min(1.2f, (severity - 2f) / 21f), 1.25);
			contactF = -forward / severity;
			contactL = -lateral / severity;
			float front = Math.max(0f, contactF);
			float rear = Math.max(0f, -contactF);
			float left = Math.max(0f, contactL);
			float right = Math.max(0f, -contactL);
			// Which corner takes more of an end-on hit depends on its angle, and a little on luck
			float offset = MathHelper.clamp(contactL * 1.5f + (this.random.nextFloat() - 0.5f) * 0.5f, -1f, 1f);
			float[] added = new float[ZONES];
			added[Z_FRONT_L] = crush * front * (0.8f + 0.5f * offset);
			added[Z_FRONT_R] = crush * front * (0.8f - 0.5f * offset);
			added[Z_REAR_L] = crush * rear * (0.8f + 0.5f * offset);
			added[Z_REAR_R] = crush * rear * (0.8f - 0.5f * offset);
			added[Z_SIDE_L] = crush * left * left;
			added[Z_SIDE_R] = crush * right * right;
			for (int i = 0; i < ZONES; i++) {
				zones[i] = Math.min(1f, zones[i] + added[i]);
			}
			for (int wheel = 0; wheel < 4; wheel++) {
				if (added[wheel] > 0.4f && this.random.nextFloat() < 0.4f) {
					parts |= P_TYRE << wheel;
				}
			}
			// The engine sits right behind the front bumper
			health -= crush * (front * 0.55f + rear * 0.05f + (left + right) * 0.1f);
			if (solid) {
				hurt = Math.max(0f, severity - 9f) * 0.7f * (1f + 0.3f * (left + right));
			}
			playSound(GolfGti.CRASH, MathHelper.clamp(severity / 20f, 0.4f, 1.2f), 0.9f + this.random.nextFloat() * 0.2f);
			if (health <= 0f && severity > 20f && this.random.nextFloat() < 0.6f) {
				parts |= P_FIRE;
			}
		}

		if (vertical >= MIN_LANDING) {
			float slam = Math.min(1f, (vertical - MIN_LANDING) / 0.8f);
			for (int wheel = 0; wheel < 4; wheel++) {
				zones[wheel] = Math.min(1f, zones[wheel] + 0.04f + 0.1f * slam);
				if (this.random.nextFloat() < 0.35f * slam) {
					parts |= P_TYRE << wheel;
				}
			}
			health -= 0.1f * slam;
			hurt = Math.max(hurt, (vertical - 1f) * 8f);
			playSound(GolfGti.CRASH, 0.4f + 0.5f * slam, 0.7f);
		}

		parts |= brokenBy(zones);
		int broke = parts & ~getParts();
		if (getWorld() instanceof ServerWorld world) {
			Vec3d at = toWorld(contactL * 0.9, 0.8, contactF * 2.1);
			if (severity >= MIN_IMPACT && solid) {
				world.spawnParticles(ParticleTypes.CRIT, at.x, at.y, at.z, 4 + (int) (severity * 1.2f), 0.3, 0.2, 0.3, 0.3);
			}
			if ((broke & (P_HEAD_L | P_HEAD_R | P_TAIL_L | P_TAIL_R | P_WINDSCREEN | P_REAR_GLASS | P_GLASS_L | P_GLASS_R)) != 0) {
				world.spawnParticles(new BlockStateParticleEffect(ParticleTypes.BLOCK, Blocks.GLASS.getDefaultState()),
						at.x, at.y + 0.2, at.z, 24, 0.5, 0.25, 0.5, 0.1);
				playSound(SoundEvents.BLOCK_GLASS_BREAK, 0.9f, 0.9f + this.random.nextFloat() * 0.2f);
			}
		}
		if ((broke & P_RADIATOR) != 0) {
			playSound(SoundEvents.BLOCK_FIRE_EXTINGUISH, 0.7f, 1.3f);
		}
		if ((broke & P_TYRES) != 0) {
			playSound(SoundEvents.ENTITY_GENERIC_EXPLODE.value(), 0.25f, 1.9f);
		}
		if ((broke & P_FIRE) != 0) {
			this.fireTicks = 500;
		}
		setZones(zones);
		this.dataTracker.set(PARTS, parts);
		this.dataTracker.set(ENGINE_HEALTH, MathHelper.clamp(health, 0f, 1f));
		if (hurt > 0.5f) {
			for (Entity passenger : getPassengerList()) {
				passenger.damage(getDamageSources().flyIntoWall(), hurt);
			}
		}
		if (severity >= MIN_IMPACT && solid) {
			shuntOtherCars(forward, lateral, contactF, contactL);
		}
	}

	/** A car that was hit takes the opposite blow, and rolls away if nobody is holding it. */
	private void shuntOtherCars(float forward, float lateral, float contactF, float contactL) {
		double yaw = Math.toRadians(getYaw());
		double fx = -Math.sin(yaw);
		double fz = Math.cos(yaw);
		double dvx = -(fx * forward + fz * lateral) * 0.8;
		double dvz = -(fz * forward - fx * lateral) * 0.8;
		Vec3d at = toWorld(contactL * 1.1, 0.8, contactF * 2.4);
		Box reach = new Box(at.x - 0.9, at.y - 0.8, at.z - 0.9, at.x + 0.9, at.y + 0.8, at.z + 0.9);
		for (Entity entity : getWorld().getOtherEntities(this, reach, e -> e instanceof GolfEntity)) {
			GolfEntity other = (GolfEntity) entity;
			double otherYaw = Math.toRadians(other.getYaw());
			double ox = -Math.sin(otherYaw);
			double oz = Math.cos(otherYaw);
			other.applyImpact((float) (dvx * ox + dvz * oz), (float) (dvx * oz - dvz * ox), 0, false);
			if (other.getControllingPassenger() == null) {
				other.addVelocity(dvx / 20 * 0.6, 0, dvz / 20 * 0.6);
			}
		}
	}

	private void tickDamage() {
		int parts = getParts();
		if (parts == 0 && getEngineHealth() >= 1f) {
			return;
		}
		float health = getEngineHealth();
		boolean running = isEngineRunning();
		if (running && (parts & P_RADIATOR) != 0 && health > 0f) {
			// No coolant: the harder the engine works, the sooner it seizes
			health = Math.max(0f, health - 0.0002f - this.rpm / 7000f * 0.0005f);
			if (health <= 0f && this.random.nextFloat() < 0.3f) {
				parts |= P_FIRE;
				this.fireTicks = 500;
			}
			this.dataTracker.set(ENGINE_HEALTH, health);
		}
		if (running && health <= 0.05f) {
			this.dataTracker.set(ENGINE, ENGINE_OFF);
			playSound(SoundEvents.BLOCK_FIRE_EXTINGUISH, 0.8f, 0.6f);
		}
		if ((parts & P_FUEL_LEAK) != 0 && getFuel() > 0f) {
			this.dataTracker.set(FUEL, Math.max(0f, getFuel() - 0.012f));
		}
		if ((parts & P_FIRE) != 0) {
			if (--this.fireTicks <= 0 || isTouchingWater()) {
				parts &= ~P_FIRE;
				playSound(SoundEvents.BLOCK_FIRE_EXTINGUISH, 0.8f, 1.0f);
			} else {
				this.dataTracker.set(ENGINE_HEALTH, 0f);
				if (this.age % 20 == 0) {
					playSound(SoundEvents.BLOCK_FIRE_AMBIENT, 1.0f, 0.9f);
					for (Entity passenger : getPassengerList()) {
						passenger.setOnFireFor(3);
					}
				}
			}
		}
		this.dataTracker.set(PARTS, parts);
	}

	/** One ingot beats out a quarter of the crush and brings back the parts that zone had broken. */
	private void repair() {
		float[] zones = zones();
		for (int i = 0; i < ZONES; i++) {
			zones[i] = Math.max(0f, zones[i] - 0.25f);
		}
		setZones(zones);
		this.dataTracker.set(PARTS, getParts() & brokenBy(zones));
		this.dataTracker.set(ENGINE_HEALTH, Math.min(1f, getEngineHealth() + 0.25f));
		this.fireTicks = 0;
	}

	/** Keeps invisible light blocks where the headlights land so the road ahead is really lit. */
	private void updateGlow() {
		Set<BlockPos> wanted = new HashSet<>();
		if (getLights() == LIGHTS_LOW && !isRemoved() && !(isBroken(P_HEAD_L) && isBroken(P_HEAD_R))) {
			World world = getWorld();
			double yaw = Math.toRadians(getYaw());
			double fx = -Math.sin(yaw);
			double fz = Math.cos(yaw);
			Vec3d origin = getPos().add(fx * 2.3, 0.9, fz * 2.3);
			double[] reach = isHighBeamOn() ? new double[] {4, 9, 15, 22} : new double[] {4, 9};
			for (double distance : reach) {
				Vec3d target = origin.add(fx * distance, 0, fz * distance);
				BlockHitResult hit = world.raycast(new RaycastContext(origin, target, RaycastContext.ShapeType.COLLIDER, RaycastContext.FluidHandling.NONE, this));
				boolean blocked = hit.getType() != HitResult.Type.MISS;
				Vec3d spot = blocked ? hit.getPos().subtract(fx * 0.6, 0, fz * 0.6) : target;
				BlockPos pos = BlockPos.ofFloored(spot);
				if (canGlowAt(pos)) {
					wanted.add(pos);
				} else if (canGlowAt(pos.up())) {
					wanted.add(pos.up());
				}
				if (blocked) {
					break;
				}
			}
		}
		for (BlockPos pos : this.glow) {
			if (!wanted.contains(pos) && getWorld().getBlockState(pos).isOf(GolfGti.HEADLIGHT_GLOW)) {
				getWorld().setBlockState(pos, Blocks.AIR.getDefaultState(), Block.NOTIFY_LISTENERS);
			}
		}
		this.glow.clear();
		for (BlockPos pos : wanted) {
			if (getWorld().getBlockState(pos).isAir()) {
				getWorld().setBlockState(pos, GolfGti.HEADLIGHT_GLOW.getDefaultState(), Block.NOTIFY_LISTENERS);
			}
			this.glow.add(pos);
		}
	}

	private boolean canGlowAt(BlockPos pos) {
		BlockState state = getWorld().getBlockState(pos);
		return state.isAir() || state.isOf(GolfGti.HEADLIGHT_GLOW);
	}

	public boolean ownsGlow(BlockPos pos) {
		return !isRemoved() && this.glow.contains(pos);
	}

	@Override
	public void remove(RemovalReason reason) {
		if (!getWorld().isClient) {
			for (BlockPos pos : this.glow) {
				if (getWorld().getBlockState(pos).isOf(GolfGti.HEADLIGHT_GLOW)) {
					getWorld().setBlockState(pos, Blocks.AIR.getDefaultState(), Block.NOTIFY_LISTENERS);
				}
			}
			this.glow.clear();
		}
		super.remove(reason);
	}

	public void handleAction(int action, ServerPlayerEntity player) {
		switch (action) {
			case CarActionPayload.IGNITION -> {
				if (getEngineState() == ENGINE_OFF) {
					this.dataTracker.set(ENGINE, ENGINE_CRANKING);
					this.crankTicks = getFuel() > 0 ? 18 : 30;
					playSound(GolfGti.STARTER, 1.0f, 1.0f);
				} else {
					this.dataTracker.set(ENGINE, ENGINE_OFF);
					playSound(GolfGti.SWITCH, 0.8f, 0.7f);
				}
			}
			case CarActionPayload.LIGHTS -> {
				int next = (getLights() + 1) % 3;
				this.dataTracker.set(LIGHTS, next);
				if (next != LIGHTS_LOW) {
					setSwitch(F_HIGH_BEAM, false);
				}
				playSound(GolfGti.SWITCH, 0.7f, 1.1f);
			}
			case CarActionPayload.HIGH_BEAM -> {
				if (getLights() == LIGHTS_LOW) {
					setSwitch(F_HIGH_BEAM, !hasSwitch(F_HIGH_BEAM));
					playSound(GolfGti.SWITCH, 0.7f, 1.3f);
				}
			}
			case CarActionPayload.SIGNAL_LEFT -> {
				boolean on = !hasSwitch(F_LEFT);
				setSwitch(F_RIGHT, false);
				setSwitch(F_LEFT, on);
			}
			case CarActionPayload.SIGNAL_RIGHT -> {
				boolean on = !hasSwitch(F_RIGHT);
				setSwitch(F_LEFT, false);
				setSwitch(F_RIGHT, on);
			}
			case CarActionPayload.SIGNAL_OFF -> {
				setSwitch(F_LEFT, false);
				setSwitch(F_RIGHT, false);
			}
			case CarActionPayload.HAZARD -> {
				setSwitch(F_HAZARD, !hasSwitch(F_HAZARD));
				playSound(GolfGti.SWITCH, 0.7f, 1.0f);
			}
			case CarActionPayload.HORN_ON -> setSwitch(F_HORN, true);
			case CarActionPayload.HORN_OFF -> setSwitch(F_HORN, false);
			case CarActionPayload.WIPERS -> {
				setSwitch(F_WIPERS, !hasSwitch(F_WIPERS));
				playSound(GolfGti.SWITCH, 0.7f, 1.2f);
			}
			case CarActionPayload.HANDBRAKE -> {
				setSwitch(F_HANDBRAKE, !hasSwitch(F_HANDBRAKE));
				playSound(GolfGti.SWITCH, 0.9f, hasSwitch(F_HANDBRAKE) ? 0.55f : 0.8f);
			}
			case CarActionPayload.AUTO_SHIFT -> {
				setSwitch(F_AUTO_SHIFT, !hasSwitch(F_AUTO_SHIFT));
				player.sendMessage(Text.translatable(hasSwitch(F_AUTO_SHIFT) ? "golfgti.msg.auto_on" : "golfgti.msg.auto_off"), true);
			}
			default -> {
			}
		}
	}

	// ------------------------------------------------------------------ client

	private void clientTick() {
		this.prevWheelRot = this.wheelRot;
		this.prevWiperPhase = this.wiperPhase;
		this.prevBodyPitch = this.bodyPitch;
		this.prevBodyRoll = this.bodyRoll;
		this.prevTerrainPitch = this.terrainPitch;

		float spin = this.speed;
		if (hasDriveFlag(D_WHEELSPIN)) {
			spin += 9f * Math.signum(this.gear);
		}
		this.wheelRot += spin / 20f / WHEEL_RADIUS;

		// Wipers always finish their sweep before parking
		if (hasSwitch(F_WIPERS) || this.wiperPhase > 0) {
			this.wiperPhase += 1f / 22f;
			if (this.wiperPhase >= 1f) {
				this.wiperPhase = hasSwitch(F_WIPERS) ? this.wiperPhase - 1f : 0f;
				this.prevWiperPhase = this.wiperPhase;
			}
		}

		boolean signalling = hasSwitch(F_LEFT) || hasSwitch(F_RIGHT) || hasSwitch(F_HAZARD);
		if (signalling && !this.wasSignalling) {
			this.blinkStart = this.age;
		}
		this.wasSignalling = signalling;

		// Suspension: squat and dive from acceleration, roll from cornering
		float accel = (this.speed - this.animSpeed) * 20f;
		this.animSpeed = this.speed;
		float lateral = (float) -Math.toRadians(this.yawDelta * 20f) * this.speed;
		this.bodyPitch += (MathHelper.clamp(accel * 0.28f, -2.6f, 2.6f) - this.bodyPitch) * 0.3f;
		this.bodyRoll += (MathHelper.clamp(lateral * 0.42f, -4.5f, 4.5f) - this.bodyRoll) * 0.3f;

		// Follow the ground under both axles so slopes and steps tilt the car instead of teleporting it
		double yaw = Math.toRadians(getYaw());
		double fx = -Math.sin(yaw);
		double fz = Math.cos(yaw);
		double front = groundHeight(getX() + fx * FRONT_AXLE_Z, getZ() + fz * FRONT_AXLE_Z);
		double rear = groundHeight(getX() + fx * REAR_AXLE_Z, getZ() + fz * REAR_AXLE_Z);
		double targetY = (front + rear) / 2;
		float targetPitch = isOnGround() ? (float) Math.toDegrees(Math.atan2(front - rear, WHEELBASE)) : 0f;
		this.prevVisualY = this.visualY;
		if (Double.isNaN(this.visualY) || Math.abs(this.visualY - getY()) > 1.6) {
			this.visualY = getY();
			this.prevVisualY = getY();
		} else {
			this.visualY += (MathHelper.clamp(targetY, getY() - 0.8, getY() + 0.3) - this.visualY) * 0.4;
		}
		this.terrainPitch += (MathHelper.clamp(targetPitch, -30f, 30f) - this.terrainPitch) * 0.35f;

		spawnEffects(fx, fz);
	}

	private double groundHeight(double x, double z) {
		Vec3d from = new Vec3d(x, getY() + 1.1, z);
		Vec3d to = new Vec3d(x, getY() - 1.3, z);
		BlockHitResult hit = getWorld().raycast(new RaycastContext(from, to, RaycastContext.ShapeType.COLLIDER, RaycastContext.FluidHandling.NONE, this));
		return hit.getType() == HitResult.Type.MISS ? getY() - (isOnGround() ? 1.0 : 0.0) : hit.getPos().y;
	}

	private Vec3d toWorld(double x, double y, double z) {
		return new Vec3d(x, y, z).rotateY((float) -Math.toRadians(getYaw())).add(getPos());
	}

	private void spawnEffects(double fx, double fz) {
		World world = getWorld();
		int engine = getEngineState();
		if (engine != ENGINE_OFF) {
			float load = engine == ENGINE_CRANKING ? 0.6f : 0.12f + this.throttle * 0.5f + this.rpm / 20000f;
			if (this.random.nextFloat() < load) {
				Vec3d p = toWorld(EXHAUST[0], EXHAUST[1], EXHAUST[2]);
				double back = -(0.04 + this.throttle * 0.08) + this.speed / 40.0;
				world.addParticle(GolfGti.EXHAUST, p.x, p.y, p.z,
						fx * back + this.random.nextGaussian() * 0.01, 0.01 + this.random.nextFloat() * 0.02, fz * back + this.random.nextGaussian() * 0.01);
			}
		}
		float health = getEngineHealth();
		if (isBroken(P_FIRE)) {
			for (int i = 0; i < 2; i++) {
				Vec3d p = toWorld((this.random.nextFloat() - 0.5f) * 1.2, 1.1, 1.5 + this.random.nextFloat() * 0.7);
				world.addParticle(ParticleTypes.FLAME, p.x, p.y, p.z, 0, 0.03 + this.random.nextFloat() * 0.04, 0);
			}
			Vec3d p = toWorld((this.random.nextFloat() - 0.5f) * 0.8, 1.3, 1.8);
			world.addParticle(ParticleTypes.LARGE_SMOKE, p.x, p.y, p.z, 0, 0.06, 0);
		} else if (health < 0.45f && this.random.nextFloat() < (0.5f - health) * 1.4f) {
			// Oil smoke seeping out around the bonnet
			Vec3d p = toWorld((this.random.nextBoolean() ? 0.55 : -0.55) + this.random.nextGaussian() * 0.1, 1.1, 1.3 + this.random.nextFloat() * 0.8);
			world.addParticle(health < 0.15f ? ParticleTypes.LARGE_SMOKE : ParticleTypes.SMOKE, p.x, p.y, p.z, 0, 0.03, 0);
		}
		if (isBroken(P_RADIATOR) && engine == ENGINE_RUNNING && health > 0f && this.random.nextFloat() < 0.6f) {
			Vec3d p = toWorld((this.random.nextFloat() - 0.5f) * 0.9, 0.95, 2.0);
			world.addParticle(GolfGti.TIRE_SMOKE, p.x, p.y, p.z, this.random.nextGaussian() * 0.01, 0.05 + this.random.nextFloat() * 0.03, this.random.nextGaussian() * 0.01);
		}
		if (isBroken(P_FUEL_LEAK) && getFuel() > 0f && this.age % 3 == 0) {
			Vec3d p = toWorld(-0.5 + this.random.nextGaussian() * 0.05, 0.3, -1.9);
			world.addParticle(ParticleTypes.FALLING_HONEY, p.x, p.y, p.z, 0, 0, 0);
		}
		boolean spin = hasDriveFlag(D_WHEELSPIN);
		if ((spin || hasDriveFlag(D_SKID)) && isOnGround()) {
			double axle = spin ? FRONT_AXLE_Z : REAR_AXLE_Z;
			for (int side = -1; side <= 1; side += 2) {
				Vec3d p = toWorld(side * TRACK_X, 0.08, axle - 0.2);
				world.addParticle(GolfGti.TIRE_SMOKE, p.x, p.y, p.z,
						this.random.nextGaussian() * 0.03, 0.03 + this.random.nextFloat() * 0.03, this.random.nextGaussian() * 0.03);
			}
		}
	}

	// ------------------------------------------------------------------ interaction

	@Override
	public ActionResult interact(PlayerEntity player, Hand hand) {
		ItemStack stack = player.getStackInHand(hand);
		World world = getWorld();
		if (stack.isOf(GolfGti.FUEL_CANISTER)) {
			if (getFuel() > TANK_LITRES - 0.5f) {
				return ActionResult.PASS;
			}
			if (!world.isClient) {
				this.dataTracker.set(FUEL, Math.min(TANK_LITRES, getFuel() + 10f));
				if (!player.getAbilities().creativeMode) {
					stack.decrement(1);
				}
				playSound(SoundEvents.ITEM_BUCKET_EMPTY, 0.8f, 1.2f);
				player.sendMessage(Text.translatable("golfgti.msg.fuel", Math.round(getFuel()), Math.round(TANK_LITRES)), true);
			}
			return ActionResult.success(world.isClient);
		}
		if (stack.isOf(Items.IRON_INGOT) && isDamaged()) {
			if (!world.isClient) {
				repair();
				if (!player.getAbilities().creativeMode) {
					stack.decrement(1);
				}
				playSound(SoundEvents.BLOCK_ANVIL_USE, 0.6f, 1.3f);
				player.sendMessage(Text.translatable("golfgti.msg.repair", Math.round((1f - getBodyDamage()) * 100f), Math.round(getEngineHealth() * 100f)), true);
			}
			return ActionResult.success(world.isClient);
		}
		if (stack.getItem() instanceof DyeItem dye) {
			int color = dye.getColor().getEntityColor() & 0xFFFFFF;
			if (color == getColor()) {
				return ActionResult.PASS;
			}
			if (!world.isClient) {
				this.dataTracker.set(COLOR, color);
				if (!player.getAbilities().creativeMode) {
					stack.decrement(1);
				}
				playSound(SoundEvents.ITEM_DYE_USE, 1.0f, 1.0f);
			}
			return ActionResult.success(world.isClient);
		}
		if (player.shouldCancelInteraction()) {
			if (!world.isClient) {
				player.openHandledScreen(new SimpleNamedScreenHandlerFactory(
						(syncId, inventory, p) -> GenericContainerScreenHandler.createGeneric9x3(syncId, inventory, this.trunk),
						Text.translatable("container.golfgti.trunk")));
				playSound(GolfGti.DOOR, 0.7f, 0.8f);
			}
			return ActionResult.success(world.isClient);
		}
		if (world.isClient) {
			return ActionResult.SUCCESS;
		}
		return player.startRiding(this) ? ActionResult.CONSUME : ActionResult.PASS;
	}

	@Override
	public boolean damage(DamageSource source, float amount) {
		if (getWorld().isClient || isRemoved()) {
			return true;
		}
		if (isInvulnerableTo(source)) {
			return false;
		}
		this.damageTaken += amount * 10f;
		emitGameEvent(GameEvent.ENTITY_DAMAGE, source.getAttacker());
		boolean creative = source.getAttacker() instanceof PlayerEntity player && player.getAbilities().creativeMode;
		if (creative || this.damageTaken > 60f) {
			if (!creative && getWorld().getGameRules().getBoolean(GameRules.DO_ENTITY_DROPS)) {
				dropItem(GolfGti.GOLF_ITEM);
			}
			ItemScatterer.spawn(getWorld(), this, this.trunk);
			discard();
		} else {
			playSound(SoundEvents.ENTITY_IRON_GOLEM_DAMAGE, 0.6f, 1.4f);
		}
		return true;
	}

	@Override
	public boolean canHit() {
		return !isRemoved();
	}

	@Override
	public boolean isCollidable() {
		return true;
	}

	@Override
	public boolean isPushable() {
		return false;
	}

	@Override
	public ItemStack getPickBlockStack() {
		return new ItemStack(GolfGti.GOLF_ITEM);
	}

	@Override
	public Box getVisibilityBoundingBox() {
		return getBoundingBox().expand(2.0, 0.6, 2.0);
	}

	// ------------------------------------------------------------------ passengers

	@Override
	protected boolean canAddPassenger(Entity passenger) {
		return getPassengerList().size() < SEATS.length;
	}

	@Nullable
	@Override
	public LivingEntity getControllingPassenger() {
		return getFirstPassenger() instanceof PlayerEntity player ? player : null;
	}

	@Override
	protected void addPassenger(Entity passenger) {
		super.addPassenger(passenger);
		// Sit down facing forwards, whichever way the player walked up to the door
		passenger.setYaw(getYaw());
		passenger.setHeadYaw(getYaw());
		if (!getWorld().isClient) {
			playSound(GolfGti.DOOR, 0.8f, 1.0f);
		}
	}

	@Override
	protected void removePassenger(Entity passenger) {
		super.removePassenger(passenger);
		if (!getWorld().isClient && !isRemoved()) {
			playSound(GolfGti.DOOR, 0.8f, 0.92f);
		}
	}

	@Override
	protected Vec3d getPassengerAttachmentPos(Entity passenger, EntityDimensions dimensions, float scaleFactor) {
		double[] seat = SEATS[MathHelper.clamp(getPassengerList().indexOf(passenger), 0, SEATS.length - 1)];
		double lift = Double.isNaN(this.visualY) ? 0 : this.visualY - getY();
		return new Vec3d(seat[0], seat[1] + lift, seat[2]).rotateY((float) -Math.toRadians(getYaw()));
	}

	@Override
	protected void updatePassengerPosition(Entity passenger, PositionUpdater positionUpdater) {
		super.updatePassengerPosition(passenger, positionUpdater);
		if (passenger.getType().isIn(net.minecraft.registry.tag.EntityTypeTags.CAN_TURN_IN_BOATS)) {
			return;
		}
		passenger.setYaw(passenger.getYaw() + this.yawDelta);
		passenger.setHeadYaw(passenger.getHeadYaw() + this.yawDelta);
		clampPassengerYaw(passenger);
	}

	private void clampPassengerYaw(Entity passenger) {
		passenger.setBodyYaw(getYaw());
		float offset = MathHelper.wrapDegrees(passenger.getYaw() - getYaw());
		float clamped = MathHelper.clamp(offset, -130f, 130f);
		passenger.prevYaw += clamped - offset;
		passenger.setYaw(passenger.getYaw() + clamped - offset);
		passenger.setHeadYaw(passenger.getYaw());
	}

	@Override
	public void onPassengerLookAround(Entity passenger) {
		clampPassengerYaw(passenger);
	}

	@Override
	public Vec3d updatePassengerForDismount(LivingEntity passenger) {
		int index = Math.max(0, getPassengerList().indexOf(passenger));
		double[] seat = SEATS[Math.min(index, SEATS.length - 1)];
		double side = Math.signum(seat[0]);
		// Step out of the nearest door, or the far one if that side is blocked
		for (double x : new double[] {side * 1.75, -side * 1.75}) {
			Vec3d spot = toWorld(x, 0, seat[2]);
			for (BlockPos pos : new BlockPos[] {BlockPos.ofFloored(spot), BlockPos.ofFloored(spot).down()}) {
				double height = getWorld().getDismountHeight(pos);
				if (!Dismounting.canDismountInBlock(height)) {
					continue;
				}
				Vec3d target = new Vec3d(spot.x, pos.getY() + height, spot.z);
				for (EntityPose pose : passenger.getPoses()) {
					Box box = passenger.getBoundingBox(pose);
					if (Dismounting.canPlaceEntityAt(getWorld(), passenger, box.offset(target))) {
						passenger.setPose(pose);
						return target;
					}
				}
			}
		}
		return super.updatePassengerForDismount(passenger);
	}

	// ------------------------------------------------------------------ interpolation

	@Override
	public void updateTrackedPositionAndAngles(double x, double y, double z, float yaw, float pitch, int interpolationSteps) {
		this.lerpX = x;
		this.lerpY = y;
		this.lerpZ = z;
		this.lerpYaw = yaw;
		this.lerpPitch = pitch;
		this.lerpSteps = Math.max(interpolationSteps, 3);
	}

	@Override
	public double getLerpTargetX() {
		return this.lerpSteps > 0 ? this.lerpX : getX();
	}

	@Override
	public double getLerpTargetY() {
		return this.lerpSteps > 0 ? this.lerpY : getY();
	}

	@Override
	public double getLerpTargetZ() {
		return this.lerpSteps > 0 ? this.lerpZ : getZ();
	}

	@Override
	public float getLerpTargetYaw() {
		return this.lerpSteps > 0 ? (float) this.lerpYaw : getYaw();
	}

	@Override
	public float getLerpTargetPitch() {
		return this.lerpSteps > 0 ? (float) this.lerpPitch : getPitch();
	}

	// ------------------------------------------------------------------ persistence

	@Override
	protected void writeCustomDataToNbt(NbtCompound nbt) {
		nbt.putBoolean("EngineRunning", getEngineState() == ENGINE_RUNNING);
		nbt.putInt("Lights", getLights());
		nbt.putInt("Switches", getFlags() & ~F_HORN);
		nbt.putInt("Gear", this.gear);
		nbt.putInt("Color", getColor());
		nbt.putFloat("Fuel", getFuel());
		nbt.putFloat("Odometer", getOdometer());
		nbt.putLong("Damage", this.dataTracker.get(DAMAGE));
		nbt.putInt("BrokenParts", getParts());
		nbt.putFloat("EngineHealth", getEngineHealth());
		nbt.putInt("FireTicks", this.fireTicks);
		nbt.put("Trunk", this.trunk.toNbtList(getRegistryManager()));
	}

	@Override
	protected void readCustomDataFromNbt(NbtCompound nbt) {
		this.dataTracker.set(ENGINE, nbt.getBoolean("EngineRunning") ? ENGINE_RUNNING : ENGINE_OFF);
		this.dataTracker.set(LIGHTS, MathHelper.clamp(nbt.getInt("Lights"), 0, 2));
		if (nbt.contains("Switches", NbtElement.INT_TYPE)) {
			this.dataTracker.set(FLAGS, nbt.getInt("Switches"));
		}
		this.gear = MathHelper.clamp(nbt.getInt("Gear"), -1, 5);
		this.dataTracker.set(GEAR, this.gear);
		if (nbt.contains("Color", NbtElement.INT_TYPE)) {
			this.dataTracker.set(COLOR, nbt.getInt("Color"));
		}
		if (nbt.contains("Fuel", NbtElement.FLOAT_TYPE)) {
			this.dataTracker.set(FUEL, MathHelper.clamp(nbt.getFloat("Fuel"), 0f, TANK_LITRES));
		}
		this.dataTracker.set(ODOMETER, nbt.getFloat("Odometer"));
		this.dataTracker.set(DAMAGE, nbt.getLong("Damage") & 0xFFFFFFFFFFFFL);
		this.dataTracker.set(PARTS, nbt.getInt("BrokenParts"));
		if (nbt.contains("EngineHealth", NbtElement.FLOAT_TYPE)) {
			this.dataTracker.set(ENGINE_HEALTH, MathHelper.clamp(nbt.getFloat("EngineHealth"), 0f, 1f));
		}
		this.fireTicks = nbt.getInt("FireTicks");
		this.trunk.readNbtList(nbt.getList("Trunk", NbtElement.COMPOUND_TYPE), getRegistryManager());
	}
}
