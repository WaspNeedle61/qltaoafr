package dev.golfgti.entity;

import dev.golfgti.GolfGti;
import dev.golfgti.net.CarActionPayload;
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
import net.minecraft.nbt.NbtCompound;
import net.minecraft.nbt.NbtElement;
import net.minecraft.registry.RegistryKeys;
import net.minecraft.registry.tag.FluidTags;
import net.minecraft.screen.GenericContainerScreenHandler;
import net.minecraft.screen.SimpleNamedScreenHandlerFactory;
import net.minecraft.server.network.ServerPlayerEntity;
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

	/** Set by the client entrypoint; sends the locally simulated state to the server. */
	public static Consumer<GolfEntity> clientStateSender = car -> {
	};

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

	// Server bookkeeping
	private int crankTicks;
	private float damageTaken;
	private float lastSpeedAbs;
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
		double grip = ground ? surfaceGrip() : 0;
		double thr = running ? this.throttle : 0;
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
						drive = torqueAt(r) * thr * total * DRIVELINE_EFFICIENCY / TIRE_RADIUS;
					} else {
						r += (IDLE_RPM - r) * Math.min(1, 6 * dt);
					}
				} else {
					r = wheelRpm;
					double torque = r >= LIMIT_RPM ? -engineBrakeTorque(r) : torqueAt(r) * thr - engineBrakeTorque(r) * (1 - thr);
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
				resist += 0.013 * MASS * G + this.brake * grip * MASS * G + (handbrake ? 0.42 * grip * MASS * G : 0) + Math.min(hold, traction);
			}
			if (water) {
				resist += 2500 + 600 * absV;
			}
			vF += drive / MASS * dt;
			double dec = resist / MASS * dt;
			vF = Math.abs(vF) <= dec ? 0 : vF - Math.signum(vF) * dec;

			if (ground) {
				double yawRate = vF * Math.tan(this.steer * maxSteerAngle(absV, grip)) / WHEELBASE;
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

		fx = -Math.sin(yaw);
		fz = Math.cos(yaw);
		double vy = vel.y - (hasNoGravity() ? 0 : 0.08);
		if (water) {
			vy = Math.max(vy, -0.12);
		}
		setYaw((float) Math.toDegrees(yaw));
		Vec3d motion = new Vec3d((fx * vF + fz * vL) / 20, vy, (fz * vF - fx * vL) / 20);
		setVelocity(limitByOverhangs(motion, fx, fz));
		move(MovementType.SELF, getVelocity());
		Vec3d after = getVelocity();
		setVelocity(after.x, after.y * 0.98, after.z);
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
		for (double offset : new double[] {1.5, -1.5}) {
			double cx = getX() + fx * offset;
			double cz = getZ() + fz * offset;
			Box probe = new Box(cx - 0.55, getY() + 1.15, cz - 0.55, cx + 0.55, getY() + 1.5, cz + 0.55);
			horizontal = Entity.adjustMovementForCollisions(this, horizontal, probe, getWorld(), List.of());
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
			boolean fires = getFuel() > 0 && getFluidHeight(FluidTags.WATER) < 0.9;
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

		// Losing more than ~18 km/h within one tick only happens when the car hits something
		float lost = this.lastSpeedAbs - absSpeed;
		if (lost > 5f) {
			playSound(GolfGti.CRASH, MathHelper.clamp(lost / 20f, 0.4f, 1.2f), 0.9f + this.random.nextFloat() * 0.2f);
			if (lost > 11f) {
				for (Entity passenger : getPassengerList()) {
					passenger.damage(getDamageSources().flyIntoWall(), (lost - 11f) * 0.6f);
				}
			}
		}
		this.lastSpeedAbs = absSpeed;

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
			}
		}
	}

	/** Keeps invisible light blocks where the headlights land so the road ahead is really lit. */
	private void updateGlow() {
		Set<BlockPos> wanted = new HashSet<>();
		if (getLights() == LIGHTS_LOW && !isRemoved()) {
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
		this.trunk.readNbtList(nbt.getList("Trunk", NbtElement.COMPOUND_TYPE), getRegistryManager());
	}
}
