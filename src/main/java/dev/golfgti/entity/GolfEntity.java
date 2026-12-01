package dev.golfgti.entity;

import dev.golfgti.GolfGti;
import dev.golfgti.net.CarActionPayload;
import dev.golfgti.tuning.Tuning;
import dev.golfgti.net.CarImpactPayload;
import dev.golfgti.net.CrashFxPayload;
import java.util.UUID;
import java.util.HashMap;
import dev.golfgti.net.CarStatePayload;
import java.util.HashSet;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.function.Consumer;
import java.util.function.IntConsumer;
import net.fabricmc.fabric.api.networking.v1.PlayerLookup;
import net.fabricmc.fabric.api.networking.v1.ServerPlayNetworking;
import net.minecraft.block.Block;
import net.minecraft.block.BlockState;
import net.minecraft.block.Blocks;
import net.minecraft.block.FluidBlock;
import net.minecraft.block.PaneBlock;
import net.minecraft.block.PlantBlock;
import net.minecraft.block.TransparentBlock;
import net.minecraft.entity.Dismounting;
import net.minecraft.component.DataComponentTypes;
import net.minecraft.component.type.NbtComponent;
import net.minecraft.entity.Entity;
import net.minecraft.entity.EntityDimensions;
import net.minecraft.entity.EntityPose;
import net.minecraft.entity.EntityType;
import net.minecraft.entity.ItemEntity;
import net.minecraft.entity.LivingEntity;
import net.minecraft.entity.MovementType;
import net.minecraft.entity.damage.DamageSource;
import net.minecraft.entity.EquipmentSlot;
import net.minecraft.entity.LightningEntity;
import net.minecraft.entity.projectile.ProjectileEntity;
import net.minecraft.entity.data.DataTracker;
import net.minecraft.entity.data.TrackedData;
import net.minecraft.entity.data.TrackedDataHandlerRegistry;
import net.minecraft.entity.player.PlayerEntity;
import net.minecraft.inventory.SimpleInventory;
import net.minecraft.item.DyeItem;
import net.minecraft.item.MaceItem;
import net.minecraft.item.MiningToolItem;
import net.minecraft.item.SwordItem;
import net.minecraft.item.ItemStack;
import net.minecraft.item.Items;
import net.minecraft.nbt.NbtCompound;
import net.minecraft.nbt.NbtElement;
import net.minecraft.network.packet.s2c.play.BlockUpdateS2CPacket;
import net.minecraft.particle.BlockStateParticleEffect;
import net.minecraft.particle.ParticleTypes;
import net.minecraft.registry.RegistryKeys;
import net.minecraft.registry.tag.BlockTags;
import net.minecraft.registry.tag.DamageTypeTags;
import net.minecraft.registry.tag.FluidTags;
import net.minecraft.screen.GenericContainerScreenHandler;
import net.minecraft.screen.ScreenHandlerType;
import net.minecraft.screen.SimpleNamedScreenHandlerFactory;
import net.minecraft.server.network.ServerPlayerEntity;
import net.minecraft.server.world.ServerWorld;
import net.minecraft.sound.BlockSoundGroup;
import net.minecraft.sound.SoundCategory;
import net.minecraft.sound.SoundEvents;
import net.minecraft.text.Text;
import net.minecraft.util.ActionResult;
import net.minecraft.util.Formatting;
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
import org.joml.Vector3f;

/**
 * Volkswagen Golf Mk2 GTI 8V. The drivetrain uses the real car's figures (1.8 l, 112 PS, 020 five-speed);
 * the body is scaled 1.2x so Minecraft players fit inside.
 *
 * <p>The driver's client simulates the car and reports drivetrain state with {@link CarStatePayload};
 * switches (ignition, lights, signals...) are owned by the server and changed through {@link CarActionPayload}.
 *
 * <p>Crashes are detected where the car is simulated, from the velocity a collision took away, and reported with
 * {@link CarImpactPayload}. The server turns them into crush damage per body zone, broken and torn-off parts,
 * engine wear, fire and, with fuel on board, an explosion. Hard hits also throw the car into a roll or a flip,
 * which is simulated alongside the driving physics.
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
	public static final int F_MANUAL_CLUTCH = 256;
	public static final int F_WINDOW_L = 512;
	public static final int F_WINDOW_R = 1024;
	public static final int F_LOCKED = 2048;
	/** Blade lowered, or tipper body raised. */
	public static final int F_TOOL = 4096;

	// Parts that hang loose, or small ones that have dropped off (server-owned)
	public static final int L_BONNET = 1;
	public static final int L_DOOR_L = 1 << 1;
	public static final int L_DOOR_R = 1 << 2;
	public static final int L_HATCH = 1 << 3;
	public static final int L_BUMPER_F = 1 << 4;
	public static final int L_BUMPER_R = 1 << 5;
	public static final int L_MIRROR_L = 1 << 6;
	public static final int L_MIRROR_R = 1 << 7;
	public static final int L_EXHAUST_HANGING = 1 << 8;
	public static final int L_EXHAUST_LOST = 1 << 9;
	public static final int L_DOOR_RL = 1 << 10;
	public static final int L_DOOR_RR = 1 << 11;

	/** What the tyres are running on. */
	public enum Surface {
		ROAD(1.0, 1.0, false),
		DIRT(0.82, 1.6, true),
		GRAVEL(0.68, 2.5, true),
		SAND(0.55, 9.0, true),
		SNOW(0.38, 5.0, true),
		SLICK(0.45, 1.0, false),
		ICE(0.15, 1.0, false);

		public final double grip;
		/** Rolling resistance relative to tarmac. */
		public final double drag;
		/** Loose surfaces throw dust and take no skid marks. */
		public final boolean loose;

		Surface(double grip, double drag, boolean loose) {
			this.grip = grip;
			this.drag = drag;
			this.loose = loose;
		}
	}

	/** Height of an occupant's eyes above the seat anchor, and of the point the car turns about when it rolls. */
	private static final double HEAD_HEIGHT = 1.02;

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
	public static final int Z_ROOF = 6;
	public static final int ZONES = 7;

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
	// Panels and wheels torn off the car
	public static final int P_BONNET = 1 << 15;
	public static final int P_BUMPER_F = 1 << 16;
	public static final int P_BUMPER_R = 1 << 17;
	public static final int P_DOOR_L = 1 << 18;
	public static final int P_DOOR_R = 1 << 19;
	public static final int P_HATCH = 1 << 20;
	/** Lost wheels: this bit shifted by the wheel index. */
	public static final int P_WHEEL = 1 << 21;
	private static final int P_WHEELS = P_WHEEL * 15;
	private static final int P_PANELS = P_BONNET | P_BUMPER_F | P_BUMPER_R | P_DOOR_L | P_DOOR_R | P_HATCH;
	private static final int P_GLASS = P_HEAD_L | P_HEAD_R | P_TAIL_L | P_TAIL_R | P_WINDSCREEN | P_REAR_GLASS | P_GLASS_L | P_GLASS_R;
	// The shell itself comes apart in three sections: ahead of the bulkhead, behind the doors, and the roof
	public static final int P_FRONT_CLIP = 1 << 25;
	public static final int P_REAR_CLIP = 1 << 26;
	public static final int P_ROOF = 1 << 27;
	public static final int P_SHELL = P_FRONT_CLIP | P_REAR_CLIP | P_ROOF;
	// The back doors of a four-door car; see rearDoors()
	public static final int P_DOOR_RL = 1 << 28;
	public static final int P_DOOR_RR = 1 << 29;
	private static final int P_WITH_FRONT = P_BONNET | P_BUMPER_F | P_WHEEL | P_WHEEL << 1 | P_HEAD_L | P_HEAD_R | P_RADIATOR;
	private static final int P_WITH_REAR = P_HATCH | P_BUMPER_R | P_WHEEL << 2 | P_WHEEL << 3 | P_TAIL_L | P_TAIL_R | P_REAR_GLASS;

	/** Above this speed (m/s) a block-high ledge is no longer climbed: it launches the car. */
	private static final float VAULT_SPEED = 12f;

	/** Below this change of speed (m/s) a bump leaves no mark. */
	private static final float MIN_IMPACT = 2.5f;
	/** Downward speed (blocks per tick) from which a landing hurts the car: a drop of about four blocks. */
	private static final float MIN_LANDING = 0.75f;

	public static final int BLINK_PERIOD = 14;

	private static final double DRIVELINE_EFFICIENCY = 0.9;
	private static final double RPM_PER_RAD = 9.5493;
	private static final double G = 9.81;
	private static final float[][] TORQUE_CURVE = {{0, 60}, {900, 105}, {2000, 140}, {3100, 155}, {4000, 151}, {5500, 143}, {6500, 116}, {7200, 70}};

	// Scaled body geometry, kept in step with tools/gen_assets.py

	private static final TrackedData<Integer> ENGINE = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.INTEGER);
	private static final TrackedData<Integer> LIGHTS = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.INTEGER);
	private static final TrackedData<Integer> FLAGS = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.INTEGER);
	private static final TrackedData<Integer> COLOR = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.INTEGER);
	private static final TrackedData<Float> FUEL = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.FLOAT);
	private static final TrackedData<Float> ODOMETER = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.FLOAT);
	private static final TrackedData<Integer> GEAR = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.INTEGER);
	/** Whether the world lets this car and its driver knock blocks down, which the driver's client cannot know itself. */
	private static final TrackedData<Boolean> MAY_SMASH = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.BOOLEAN);
	private static final TrackedData<Integer> DRIVE_FLAGS = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.INTEGER);
	private static final TrackedData<Float> RPM = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.FLOAT);
	private static final TrackedData<Float> SPEED = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.FLOAT);
	private static final TrackedData<Float> STEER = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.FLOAT);
	private static final TrackedData<Float> THROTTLE = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.FLOAT);
	/** Crush depth per zone, eight bits each. */
	private static final TrackedData<Long> DAMAGE = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.LONG);
	private static final TrackedData<Integer> PARTS = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.INTEGER);
	private static final TrackedData<Float> ENGINE_HEALTH = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.FLOAT);
	private static final TrackedData<Float> ROLL = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.FLOAT);
	private static final TrackedData<Float> TUMBLE_PITCH = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.FLOAT);
	/** How burnt the car is, 0 to 1. */
	private static final TrackedData<Float> CHAR = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.FLOAT);
	/** Bumped by the server each time somebody heaves an overturned car back onto its wheels. */
	private static final TrackedData<Integer> RIGHT_SEQ = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.INTEGER);
	/** File name of the track the head unit is playing, or empty when it is stopped. */
	private static final TrackedData<String> RADIO_TRACK = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.STRING);
	/** Bumped whenever a track is started, so that clients restart playback even for the same file. */
	/** The world time at which the playing track was, or would have been, at its beginning. */
	private static final TrackedData<Integer> RADIO_START = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.INTEGER);
	private static final TrackedData<Integer> RADIO_SEQ = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.INTEGER);
	private static final TrackedData<Integer> RADIO_VOLUME = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.INTEGER);
	public static final int RADIO_MAX_VOLUME = 10;
	public static final int RADIO_NAME_LENGTH = 120;
	private static final TrackedData<Integer> LOOSE = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.INTEGER);
	/** Coolant temperature: 0 cold, 0.5 normal, 1 boiling. */
	private static final TrackedData<Float> TEMP = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.FLOAT);
	private static final TrackedData<Float> PAD_WEAR = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.FLOAT);
	private static final TrackedData<Float> TYRE_WEAR = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.FLOAT);
	private static final TrackedData<Float> DIRT = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.FLOAT);
	/** Scraped paint, eight bits each: roof, left side, right side. */
	private static final TrackedData<Integer> SCRAPES = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.INTEGER);
	/** Fastened seat belts, one bit per seat. */
	private static final TrackedData<Integer> BELTS = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.INTEGER);
	/** What the customs workshop has fitted, packed as {@link Tuning} has it. */
	private static final TrackedData<Long> MODS = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.LONG);
	/** Machinery state: see {@link Machinery}. */
	private static final TrackedData<Integer> MACH = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.INTEGER);
	/** Mass of what a tipper or box body carries, in kilograms. */
	/** Entity id of the vehicle this one is towed by, 0 for none. */
	private static final TrackedData<Integer> TOW_LEADER = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.INTEGER);
	/** Mass being pulled behind this vehicle, in kilograms. */
	private static final TrackedData<Integer> TOWED_KG = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.INTEGER);
	private static final TrackedData<Integer> LOAD = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.INTEGER);
	/** One of whatever there is most of in the load, for drawing the heap. */
	private static final TrackedData<ItemStack> LOAD_SHOWN = DataTracker.registerData(GolfEntity.class, TrackedDataHandlerRegistry.ITEM_STACK);
	public static final int SCRAPE_ROOF = 0;
	public static final int SCRAPE_LEFT = 1;
	public static final int SCRAPE_RIGHT = 2;

	/** Set by the client entrypoint; sends the locally simulated state to the server. */
	public static Consumer<GolfEntity> clientStateSender = car -> {
	};

	/** Set by the client entrypoint; reports a crash the local driver's simulation detected. */
	public static ImpactSender clientImpactSender = (forward, lateral, vertical, roof) -> {
	};

	@FunctionalInterface
	public interface ImpactSender {
		void send(float forward, float lateral, float vertical, float roof);
	}

	/** Set by the client entrypoint; asks the server for an engine action the simulation calls for (stall, bump start). */
	public static IntConsumer clientActionSender = action -> {
	};

	/** Set by the client entrypoint; tells the server about a block the car has just ploughed through. */
	public static Consumer<BlockPos> clientSmashSender = pos -> {
	};

	/** Set by the client entrypoint; lays down a piece of skid mark under one wheel. */
	public static SkidSink clientSkid = (car, wheel, x, y, z) -> {
	};

	@FunctionalInterface
	public interface SkidSink {
		void mark(GolfEntity car, int wheel, double x, double y, double z);
	}

	/** Set by the client entrypoint; throws sparks from under a wreck that is sliding on its bodywork. */
	public static Consumer<GolfEntity> clientScrape = car -> {
	};

	// Driver inputs, written by the client key handler each tick
	public float inThrottle;
	public float inBrake;
	public float inSteer;
	/** Clutch pedal, 1 = pressed. Only used with the manual clutch switched on. */
	public float inClutch;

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
	/** Clutch engagement: 0 = pedal down, 1 = fully released. */
	public float clutch = 1f;
	/** Brake temperature on the simulating side; above 0.6 the brakes fade. */
	public float brakeHeat;
	private int engineRequestCooldown;
	public Surface surface = Surface.ROAD;
	private final Map<BlockPos, Integer> smashed = new HashMap<>();

	// Rollover state, simulated with the drivetrain. Roll is positive with the roof leaning to the right,
	// tumble pitch is positive nose-up; both in degrees.
	private float roll;
	private float tumblePitch;
	private float rollVel;
	private float pitchVel;
	private boolean tumbling;
	private boolean righting;
	private int rightSeq;
	public float prevRoll;
	public float prevTumblePitch;

	// Server bookkeeping
	private int crankTicks;
	private float damageTaken;
	private float recentSpeed;
	private int impactGuard;
	private int fireAge;
	// Exact values behind the coarsely synced trackers
	private float tempExact;
	/** Set while a blow from a tool or a mob is applied, which shoves no other car about. */
	private boolean vandal;
	private float tyreWearExact;
	private float padWearExact;
	/** The player the car was first locked by; nobody else can have a key cut for it. */
	private UUID owner;
	private float dirtExact;
	/** Ticks of fire after which the fuel tank goes up, or -1. */
	private int fuse = -1;
	// Lap timing, kept by the server for as long as the car is loaded
	/** World time at which the car last crossed a timing line, or -1 if it is not on a lap. */
	private long lapStart = -1;
	private long sectorStart;
	private int sectors;
	private long bestLap = -1;
	private int laps;
	/** The timing block the car was on a tick ago, so that each crossing counts once. */
	private Block timedOn;
	private boolean exploding;
	private final Set<BlockPos> glow = new HashSet<>();
	/** Which vehicle of the fleet this is. Not yet set while the entity's own constructor runs. */
	public final VehicleSpec spec = VehicleSpec.of(getType());
	private final SimpleInventory trunk = new SimpleInventory(this.spec.trunkRows * 9);
	public final Machinery machinery = new Machinery(this);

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
	/** Client only: fittings and paint shown instead of the real ones while the workshop's order sheet is open. */
	public boolean previewing;
	public long previewMods;
	public int previewColor = -1;
	private float boost;
	private float lastThrottle;
	private int popTicks;
	private float boostPeak;
	public double prevVisualY;
	public float terrainPitch;
	public float prevTerrainPitch;
	private int blinkStart;
	// Suspension: how far each wheel sits above the plane of the four contact points, the body's dip on landing,
	// and the sideways tilt of the ground
	public final float[] wheelTravel = new float[4];
	public final float[] prevWheelTravel = new float[4];
	private final boolean[] wheelContact = {true, true, true, true};
	private final double[] wheelGround = new double[4];
	public float terrainRoll;
	public float prevTerrainRoll;
	public float heave;
	public float prevHeave;
	private float heaveVel;
	private boolean wasOnGround = true;
	private float lastVy;
	/** Opening angle of the loose bonnet, left door, right door, tailgate and the two back doors, in degrees. */
	public final float[] flap = new float[6];
	public final float[] prevFlap = new float[6];
	private final float[] flapVel = new float[6];
	private boolean wasSignalling;
	private boolean blinkSoundLit;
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
		builder.add(COLOR, VehicleSpec.of(getType()).color);
		builder.add(FUEL, Math.max(30f, VehicleSpec.of(getType()).tank * 0.4f));
		builder.add(ODOMETER, 0f);
		builder.add(GEAR, 0);
		builder.add(DRIVE_FLAGS, 0);
		builder.add(MAY_SMASH, true);
		builder.add(RPM, 0f);
		builder.add(SPEED, 0f);
		builder.add(STEER, 0f);
		builder.add(THROTTLE, 0f);
		builder.add(DAMAGE, 0L);
		builder.add(PARTS, 0);
		builder.add(ENGINE_HEALTH, 1f);
		builder.add(ROLL, 0f);
		builder.add(TUMBLE_PITCH, 0f);
		builder.add(CHAR, 0f);
		builder.add(RIGHT_SEQ, 0);
		builder.add(RADIO_TRACK, "");
		builder.add(RADIO_SEQ, 0);
		builder.add(RADIO_START, 0);
		builder.add(RADIO_VOLUME, 6);
		builder.add(LOOSE, 0);
		builder.add(TEMP, 0f);
		builder.add(TYRE_WEAR, 0f);
		builder.add(PAD_WEAR, 0f);
		builder.add(DIRT, 0f);
		builder.add(SCRAPES, 0);
		builder.add(BELTS, 0);
		builder.add(MODS, 0L);
		builder.add(MACH, 0);
		builder.add(LOAD, 0);
		builder.add(TOWED_KG, 0);
		builder.add(TOW_LEADER, 0);
		builder.add(LOAD_SHOWN, ItemStack.EMPTY);
	}

	// ------------------------------------------------------------------ machinery access

	public SimpleInventory cargo() {
		return this.trunk;
	}

	public int machineBits() {
		return this.dataTracker.get(MACH);
	}

	public void setMachineBits(int bits) {
		this.dataTracker.set(MACH, bits);
	}

	public int towLeaderId() {
		return this.dataTracker.get(TOW_LEADER);
	}

	public void setTowLeaderId(int id) {
		this.dataTracker.set(TOW_LEADER, id);
	}

	public int towedKg() {
		return this.dataTracker.get(TOWED_KG);
	}

	public void setTowedKg(int kg) {
		if (kg != towedKg()) {
			this.dataTracker.set(TOWED_KG, kg);
		}
	}

	public int loadKg() {
		return this.dataTracker.get(LOAD);
	}

	public ItemStack loadShown() {
		return this.dataTracker.get(LOAD_SHOWN);
	}

	public void setLoad(int kg, ItemStack shown) {
		if (kg != loadKg()) {
			this.dataTracker.set(LOAD, kg);
		}
		if (!ItemStack.areItemsAndComponentsEqual(shown, loadShown())) {
			this.dataTracker.set(LOAD_SHOWN, shown);
		}
	}

	public float yawDeltaDegrees() {
		return this.yawDelta;
	}

	public boolean isBladeFloat() {
		return this.spec.tool == VehicleSpec.TOOL_BLADE && (machineBits() & Machinery.BLADE_FLOAT) != 0;
	}

	public Vec3d bodyToWorld(double x, double y, double z) {
		return toWorld(x, y, z);
	}

	/** Mass with whatever it carries, which is what handling answers to. */
	public double effectiveMass() {
		return mass() + loadKg() + towedKg();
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
		return this.previewing && this.previewColor >= 0 ? this.previewColor : this.dataTracker.get(COLOR);
	}

	/** The workshop's fittings; on the client, while its order sheet is open, the ones being tried on. */
	public long getMods() {
		return this.previewing ? this.previewMods : this.dataTracker.get(MODS);
	}

	/** What is really fitted, whatever is being tried on. */
	public long getFittedMods() {
		return this.dataTracker.get(MODS);
	}

	public int getFittedColor() {
		return this.dataTracker.get(COLOR);
	}

	public int mod(Tuning.Slot slot) {
		return slot.of(getMods());
	}

	public void fit(Tuning.Slot slot, int option) {
		this.dataTracker.set(MODS, slot.with(this.dataTracker.get(MODS), option));
	}

	public void respray(int color) {
		this.dataTracker.set(COLOR, color & 0xFFFFFF);
		// A respray covers the scrapes
		this.dataTracker.set(SCRAPES, 0);
	}

	/**
	 * What the workshop charges to put the vehicle right, in emeralds: dents, torn-off panels and sections, glass,
	 * tyres, the engine and burnt paint; 0 if there is nothing to do. Reckoned from what clients know too.
	 */
	public int repairCost() {
		int parts = getParts() & ~P_FIRE;
		if (this.dataTracker.get(DAMAGE) == 0L && parts == 0 && getLoose() == 0 && getEngineHealth() >= 1f && getChar() <= 0f) {
			// Sound, but perhaps due a service: scraped paint, worn tyres or pads
			return this.dataTracker.get(SCRAPES) != 0 || getTyreWear() > 0.3f || getPadWear() > 0.3f ? 1 : 0;
		}
		float cost = 2f + 10f * getBodyDamage() + 8f * (1f - getEngineHealth()) + 0.5f * Integer.bitCount(parts) + 0.25f * Integer.bitCount(getLoose())
				+ 4f * Integer.bitCount(parts & P_SHELL) + 12f * getChar();
		return MathHelper.clamp(MathHelper.ceil(cost), 2, 48);
	}

	/** The workshop's repair: everything bent, broken, torn off, worn or burnt is made good, and the car is washed. */
	public void workshopRepair() {
		setZones(new float[ZONES]);
		this.dataTracker.set(PARTS, 0);
		this.dataTracker.set(LOOSE, 0);
		this.dataTracker.set(ENGINE_HEALTH, 1f);
		this.dataTracker.set(CHAR, 0f);
		this.dataTracker.set(SCRAPES, 0);
		this.fuse = -1;
		this.fireAge = 0;
		this.tyreWearExact = 0f;
		this.padWearExact = 0f;
		this.dirtExact = 0f;
		this.tempExact = Math.min(this.tempExact, 0.4f);
		this.dataTracker.set(TYRE_WEAR, 0f);
		this.dataTracker.set(PAD_WEAR, 0f);
		this.dataTracker.set(DIRT, 0f);
		this.dataTracker.set(TEMP, Math.min(1f, this.tempExact));
	}

	/** Boost the turbocharger is making, 0 to 1. */
	public float getBoost() {
		return this.boost;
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

	public float getRoll() {
		return this.roll;
	}

	public float getTumblePitch() {
		return this.tumblePitch;
	}

	/** Lying on its roof or side. */
	public boolean isOverturned() {
		return Math.abs(this.roll) > (this.spec.bike ? 60f : 100f);
	}

	public int getLoose() {
		return this.dataTracker.get(LOOSE);
	}

	public boolean isLoose(int part) {
		return (getLoose() & part) != 0;
	}

	public float getTemp() {
		return this.dataTracker.get(TEMP);
	}

	public float getPadWear() {
		return this.dataTracker.get(PAD_WEAR);
	}

	/** Puts fuel in the tank. Returns false if it is full already. */
	public boolean addFuel(float litres) {
		if (getFuel() > this.spec.tank - 0.5f) {
			return false;
		}
		this.dataTracker.set(FUEL, Math.min(this.spec.tank, getFuel() + litres));
		return true;
	}

	public boolean isLocked() {
		return hasSwitch(F_LOCKED);
	}

	// ------------------------------------------------------------------ ownership and keys

	/** The player's name when they took the vehicle, for messages; null while it is nobody's. */
	private String ownerName;
	/** What a key must carry to turn this vehicle's lock. A vehicle's own id until somebody lays claim to it. */
	private UUID keyId;
	private int lockFlash;
	private int lockSeen = -1;

	public boolean isOwned() {
		return this.owner != null;
	}

	public UUID getOwnerId() {
		return this.owner;
	}

	/** The owner's name as it was when they claimed the vehicle, or null if it has none. */
	public String getOwnerName() {
		return this.ownerName;
	}

	/** The id a key has to carry to work this vehicle's lock. */
	public UUID getKeyId() {
		return this.keyId != null ? this.keyId : getUuid();
	}

	/** Server: makes this player the owner. Keys already cut for the vehicle go on working. */
	public void setOwner(ServerPlayerEntity player) {
		this.owner = player.getUuid();
		this.ownerName = player.getGameProfile().getName();
	}

	/** Server: hands the vehicle to nobody; it can be claimed again with a blank key. */
	public void clearOwner() {
		this.owner = null;
		this.ownerName = null;
	}

	public boolean isOwner(PlayerEntity player) {
		return this.owner != null && this.owner.equals(player.getUuid());
	}

	public boolean hasKey(PlayerEntity player) {
		return VehicleKeys.holds(player, getKeyId());
	}

	/** Operators may open, drive and break any vehicle. */
	private static boolean isOperator(PlayerEntity player) {
		return player.hasPermissionLevel(2);
	}

	/**
	 * Whether this player may get in, open it, fuel it, work on it and break it: always while it is unlocked,
	 * and while locked only with its key about them, or as an operator.
	 */
	public boolean canAccess(PlayerEntity player) {
		return !isLocked() || hasKey(player) || isOperator(player);
	}

	/** A key cut for this vehicle, ready to hand to a player. A vehicle never has more than one lock. */
	public static ItemStack createKey(GolfEntity car) {
		ItemStack key = new ItemStack(GolfGti.CAR_KEY);
		VehicleKeys.bind(key, car.getKeyId());
		return key;
	}

	/** Locks or unlocks, with the lamps flashing and the lock clunking for everyone nearby. */
	public void setLocked(boolean locked) {
		if (isLocked() == locked) {
			return;
		}
		setSwitch(F_LOCKED, locked);
		playSound(GolfGti.DOOR, 0.6f, locked ? 1.4f : 1.2f);
		playSound(locked ? GolfGti.BLINKER_ON : GolfGti.BLINKER_OFF, 1.0f, 1.0f);
	}

	/** Server: the lock button inside, for whoever drives. */
	private void toggleLockFromInside(ServerPlayerEntity player) {
		setLocked(!isLocked());
		player.sendMessage(Text.translatable(isLocked() ? "golfgti.msg.locked" : "golfgti.msg.unlocked"), true);
	}

	/** Tells a player the vehicle is locked against them. */
	private void refuse(PlayerEntity player) {
		if (!getWorld().isClient) {
			playSound(GolfGti.SWITCH, 0.8f, 0.6f);
			player.sendMessage(Text.translatable("golfgti.msg.is_locked"), true);
		}
	}

	/**
	 * A blank key is cut for the vehicle by whoever owns it, by an operator, or by the first player to lay claim to
	 * an unowned one: that makes the owner. A cut key turns the lock, whoever holds it.
	 */
	private void useKey(PlayerEntity player, ItemStack key) {
		UUID cut = VehicleKeys.keyId(key);
		if (cut == null) {
			boolean mine = this.owner == null || isOwner(player) || isOperator(player);
			if (!mine) {
				player.sendMessage(Text.translatable("golfgti.msg.key_not_yours"), true);
				return;
			}
			boolean claimed = this.owner == null;
			if (claimed && player instanceof ServerPlayerEntity claimant) {
				setOwner(claimant);
			}
			VehicleKeys.bind(key, getKeyId());
			playSound(SoundEvents.BLOCK_ANVIL_USE, 0.4f, 1.8f);
			player.sendMessage(Text.translatable(claimed ? "golfgti.msg.key_cut" : "golfgti.msg.key_duplicate"), true);
		} else if (!cut.equals(getKeyId())) {
			player.sendMessage(Text.translatable("golfgti.msg.key_wrong"), true);
		} else {
			setLocked(!isLocked());
			player.sendMessage(Text.translatable(isLocked() ? "golfgti.msg.locked" : "golfgti.msg.unlocked"), true);
		}
	}

	/** Wheel and tyre work is done with the car standing still and a jack to hand. */
	private boolean canJackUp(PlayerEntity player) {
		if (Math.abs(this.speed) > 0.5f || hasPassengers()) {
			player.sendMessage(Text.translatable("golfgti.msg.jack_moving"), true);
			return false;
		}
		if (!player.getAbilities().creativeMode && !player.getInventory().contains(new ItemStack(GolfGti.JACK))) {
			player.sendMessage(Text.translatable("golfgti.msg.jack_needed"), true);
			return false;
		}
		return true;
	}

	/** Workshop items: a spare wheel, a set of tyres, brake pads, coolant. Returns null if the stack is none of them. */
	private ActionResult service(PlayerEntity player, ItemStack stack) {
		boolean done;
		if (stack.isOf(GolfGti.SPARE_WHEEL)) {
			// A missing wheel first, then a flat one
			int wheel = -1;
			for (int i = 3; i >= 0; i--) {
				if (isWheelLost(i) || wheel < 0 && isTyreFlat(i) || wheel >= 0 && !isWheelLost(wheel) && isWheelLost(i)) {
					wheel = i;
				}
			}
			if (wheel < 0) {
				return ActionResult.PASS;
			}
			done = getWorld().isClient || canJackUp(player);
			if (done && !getWorld().isClient) {
				this.dataTracker.set(PARTS, getParts() & ~(P_WHEEL << wheel) & ~(P_TYRE << wheel));
				playSound(SoundEvents.BLOCK_ANVIL_PLACE, 0.5f, 1.5f);
				player.sendMessage(Text.translatable("golfgti.msg.wheel_fitted"), true);
			}
		} else if (stack.isOf(GolfGti.TYRE_SET)) {
			int flats = P_TYRE | P_TYRE << 1 | P_TYRE << 2 | P_TYRE << 3;
			if (getTyreWear() < 0.05f && (getParts() & flats) == 0) {
				return ActionResult.PASS;
			}
			done = getWorld().isClient || canJackUp(player);
			if (done && !getWorld().isClient) {
				this.tyreWearExact = 0f;
				this.dataTracker.set(TYRE_WEAR, 0f);
				this.dataTracker.set(PARTS, getParts() & ~flats);
				playSound(SoundEvents.BLOCK_ANVIL_PLACE, 0.5f, 1.5f);
				player.sendMessage(Text.translatable("golfgti.msg.tyres_fitted"), true);
			}
		} else if (stack.isOf(GolfGti.BRAKE_PADS)) {
			if (getPadWear() < 0.05f) {
				return ActionResult.PASS;
			}
			done = true;
			if (!getWorld().isClient) {
				this.padWearExact = 0f;
				this.dataTracker.set(PAD_WEAR, 0f);
				this.brakeHeat = 0f;
				playSound(SoundEvents.BLOCK_ANVIL_PLACE, 0.4f, 1.8f);
				player.sendMessage(Text.translatable("golfgti.msg.pads_fitted"), true);
			}
		} else if (stack.isOf(GolfGti.COOLANT)) {
			if (!isBroken(P_RADIATOR) && getTemp() < 0.75f) {
				return ActionResult.PASS;
			}
			done = true;
			if (!getWorld().isClient) {
				// Sealant in the bottle stops the leak; the fresh coolant brings the needle down
				this.dataTracker.set(PARTS, getParts() & ~P_RADIATOR);
				this.tempExact = Math.min(this.tempExact, 0.4f);
				this.dataTracker.set(TEMP, this.tempExact);
				playSound(SoundEvents.ITEM_BOTTLE_EMPTY, 0.8f, 1.0f);
				player.sendMessage(Text.translatable("golfgti.msg.coolant_filled"), true);
			}
		} else {
			return null;
		}
		if (done && !getWorld().isClient && !player.getAbilities().creativeMode) {
			stack.decrement(1);
		}
		return ActionResult.success(getWorld().isClient);
	}

	public float getTyreWear() {
		return this.dataTracker.get(TYRE_WEAR);
	}

	public float getDirt() {
		return this.dataTracker.get(DIRT);
	}

	/** How badly the paint is scraped on the roof or a side, 0 to 1. */
	public float getScrape(int where) {
		return (this.dataTracker.get(SCRAPES) >> (where * 8) & 0xFF) / 255f;
	}

	private void addScrape(int where, int amount) {
		int packed = this.dataTracker.get(SCRAPES);
		int level = Math.min(255, (packed >> (where * 8) & 0xFF) + amount);
		this.dataTracker.set(SCRAPES, packed & ~(0xFF << (where * 8)) | level << (where * 8));
	}

	public boolean isBelted(int seat) {
		return (this.dataTracker.get(BELTS) >> seat & 1) != 0;
	}

	public boolean isBelted(Entity passenger) {
		int seat = getPassengerList().indexOf(passenger);
		return seat >= 0 && isBelted(seat);
	}

	/** Any occupant may fasten or undo their own belt. */
	public void toggleBelt(Entity passenger) {
		int seat = getPassengerList().indexOf(passenger);
		if (seat >= 0 && !this.spec.bike) {
			this.dataTracker.set(BELTS, this.dataTracker.get(BELTS) ^ 1 << seat);
			playSound(GolfGti.BELT, 0.7f, isBelted(seat) ? 1.0f : 0.8f);
		}
	}

	/** True when the driver works the clutch pedal himself. */
	public boolean isManualClutch() {
		return hasSwitch(F_MANUAL_CLUTCH) && !hasSwitch(F_AUTO_SHIFT);
	}

	/** Extra height of an overturned car, so that its lowest edge stays near the ground. */
	public float rollRise(float roll, float tumble) {
		float rise = (float) Math.max(0.18, this.spec.halfWidth - this.spec.rollPivot + 0.03) * Math.abs(MathHelper.sin(roll * MathHelper.RADIANS_PER_DEGREE))
				+ (float) (0.64 * Math.max(this.spec.nose, -this.spec.tail)) * Math.abs(MathHelper.sin(tumble * MathHelper.RADIANS_PER_DEGREE));
		// A flattened roof lets an overturned car sit lower
		return rise - getZoneDamage(Z_ROOF) * 0.42f * (1f - MathHelper.cos(roll * MathHelper.RADIANS_PER_DEGREE)) / 2f;
	}

	/** File name of the track the head unit is playing; empty when stopped. */
	public String getRadioTrack() {
		return this.dataTracker.get(RADIO_TRACK);
	}

	public int getRadioSeq() {
		return this.dataTracker.get(RADIO_SEQ);
	}

	public int getRadioVolume() {
		return this.dataTracker.get(RADIO_VOLUME);
	}

	/**
	 * Operates the head unit. The tracks themselves live on each player's computer; the server only passes the
	 * file name on, so it accepts nothing that could be read as a path.
	 */
	public void setRadio(String track, int volume, boolean restart) {
		setRadio(track, volume, restart, -1, null);
	}

	/** How many ticks into its track the head unit is. */
	public int getRadioPosition() {
		return (int) getWorld().getTime() - this.dataTracker.get(RADIO_START);
	}

	/** The player who chose the track that is playing, and so has the file. */
	public UUID getRadioOwner() {
		return this.radioOwner;
	}

	private UUID radioOwner;

	/**
	 * @param position where to pick the track up, in ticks from its start; negative to leave that alone
	 * @param by the player at the controls, if any
	 */
	public void setRadio(String track, int volume, boolean restart, int position, UUID by) {
		// A track may sit in one folder, a playlist, and no deeper
		if (track.length() > RADIO_NAME_LENGTH || track.indexOf('/') != track.lastIndexOf('/') || track.startsWith("/") || track.endsWith("/")
				|| track.contains("\\") || track.contains("..") || track.chars().anyMatch(Character::isISOControl)) {
			return;
		}
		// A burnt-out car plays nothing
		if (getChar() > 0.5f) {
			track = "";
		}
		this.dataTracker.set(RADIO_VOLUME, MathHelper.clamp(volume, 0, RADIO_MAX_VOLUME));
		boolean seek = position >= 0 && !track.isEmpty();
		if (!track.equals(getRadioTrack()) || (restart || seek) && !track.isEmpty()) {
			if (!track.equals(getRadioTrack()) && by != null) {
				this.radioOwner = by;
			}
			this.dataTracker.set(RADIO_TRACK, track);
			this.dataTracker.set(RADIO_START, (int) getWorld().getTime() - Math.max(0, position));
			this.dataTracker.set(RADIO_SEQ, getRadioSeq() + 1);
			if (!seek) {
				playSound(GolfGti.SWITCH, 0.6f, 1.1f);
			}
		}
	}

	public float getChar() {
		return this.dataTracker.get(CHAR);
	}

	public boolean isWheelLost(int wheel) {
		return isBroken(P_WHEEL << wheel);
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
		int parts = this.dataTracker.get(PARTS);
		// Tracks neither puncture nor come off
		return this.spec.tracked ? parts & ~(P_TYRES | P_WHEELS) : parts;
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
		return this.dataTracker.get(DAMAGE) != 0L || getParts() != 0 || getEngineHealth() < 1f || getChar() > 0f;
	}

	public boolean isHighBeamOn() {
		return getLights() == LIGHTS_LOW && hasSwitch(F_HIGH_BEAM);
	}

	public boolean isSignalling(boolean left) {
		return this.lockFlash > 0 || hasSwitch(F_HAZARD) || hasSwitch(left ? F_LEFT : F_RIGHT);
	}

	/** True during the lit half of the indicator relay cycle. */
	public boolean isBlinkLit() {
		if (this.lockFlash > 0) {
			return this.lockFlash / 3 % 2 == 1;
		}
		// Keyed to the world clock, so every player sees every indicator and hazard flash in step
		return getWorld().getTime() % BLINK_PERIOD < BLINK_PERIOD / 2;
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
		this.prevRoll = this.roll;
		this.prevTumblePitch = this.tumblePitch;
		super.tick();

		if (isLogicalSideForUpdatingMovement() && !this.machinery.isCarried()) {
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
			busTick();
		}
		keepClear();
		checkBlockCollision();
	}

	private void pushTrackers() {
		this.dataTracker.set(GEAR, this.gear);
		this.dataTracker.set(DRIVE_FLAGS, this.driveFlags);
		this.dataTracker.set(RPM, this.rpm);
		this.dataTracker.set(SPEED, this.speed);
		this.dataTracker.set(STEER, this.steer);
		this.dataTracker.set(THROTTLE, this.throttle);
		this.dataTracker.set(ROLL, this.roll);
		this.dataTracker.set(TUMBLE_PITCH, this.tumblePitch);
	}

	private void pullTrackers() {
		this.gear = this.dataTracker.get(GEAR);
		this.driveFlags = this.dataTracker.get(DRIVE_FLAGS);
		this.rpm = this.dataTracker.get(RPM);
		this.speed = this.dataTracker.get(SPEED);
		this.steer = this.dataTracker.get(STEER);
		this.throttle = this.dataTracker.get(THROTTLE);
		this.roll = this.dataTracker.get(ROLL);
		this.tumblePitch = this.dataTracker.get(TUMBLE_PITCH);
	}

	public void applyDriverState(CarStatePayload state) {
		this.gear = MathHelper.clamp(state.gear(), -1, this.spec.topGear);
		this.rpm = MathHelper.clamp(state.rpm(), 0f, 8000f);
		this.speed = MathHelper.clamp(state.speed(), -80f, 80f);
		this.steer = MathHelper.clamp(state.steer(), -1f, 1f);
		this.throttle = MathHelper.clamp(state.throttle(), 0f, 1f);
		this.driveFlags = state.flags() & 7;
		this.roll = Float.isFinite(state.roll()) ? MathHelper.wrapDegrees(state.roll()) : 0f;
		this.tumblePitch = Float.isFinite(state.pitch()) ? MathHelper.wrapDegrees(state.pitch()) : 0f;
		pushTrackers();
	}

	// ------------------------------------------------------------------ physics

	private double torqueAt(double rpm) {
		double[][] own = this.spec.curve;
		if (own != null) {
			for (int i = 1; i < own.length; i++) {
				if (rpm <= own[i][0]) {
					return own[i - 1][1] + (own[i][1] - own[i - 1][1]) * (rpm - own[i - 1][0]) / (own[i][0] - own[i - 1][0]);
				}
			}
			return 0;
		}
		rpm /= this.spec.rev;
		for (int i = 1; i < TORQUE_CURVE.length; i++) {
			if (rpm <= TORQUE_CURVE[i][0]) {
				float[] a = TORQUE_CURVE[i - 1];
				float[] b = TORQUE_CURVE[i];
				return (a[1] + (b[1] - a[1]) * (rpm - a[0]) / (b[0] - a[0])) * this.spec.torque;
			}
		}
		return 0;
	}

	/** Pumping and friction losses with the throttle closed, in N·m. */
	private double engineBrakeTorque(double rpm) {
		return (18 + 0.011 * rpm / this.spec.rev) * this.spec.torque;
	}

	private double maxSteerAngle(double absSpeed, double grip) {
		// Full lock when slow; at speed the wheel only turns a little past the tyres' grip limit
		return Math.min(this.spec.maxSteer, Math.atan(1.3 * Math.max(grip, 0.3) * G * this.spec.wheelbase / Math.max(absSpeed * absSpeed, 1.0)));
	}

	private double totalRatio(int g) {
		return g == 0 ? 0 : (g < 0 ? -this.spec.reverse : this.spec.ratios[g]) * this.spec.finalDrive * Tuning.finalDrive(getMods());
	}

	private Surface surfaceUnder() {
		World world = getWorld();
		BlockState feet = getBlockStateAtPos();
		if (feet.isOf(Blocks.SNOW) || feet.isOf(Blocks.POWDER_SNOW)) {
			return Surface.SNOW;
		}
		BlockState below = world.getBlockState(getVelocityAffectingPos());
		float slip = below.getBlock().getSlipperiness();
		if (slip > 0.9f) {
			return Surface.ICE;
		}
		if (slip > 0.7f) {
			return Surface.SLICK;
		}
		if (below.isIn(BlockTags.SNOW)) {
			return Surface.SNOW;
		}
		if (below.isIn(BlockTags.SAND) || below.isOf(Blocks.SOUL_SAND) || below.isOf(Blocks.SOUL_SOIL)) {
			return Surface.SAND;
		}
		if (below.isOf(Blocks.GRAVEL) || below.isOf(Blocks.SUSPICIOUS_GRAVEL)) {
			return Surface.GRAVEL;
		}
		if (below.isIn(BlockTags.DIRT) || below.isOf(Blocks.FARMLAND) || below.isOf(Blocks.DIRT_PATH)) {
			return Surface.DIRT;
		}
		return Surface.ROAD;
	}

	/** Rain makes tarmac greasy and turns earth to mud. */
	private double weatherGrip(Surface surface) {
		if ((surface == Surface.ROAD || surface == Surface.DIRT) && getWorld().hasRain(getBlockPos().up(2))) {
			return surface == Surface.ROAD ? 0.8 : 0.75;
		}
		return 1.0;
	}

	/** Share of the given wheels that are on the ground, never less than a quarter. */
	private double contact(int from, int to) {
		int count = 0;
		for (int i = from; i < to; i++) {
			if (this.wheelContact[i]) {
				count++;
			}
		}
		return Math.max(0.25, count / (double) (to - from));
	}

	public static final int GATE_OPEN = 0;
	public static final int GATE_NEEDS_CLUTCH = 1;
	public static final int GATE_BAULKED = 2;

	/** Whether the lever will go into the given gear right now. */
	public int gearGate(int target) {
		if (target == 0 || target == this.gear) {
			return GATE_OPEN;
		}
		if (target > this.spec.topGear) {
			// A slot this gearbox does not have
			return GATE_BAULKED;
		}
		if (isManualClutch() && this.clutch > 0.35f) {
			return GATE_NEEDS_CLUTCH;
		}
		if (target < 0 && this.speed > 1.5f || target > 0 && this.speed < -1.5f) {
			return GATE_BAULKED;
		}
		if (target > 0 && Math.abs(this.speed) / this.spec.tire * RPM_PER_RAD * totalRatio(target) > this.spec.rpm(7200)) {
			return GATE_BAULKED;
		}
		return GATE_OPEN;
	}

	/** Puts the gear lever into a gear, if the box will take it. Called on the simulating side. */
	public boolean selectGear(int gear) {
		if (gear > this.spec.topGear) {
			return false;
		}
		int target = MathHelper.clamp(gear, -1, this.spec.topGear);
		if (target == this.gear || gearGate(target) != GATE_OPEN) {
			return false;
		}
		this.gear = target;
		this.shiftTimer = target != 0 && Math.abs(this.speed) > 1 ? 0.22 * Tuning.shiftTime(getMods()) : 0.05;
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
		if (this.gear < this.spec.topGear && this.rpm > this.spec.rpm(2600 + 3900 * this.throttle)) {
			selectGear(this.gear + 1);
		} else if (this.gear > 1) {
			double lowerRpm = this.rpm * this.spec.ratios[this.gear - 1] / this.spec.ratios[this.gear];
			if (this.rpm < this.spec.rpm(1500) || this.throttle > 0.9f && this.rpm < this.spec.rpm(3200) && lowerRpm < this.spec.rpm(5600)) {
				selectGear(this.gear - 1);
			}
		}
	}

	/**
	 * Which wheels have ground under them. The client works this out with the rest of the suspension; a car that
	 * the server moves itself, with nobody at the wheel, has to look for itself.
	 */
	private void feelForGround() {
		double yaw = Math.toRadians(getYaw());
		double fx = -Math.sin(yaw);
		double fz = Math.cos(yaw);
		boolean ground = isOnGround();
		for (int i = 0; i < 4; i++) {
			double lx = i % 2 == 0 ? this.spec.track : -this.spec.track;
			double lz = i < 2 ? this.spec.frontAxle : this.spec.rearAxle;
			this.wheelGround[i] = groundHeight(getX() + fz * lx + fx * lz, getZ() - fx * lx + fz * lz);
			this.wheelContact[i] = ground && this.wheelGround[i] > getY() - 0.6;
		}
	}

	private void simulate() {
		if (!getWorld().isClient) {
			feelForGround();
		}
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

		if (this.dataTracker.get(RIGHT_SEQ) != this.rightSeq) {
			this.rightSeq = this.dataTracker.get(RIGHT_SEQ);
			if (isOverturned() && isOnGround()) {
				this.righting = true;
				this.tumbling = true;
			}
		}
		if (isUpset()) {
			simulateTumble();
			return;
		}

		Vec3d vel = getVelocity();
		double yaw = Math.toRadians(getYaw());
		double fx = -Math.sin(yaw);
		double fz = Math.cos(yaw);
		double vF = (vel.x * fx + vel.z * fz) * 20;
		double vL = (vel.x * fz - vel.z * fx) * 20;
		boolean ground = isOnGround();
		boolean water = isTouchingWater();
		Surface surface = ground ? surfaceUnder() : Surface.ROAD;
		this.surface = surface;
		// Tracks and four-wheel drive find grip where road tyres do not
		long mods = getMods();
		double offroad = MathHelper.clamp(this.spec.offroad + Tuning.offroad(this.spec, mods), 0, 1);
		double base = surface.grip + (1 - surface.grip) * 0.7 * offroad;
		if (surface.loose) {
			// Gravel tyres, long-travel suspension and a drivetrain tuned for it: a rally car keeps most of its road grip on dirt
			base += (1 - base) * this.spec.looseGrip;
		}
		double grip = ground ? base * weatherGrip(surface) * damagedGrip() * (0.5 + 0.5 * contact(0, 4))
				* Tuning.grip(this.spec, mods, Math.abs(vF)) : 0;
		double drivenContact = this.spec.drive == VehicleSpec.DRIVE_FRONT ? contact(0, 2) : this.spec.drive == VehicleSpec.DRIVE_REAR ? contact(2, 4) : contact(0, 4);
		// Hot brakes fade
		// Hot brakes fade; worn pads never bite as they did
		double fade = (this.brakeHeat < 0.6f ? 1.0 : Math.max(0.35, 1.0 - (this.brakeHeat - 0.6f) * 1.3)) * (1.0 - 0.5 * getPadWear()) * Tuning.brakes(mods);
		boolean manual = isManualClutch() && getControllingPassenger() != null;
		this.clutch = manual ? this.clutch + MathHelper.clamp(1f - this.inClutch - this.clutch, -0.5f, 0.07f) : 1f;
		boolean stalled = false;
		boolean bumpStart = false;
		double thr = running ? this.throttle : 0;
		// A turbocharger needs revs and an open throttle, and a moment to come on song
		this.boost += (float) ((Tuning.boostTarget(mods, this.rpm, thr) - this.boost) * (Tuning.boostTarget(mods, this.rpm, thr) > this.boost ? Tuning.boostLag(mods) : 0.35));
		double power = enginePower() * Tuning.enginePower(mods) * (1 + Tuning.boost(mods) * this.boost);
		double pull = steeringPull();
		double rolling = 0.013 * rollingDrag() * (1 + (surface.drag - 1) * (1 - 0.8 * offroad));
		double airDrag = this.spec.drag * Tuning.drag(this.spec, mods);
		double cornering = Tuning.cornering(this.spec, mods);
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
			if (manual && this.gear != 0 && this.clutch > 0.02f) {
				double wheelRpm = vF / this.spec.tire * RPM_PER_RAD * total;
				if (this.clutch > 0.98f && Math.abs(wheelRpm - r) < this.spec.rpmSpan(200)) {
					// Clutch home: engine and wheels turn together, and a running engine that is dragged too low dies
					r = wheelRpm;
					if (running) {
						double torque = r >= this.spec.limitRpm ? -engineBrakeTorque(r) : torqueAt(r) * thr * power - engineBrakeTorque(r) * (1 - thr);
						drive = torque * total * DRIVELINE_EFFICIENCY / this.spec.tire;
						stalled |= r < this.spec.rpm(450);
					} else {
						hold = (70 + 0.02 * Math.abs(r)) * this.spec.torque * Math.abs(total) / this.spec.tire;
						bumpStart |= r > this.spec.rpm(600);
					}
				} else {
					// Slipping: the clutch passes what its plates can carry, and the engine speeds up or bogs down
					double clutchTorque = this.clutch * 260 * this.spec.torque * MathHelper.clamp((r - wheelRpm) / this.spec.rpmSpan(150), -1, 1);
					double engineTorque;
					if (running) {
						double idle = MathHelper.clamp((this.spec.idleRpm + 100 - r) / 400, 0, 0.6);
						engineTorque = torqueAt(Math.max(r, 0)) * Math.max(thr, idle) * power - engineBrakeTorque(r) * (1 - thr);
					} else {
						engineTorque = -engineBrakeTorque(r) - 20;
					}
					r = Math.max(0, r + (engineTorque - clutchTorque) / (0.16 * this.spec.torque) * dt * RPM_PER_RAD);
					if (r > this.spec.limitRpm) {
						r = this.spec.limitRpm - this.spec.rpmSpan(350);
					}
					drive = clutchTorque * total * DRIVELINE_EFFICIENCY / this.spec.tire;
					stalled |= running && r < this.spec.rpm(400);
					bumpStart |= !running && r > this.spec.rpm(600) && this.clutch > 0.9f;
				}
			} else if (!manual && this.gear != 0 && this.shiftTimer <= 0) {
				double wheelRpm = vF / this.spec.tire * RPM_PER_RAD * total;
				if (!running) {
					// Parked in gear: the wheels have to turn the dead engine over
					r = MathHelper.clamp(Math.abs(wheelRpm), 0, 7000);
					hold = (70 + 0.02 * r) * this.spec.torque * Math.abs(total) / this.spec.tire;
				} else if (wheelRpm < this.spec.rpm(1250)) {
					// Clutch slipping: pulling away, or coasting below idle speed
					if (thr > 0.02) {
						r += (this.spec.rpm(1300 + thr * 1700) - r) * Math.min(1, 8 * dt);
						drive = torqueAt(r) * thr * power * total * DRIVELINE_EFFICIENCY / this.spec.tire;
					} else {
						r += (this.spec.idleRpm - r) * Math.min(1, 6 * dt);
					}
				} else {
					r = wheelRpm;
					double torque = r >= this.spec.limitRpm ? -engineBrakeTorque(r) : torqueAt(r) * thr * power - engineBrakeTorque(r) * (1 - thr);
					drive = torque * total * DRIVELINE_EFFICIENCY / this.spec.tire;
				}
			} else {
				double target = running ? this.spec.idleRpm + thr * (this.spec.limitRpm + 300 - this.spec.idleRpm) : 0;
				double rate = (target > r ? 9000 * (0.3 + thr) : 3500) * this.spec.rev * dt;
				r += MathHelper.clamp(target - r, -rate, rate);
				if (r > this.spec.limitRpm) {
					r = this.spec.limitRpm - this.spec.rpmSpan(350);
				}
			}

			// Only the weight on the driven wheels gives traction: a little under 60% of it on a front-wheel-drive car
			double traction = grip * effectiveMass() * G * this.spec.drivenShare * drivenWheels() * drivenContact;
			if (Math.abs(drive) > traction) {
				if (Math.abs(drive) > traction * 1.04 && absV < 14) {
					flags |= D_WHEELSPIN;
				}
				drive = Math.signum(drive) * traction;
			}
			double resist = airDrag * vF * vF;
			if (ground) {
				resist += rolling * effectiveMass() * G + this.brake * fade * grip * effectiveMass() * G + (handbrake ? 0.42 * grip * effectiveMass() * G : 0) + Math.min(hold, traction);
			}
			if (water) {
				resist += 2500 + 600 * absV;
			}
			vF += drive / effectiveMass() * dt;
			double dec = resist / effectiveMass() * dt;
			vF = Math.abs(vF) <= dec ? 0 : vF - Math.signum(vF) * dec;

			if (ground) {
				// Bent suspension and flat tyres drag the car to one side once it is rolling
				double wheel = MathHelper.clamp(this.steer + pull * Math.min(1, absV / 4), -1, 1);
				// Tracks slew the machine round, on the spot if need be, for as long as the engine drives them
				double yawRate = this.spec.tracked ? this.machinery.trackedYawRate(wheel, vF, running, grip)
						: vF * Math.tan(wheel * maxSteerAngle(absV, grip)) / this.spec.wheelbase;
				boolean rearLoose = handbrake && absV > 3 && !this.spec.tracked;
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
				double lateral = grip * cornering * G * (rearLoose ? 0.35 : 1.0) * dt;
				vL -= MathHelper.clamp(vL, -lateral, lateral);
				if (this.spec.tracked) {
					vF -= vF * this.machinery.trackScrub(wheel, absV) * dt;
				}
			}
		}
		if (this.autoShiftCooldown > 0) {
			this.autoShiftCooldown -= 0.05;
		}
		this.brakeHeat = MathHelper.clamp(this.brakeHeat + (ground ? this.brake * (float) Math.abs(vF) * 0.0003f * Tuning.brakeHeat(mods) : 0f)
				- 0.001f - (float) Math.abs(vF) * 0.00004f, 0f, 1.2f);
		if (this.engineRequestCooldown > 0) {
			this.engineRequestCooldown--;
		} else if (stalled || bumpStart) {
			this.engineRequestCooldown = 10;
			int action = stalled ? CarActionPayload.STALL : CarActionPayload.BUMP_START;
			if (getWorld().isClient) {
				clientActionSender.accept(action);
			} else {
				handleEngineRequest(action);
			}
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
		motion = smashThrough(motion);
		Vec3d limited = limitByOverhangs(motion, fx, fz);
		setVelocity(limited);
		double yBefore = getY();
		move(MovementType.SELF, getVelocity());
		detectImpact(motion, limited, fx, fz, ground);
		if (ground && getY() - yBefore > 0.55) {
			vault(vF, vL);
		}
		Vec3d after = getVelocity();
		setVelocity(after.x, after.y * 0.98, after.z);
	}

	/**
	 * A block-high rock or ledge taken at speed does not lift the car gently: the front suspension takes the
	 * blow and the car is thrown into the air, turning over as it goes.
	 */
	private void vault(double vF, double vL) {
		float travel = (float) Math.sqrt(vF * vF + vL * vL);
		if (travel < VAULT_SPEED || this.impactCooldown > 0) {
			return;
		}
		Vec3d v = getVelocity();
		setVelocity(v.x * 0.6, v.y, v.z * 0.6);
		float pitchKick = (float) Math.signum(vF) * Math.min(16f, (travel - VAULT_SPEED) * 0.4f + 2f);
		float rollKick = (float) vL * -2f + (this.random.nextFloat() - 0.5f) * travel * 0.9f;
		upset(rollKick, pitchKick, 0.26 + travel * 0.006);
		this.impactCooldown = 5;
		report((float) -vF * 0.4f, (float) -vL * 0.4f, 0.9f + travel * 0.01f, 0f);
	}

	private boolean isUpset() {
		return this.tumbling || Math.abs(this.roll) > 15f || Math.abs(this.tumblePitch) > 15f;
	}

	/** Throws the car off its wheels with the given spin (degrees per tick) and upward speed (blocks per tick). */
	private void upset(float rollKick, float pitchKick, double lift) {
		this.tumbling = true;
		this.rollVel = MathHelper.clamp(this.rollVel + rollKick, -40f, 40f);
		this.pitchVel = MathHelper.clamp(this.pitchVel + pitchKick, -24f, 24f);
		Vec3d v = getVelocity();
		setVelocity(v.x, Math.max(v.y, lift), v.z);
		setOnGround(false);
	}

	private void report(float forward, float lateral, float vertical, float roof) {
		if (getWorld().isClient) {
			clientImpactSender.send(forward, lateral, vertical, roof);
		} else {
			applyImpact(forward, lateral, vertical, roof, true);
		}
	}

	private static float approach(float value, float target, float step) {
		float delta = MathHelper.wrapDegrees(target - value);
		return Math.abs(delta) <= step ? target : value + Math.copySign(step, delta);
	}

	/** How far the car is from upright: 0 on its wheels, 1 on its roof. */
	private float inverted() {
		return (1f - Math.min(MathHelper.cos(this.roll * MathHelper.RADIANS_PER_DEGREE), MathHelper.cos(this.tumblePitch * MathHelper.RADIANS_PER_DEGREE))) / 2f;
	}

	/**
	 * The car is off its wheels: no drive, no steering. It flies, rolls for as long as it is still travelling,
	 * scrapes to a halt on its bodywork and comes to rest on its wheels or its roof, whichever is nearer.
	 */
	private void simulateTumble() {
		Vec3d vel = getVelocity();
		boolean ground = isOnGround();
		double vx = vel.x;
		double vz = vel.z;
		double vy = vel.y - (hasNoGravity() ? 0 : 0.08);
		double travel = Math.sqrt(vx * vx + vz * vz);
		if (isTouchingWater()) {
			vy = Math.max(vy, -0.12);
			vx *= 0.8;
			vz *= 0.8;
		}
		if (ground) {
			// Steel on the road: about one g of friction
			double keep = travel > 0.025 ? (travel - 0.025) / travel : 0;
			vx *= keep;
			vz *= keep;
			this.rollVel *= 0.86f;
			this.pitchVel *= 0.6f;
			if (Math.abs(this.rollVel) > 12f && travel > 0.15) {
				// Still rolling: the next edge of the body kicks it back into the air
				vy = 0.14 + travel * 0.12;
			}
		}
		this.driveFlags = ground && travel > 0.1 ? D_SKID : 0;
		this.roll = MathHelper.wrapDegrees(this.roll + this.rollVel);
		this.tumblePitch = MathHelper.wrapDegrees(this.tumblePitch + this.pitchVel);
		if (this.spin != 0) {
			setYaw(getYaw() + this.spin);
			this.spin = Math.abs(this.spin) < 0.1f ? 0 : this.spin * 0.9f;
		}

		if (ground && Math.abs(this.rollVel) < 5f && Math.abs(this.pitchVel) < 5f) {
			float pitchRest = Math.abs(this.tumblePitch) > 90f ? Math.copySign(180f, this.tumblePitch) : 0f;
			this.tumblePitch = approach(this.tumblePitch, pitchRest, 12f);
			if (Math.abs(this.tumblePitch) > 179.5f) {
				// On its roof pointing backwards is the same pose as rolled over and turned round
				this.tumblePitch = 0f;
				this.prevTumblePitch = 0f;
				this.roll = MathHelper.wrapDegrees(this.roll + 180f);
				this.prevRoll = this.roll;
				setYaw(getYaw() + 180f);
				this.prevYaw = getYaw();
				this.lastYaw = getYaw();
			}
			// A motorcycle comes to rest lying on its side, a car on its roof
			float rollRest = !this.righting && Math.abs(this.roll) > (this.spec.bike ? 40f : 90f) ? Math.copySign(this.spec.bike ? 90f : 180f, this.roll) : 0f;
			this.roll = approach(this.roll, rollRest, this.righting ? 7f : 10f);
			if (Math.abs(MathHelper.wrapDegrees(this.roll - rollRest)) < 0.01f && this.tumblePitch == 0f) {
				this.rollVel = 0f;
				this.pitchVel = 0f;
				if (travel < 0.02) {
					this.tumbling = false;
					this.righting = false;
				}
			}
		}

		double yaw = Math.toRadians(getYaw());
		double fx = -Math.sin(yaw);
		double fz = Math.cos(yaw);
		this.rpm += ((isEngineRunning() ? this.spec.idleRpm : 0f) - this.rpm) * 0.2f;
		this.speed = (float) ((vx * fx + vz * fz) * 20);
		Vec3d motion = smashThrough(new Vec3d(vx, vy, vz));
		Vec3d limited = limitByOverhangs(motion, fx, fz);
		setVelocity(limited);
		move(MovementType.SELF, getVelocity());
		detectImpact(motion, limited, fx, fz, ground);
		Vec3d after = getVelocity();
		double bounce = after.y;
		if (!ground && isOnGround() && motion.y < -0.2) {
			// Every landing takes speed out of it, and turns what is left into more rolling
			if (travel * 20 > 3 && Math.abs(this.rollVel) > 3f) {
				this.rollVel = Math.copySign(Math.min(34f, 0.5f * Math.abs(this.rollVel) + (float) travel * 26f), this.rollVel);
			}
			after = new Vec3d(after.x * 0.75, after.y, after.z * 0.75);
			bounce = motion.y < -0.35 ? -motion.y * 0.3 : after.y;
		}
		setVelocity(after.x, bounce * 0.98, after.z);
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
		// Only a collision counts: soul sand and honey also slow the car within a tick. An axis that was
		// blocked loses all its speed, even if the car could still close a gap to the obstacle this tick.
		boolean hitX = limited.x != wanted.x || this.horizontalCollision && after.x == 0 && limited.x != 0;
		boolean hitZ = limited.z != wanted.z || this.horizontalCollision && after.z == 0 && limited.z != 0;
		double dx = hitX ? -wanted.x * 20 : 0;
		double dz = hitZ ? -wanted.z * 20 : 0;
		float forward = (float) (dx * fx + dz * fz);
		float lateral = (float) (dx * fz - dz * fx);
		float vertical = !wasOnGround && isOnGround() && wanted.y < 0 ? (float) -wanted.y : 0;
		float roof = 0;
		float inverted = inverted();
		if (inverted > 0.15f) {
			// Coming down on the roof or a side instead of the wheels
			roof = vertical > 0.15f ? Math.min(0.5f, inverted * (0.06f + vertical * 0.4f)) : 0f;
			vertical = 0;
		}
		float severity = MathHelper.sqrt(forward * forward + lateral * lateral);
		if (severity < MIN_IMPACT && vertical < MIN_LANDING && roof <= 0f) {
			return;
		}
		this.impactCooldown = severity < MIN_IMPACT ? 2 : 5;
		if (severity >= MIN_IMPACT) {
			// Steel is not elastic: a little rebound, and a hit away from the centre of mass turns the car
			setVelocity(hitX ? -wanted.x * 0.1 : after.x, after.y, hitZ ? -wanted.z * 0.1 : after.z);
			float end = -forward / severity;
			this.spin = MathHelper.clamp(this.spin - lateral * end * 0.9f, -14f, 14f);

			// Tripped sideways the car rolls over; stopped dead from high speed the tail comes up and over
			float rollKick = 0;
			float pitchKick = 0;
			if (Math.abs(lateral) > 6f) {
				rollKick = Math.signum(lateral) * Math.min(38f, 6f + Math.abs(lateral) * 2.4f);
			}
			if (Math.abs(forward) > 20f) {
				pitchKick = Math.signum(forward) * Math.min(20f, (Math.abs(forward) - 16f) * 0.5f);
				rollKick += (this.random.nextFloat() - 0.5f) * Math.abs(forward) * 0.5f;
			}
			if (this.spec.bike && severity >= BIKE_FALL) {
				// A motorcycle does not roll over: it goes down on one side
				float side = Math.abs(lateral) > 1f ? Math.signum(lateral) : this.random.nextBoolean() ? 1f : -1f;
				rollKick = side * Math.max(Math.abs(rollKick), 28f);
			}
			if (rollKick != 0 || pitchKick != 0) {
				upset(rollKick, pitchKick, 0.2 + severity * 0.006);
			}
		}
		report(forward, lateral, vertical, roof);
	}

	/** @param crush whether a crawler ground it under, as it does anything that is not earth, rather than a car drove through it */
	private record Smash(float minSpeed, double cost, float bump, boolean crush) {
		Smash(float minSpeed, double cost, float bump) {
			this(minSpeed, cost, bump, false);
		}
	}

	private static final List<ScreenHandlerType<GenericContainerScreenHandler>> TRUNK_SCREENS = List.of(ScreenHandlerType.GENERIC_9X1, ScreenHandlerType.GENERIC_9X2,
			ScreenHandlerType.GENERIC_9X3, ScreenHandlerType.GENERIC_9X4, ScreenHandlerType.GENERIC_9X5, ScreenHandlerType.GENERIC_9X6);
	private static final Smash SMASH_PLANT = new Smash(1f, 0.0, 0f);
	private static final Smash SMASH_LEAVES = new Smash(3f, 0.03, 0f);
	private static final Smash SMASH_PANE = new Smash(5f, 0.05, 0f);
	private static final Smash SMASH_FENCE = new Smash(8f, 0.12, 3.2f);
	private static final Smash SMASH_GLASS = new Smash(9f, 0.15, 4f);
	/** Earth before a lowered dozer blade. */
	private static final Smash SMASH_EARTH = new Smash(0.25f, 0.06, 0f);

	public boolean isBladeDown() {
		return this.spec.tool == VehicleSpec.TOOL_BLADE && hasSwitch(F_TOOL);
	}

	/** What a car can drive straight through, the speed (m/s) that takes and what it costs. */
	@Nullable
	private Smash smashable(BlockState state) {
		if (state.isAir()) {
			return null;
		}
		if (isBladeDown() && (isBladeFloat() ? state.isOf(Blocks.SNOW) : state.isIn(BlockTags.SHOVEL_MINEABLE))) {
			return SMASH_EARTH;
		}
		Block block = state.getBlock();
		if (state.isIn(BlockTags.LEAVES)) {
			return SMASH_LEAVES;
		}
		if (block instanceof PlantBlock || state.isIn(BlockTags.CROPS) || state.isIn(BlockTags.FLOWERS) || state.isIn(BlockTags.SAPLINGS)
				|| state.isOf(Blocks.SUGAR_CANE) || state.isOf(Blocks.BAMBOO) || state.isOf(Blocks.COBWEB)) {
			return SMASH_PLANT;
		}
		if (state.isIn(BlockTags.WOODEN_FENCES) || state.isIn(BlockTags.FENCE_GATES)) {
			return SMASH_FENCE;
		}
		if (state.getSoundGroup() == BlockSoundGroup.GLASS) {
			if (block instanceof PaneBlock) {
				return SMASH_PANE;
			}
			if (block instanceof TransparentBlock) {
				return SMASH_GLASS;
			}
		}
		if (crushes() && !state.isIn(BlockTags.SHOVEL_MINEABLE) && !(block instanceof FluidBlock) && !state.isOf(GolfGti.HEADLIGHT_GLOW)) {
			// Whatever can be broken at all goes under the tracks; the harder it is, the more it holds the machine up
			float hardness = block.getHardness();
			return hardness < 0 ? null : new Smash(0.25f, Math.min(0.5, 0.05 + 0.02 * hardness), 0f, true);
		}
		return null;
	}

	/**
	 * A crawler under power grinds down everything in its way: walls, trees, whatever stands there. Only the earth
	 * itself it climbs like any ground, until the blade is lowered to cut it.
	 */
	public boolean crushes() {
		return this.spec.tracked && isEngineRunning();
	}

	/**
	 * Breaks the light blocks in the car's path instead of stopping dead at them, and returns the motion that is
	 * left. The driver's client clears them at once so that it does not collide, and the server does the breaking.
	 */
	private Vec3d smashThrough(Vec3d motion) {
		double travel = Math.sqrt(motion.x * motion.x + motion.z * motion.z) * 20;
		boolean crushes = crushes();
		if (travel < (isBladeDown() || crushes ? 0.25 : 1)) {
			return motion;
		}
		this.smashed.values().removeIf(since -> this.age - since > 40);
		World world = getWorld();
		double yaw = Math.toRadians(getYaw());
		double fx = -Math.sin(yaw);
		double fz = Math.cos(yaw);
		double cx = getX() + motion.x;
		double cz = getZ() + motion.z;
		int bottom = MathHelper.floor(getY() + 0.1);
		int top = MathHelper.floor(getY() + (crushes ? this.spec.outlineTop : 1.4));
		double keep = 1;
		float bump = 0;
		BlockPos.Mutable pos = new BlockPos.Mutable();
		int reach = MathHelper.ceil(Math.max(this.spec.outlineNose, -this.spec.outlineTail) + 1.6);
		for (int bx = MathHelper.floor(cx - reach); bx <= MathHelper.floor(cx + reach); bx++) {
			for (int bz = MathHelper.floor(cz - reach); bz <= MathHelper.floor(cz + reach); bz++) {
				double dx = bx + 0.5 - cx;
				double dz = bz + 0.5 - cz;
				// Only what lies within the car's own outline, with room to spare for a crawler that must not snag
				double along = dx * fx + dz * fz;
				double[] slice = this.spec.sliceAt(along);
				if (along > Math.max(this.spec.outlineNose + 0.69, isBladeDown() ? this.spec.nose + 1.6 : 0) || along < this.spec.outlineTail - 0.69
						|| Math.abs(dx * fz - dz * fx) > slice[2] + (crushes ? 0.7 : 0.45)) {
					continue;
				}
				for (int by = bottom; by <= top; by++) {
					pos.set(bx, by, bz);
					BlockState state = world.getBlockState(pos);
					Smash smash = smashable(state);
					if (smash == null || travel < smash.minSpeed || this.smashed.containsKey(pos)) {
						continue;
					}
					if (smash.crush && by >= getY() + slice[3]) {
						// Over the blade and the bonnet, the machine passes under it
						continue;
					}
					if (smash == SMASH_EARTH && (along < this.spec.nose - 1.3 || this.speed < 0)) {
						// The blade only cuts what is in front of it, going forwards
						continue;
					}
					if (world.isClient && !this.dataTracker.get(MAY_SMASH)) {
						// The server would only put it back up: it is as solid as a wall
						continue;
					}
					BlockPos hit = pos.toImmutable();
					this.smashed.put(hit, this.age);
					// A whole row goes down for little more than the price of one
					keep = Math.min(keep, 1 - smash.cost) * 0.99;
					bump = Math.max(bump, smash.bump);
					if (world.isClient) {
						world.addBlockBreakParticles(hit, state);
						world.setBlockState(hit, state.getFluidState().getBlockState(), Block.NOTIFY_ALL);
						clientSmashSender.accept(hit);
					} else if (world.getGameRules().getBoolean(GameRules.DO_MOB_GRIEFING)) {
						if (!(smash == SMASH_EARTH && this.machinery.cutEarth(hit, state))) {
							world.breakBlock(hit, true, this);
						}
					}
				}
			}
		}
		if (bump > 0 && this.impactCooldown == 0) {
			report((float) -Math.signum(this.speed) * Math.min(bump, 8f), 0, 0, 0);
		}
		return keep < 1 ? new Vec3d(motion.x * keep, motion.y, motion.z * keep) : motion;
	}

	/** A block the driver's client has ploughed through. Refused ones are sent back so the client puts them up again. */
	public void smashFromDriver(BlockPos pos, ServerPlayerEntity player) {
		World world = getWorld();
		BlockState state = world.getBlockState(pos);
		Smash smash = smashable(state);
		boolean allowed = smash != null && pos.getSquaredDistance(getPos()) < 64 && this.recentSpeed >= smash.minSpeed * 0.6f
				&& world.getGameRules().getBoolean(GameRules.DO_MOB_GRIEFING) && player.canModifyBlocks() && world.canPlayerModifyAt(player, pos);
		if (allowed) {
			if (!(smash == SMASH_EARTH && this.machinery.cutEarth(pos, state))) {
				world.breakBlock(pos, true, this);
			}
		} else {
			player.networkHandler.sendPacket(new BlockUpdateS2CPacket(world, pos));
		}
	}

	/** Stalling and bump starting come from the driving physics, so the simulating side asks for them. */
	public void handleEngineRequest(int action) {
		if (action == CarActionPayload.STALL && isEngineRunning()) {
			this.dataTracker.set(ENGINE, ENGINE_OFF);
			playSound(GolfGti.STALL, 0.9f, 1.0f);
		} else if (action == CarActionPayload.BUMP_START && getEngineState() == ENGINE_OFF && getFuel() > 0f && getEngineHealth() > 0.05f
				&& Math.abs(this.speed) > 1.5f && getFluidHeight(FluidTags.WATER) < 0.9 && !isBroken(P_FIRE)) {
			this.dataTracker.set(ENGINE, ENGINE_RUNNING);
		}
	}

	private int flatTyres() {
		return Integer.bitCount(getParts() & P_TYRES);
	}

	private int lostWheels() {
		return Integer.bitCount(getParts() & P_WHEELS);
	}

	/** Share of the driven wheels that is still on the car. */
	private double drivenWheels() {
		int from = this.spec.drive == VehicleSpec.DRIVE_REAR ? 2 : 0;
		int to = this.spec.drive == VehicleSpec.DRIVE_FRONT ? 2 : 4;
		int lost = 0;
		for (int i = from; i < to; i++) {
			lost += isWheelLost(i) ? 1 : 0;
		}
		return (to - from - lost) / (double) (to - from);
	}

	private double damagedGrip() {
		return Math.max(0.3, 1.0 - 0.2 * getBodyDamage() - 0.12 * flatTyres() - 0.2 * lostWheels()) * (1.0 - 0.3 * getTyreWear());
	}

	/** Rolling resistance multiplier: flat tyres and bodywork rubbing on the wheels. */
	private double rollingDrag() {
		return 1.0 + 3.0 * flatTyres() + 9.0 * lostWheels()
				+ (isLoose(L_BUMPER_F) ? 0.8 : 0) + (isLoose(L_BUMPER_R) ? 0.8 : 0) + (isLoose(L_EXHAUST_HANGING) ? 0.4 : 0)
				+ 6.0 * Math.max(getZoneDamage(Z_FRONT_L), getZoneDamage(Z_FRONT_R))
				+ 3.0 * Math.max(getZoneDamage(Z_REAR_L), getZoneDamage(Z_REAR_R));
	}

	/** Steering offset from bent suspension and flat tyres, positive to the left. */
	private double steeringPull() {
		double pull = (getZoneDamage(Z_FRONT_L) - getZoneDamage(Z_FRONT_R)) * 0.15;
		pull += (isTyreFlat(0) ? 0.12 : 0) - (isTyreFlat(1) ? 0.12 : 0);
		pull += (isTyreFlat(2) ? 0.05 : 0) - (isTyreFlat(3) ? 0.05 : 0);
		pull += (isWheelLost(0) ? 0.3 : 0) - (isWheelLost(1) ? 0.3 : 0);
		pull += (isWheelLost(2) ? 0.12 : 0) - (isWheelLost(3) ? 0.12 : 0);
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
	 * The hitbox is a square around the cabin; everything else of the vehicle meets walls by its outline, slice by
	 * slice, each as wide and as tall as the bodywork is there and turned with the vehicle. The slices start above
	 * step height: kerbs and single blocks are climbed, walls stop the car.
	 */
	private Vec3d limitByOverhangs(Vec3d motion, double fx, double fz) {
		if (motion.x == 0 && motion.z == 0) {
			return motion;
		}
		Vec3d horizontal = new Vec3d(motion.x, 0, motion.z);
		double ax = Math.abs(fx);
		double az = Math.abs(fz);
		for (double[] slice : outline()) {
			double middle = (slice[0] + slice[1]) / 2;
			double length = (slice[1] - slice[0]) / 2;
			// A little narrower than the bodywork, so that a car as wide as a gap still goes through it
			double half = Math.max(0.3, slice[2] - 0.08);
			double cx = getX() + fx * middle;
			double cz = getZ() + fz * middle;
			double hx = az * half + ax * length;
			double hz = ax * half + az * length;
			Box probe = new Box(cx - hx, getY() + 1.15, cz - hz, cx + hx, getY() + Math.max(1.5, slice[3] - 0.08), cz + hz);
			horizontal = Entity.adjustMovementForCollisions(this, horizontal, probe, getWorld(), List.of());
			// Turning on the spot can swing an end into a wall, and a box that already overlaps a block is no
			// longer stopped by it. Such an end may back out but not push further in.
			double end = Math.abs(middle) < this.spec.width / 2 ? 0 : Math.signum(middle);
			if (end != 0 && getWorld().getBlockCollisions(this, probe.offset(horizontal).contract(0.08, 0, 0.08)).iterator().hasNext()) {
				double inward = (horizontal.x * fx + horizontal.z * fz) * end;
				if (inward > 0) {
					horizontal = horizontal.subtract(fx * inward * end, 0, fz * inward * end);
				}
			}
		}
		horizontal = limitByVehicles(horizontal);
		return new Vec3d(horizontal.x, motion.y, horizontal.z);
	}

	/**
	 * The outline as boxes in the world, for meeting other vehicles: each slice cut across into pieces about as wide
	 * as they are long, so that a vehicle standing at an angle is not made much fatter by boxing it.
	 */
	private List<Box> outlineBoxes() {
		double yaw = Math.toRadians(getYaw());
		double fx = -Math.sin(yaw);
		double fz = Math.cos(yaw);
		double ax = Math.abs(fx);
		double az = Math.abs(fz);
		List<Box> out = new ArrayList<>();
		for (double[] slice : outline()) {
			int cells = Math.max(1, (int) Math.round(slice[2] * 4));
			double hw = slice[2] / cells;
			double hl = (slice[1] - slice[0]) / 2;
			double middle = (slice[0] + slice[1]) / 2;
			double hx = az * hw + ax * hl;
			double hz = ax * hw + az * hl;
			for (int cell = 0; cell < cells; cell++) {
				double across = -slice[2] + hw * (2 * cell + 1);
				double cx = getX() + fx * middle + fz * across;
				double cz = getZ() + fz * middle - fx * across;
				out.add(new Box(cx - hx, getY() + 0.15, cz - hz, cx + hx, getY() + slice[3], cz + hz));
			}
		}
		return out;
	}

	/**
	 * Vehicles meet each other outline to outline. The game itself only stops one square hitbox at another, which
	 * lets a bonnet pass through a boot and leaves most of a lorry as thin air to other traffic.
	 */
	private Vec3d limitByVehicles(Vec3d horizontal) {
		double own = Math.max(this.spec.outlineNose, -this.spec.outlineTail) + 1.0;
		double reach = own + 9.0;
		List<Entity> near = getWorld().getOtherEntities(this, new Box(getX() - reach, getY() - 4, getZ() - reach, getX() + reach,
				getY() + this.spec.outlineTop + 4, getZ() + reach), e -> e instanceof GolfEntity && e.isAlive());
		if (near.isEmpty()) {
			return horizontal;
		}
		List<Box> mine = null;
		double dx = horizontal.x;
		double dz = horizontal.z;
		for (Entity entity : near) {
			GolfEntity other = (GolfEntity) entity;
			double span = own + Math.max(other.spec.outlineNose, -other.spec.outlineTail) + 1.0;
			double ox = other.getX() - getX();
			double oz = other.getZ() - getZ();
			if (ox * ox + oz * oz > span * span) {
				continue;
			}
			if (mine == null) {
				mine = outlineBoxes();
			}
			List<Box> theirs = other.outlineBoxes();
			if (Math.abs(dx) >= Math.abs(dz)) {
				dx = sweep(mine, theirs, true, dx, 0, 0);
				dz = sweep(mine, theirs, false, dz, dx, 0);
			} else {
				dz = sweep(mine, theirs, false, dz, 0, 0);
				dx = sweep(mine, theirs, true, dx, 0, dz);
			}
			// Turning can swing an end into the other vehicle, and boxes that already overlap no longer stop each
			// other: then this one may draw away from it but not push further in
			if ((dx != 0 || dz != 0) && overlaps(mine, theirs, dx, dz)) {
				double away = Math.sqrt(ox * ox + oz * oz);
				if (away > 1.0e-6) {
					double toward = (dx * ox + dz * oz) / away;
					if (toward > 0) {
						dx -= ox / away * toward;
						dz -= oz / away * toward;
					}
				}
			}
		}
		return dx == horizontal.x && dz == horizontal.z ? horizontal : new Vec3d(dx, 0, dz);
	}

	/** How far of a move along one axis is left before any of these boxes, already shifted this far, meets any of those. */
	private static double sweep(List<Box> mine, List<Box> theirs, boolean alongX, double move, double shiftX, double shiftZ) {
		final double slack = 1.0e-7;
		for (Box a : mine) {
			if (move == 0) {
				return 0;
			}
			double minX = a.minX + shiftX;
			double maxX = a.maxX + shiftX;
			double minZ = a.minZ + shiftZ;
			double maxZ = a.maxZ + shiftZ;
			for (Box b : theirs) {
				if (a.maxY <= b.minY + slack || a.minY >= b.maxY - slack) {
					continue;
				}
				if (alongX) {
					if (maxZ <= b.minZ + slack || minZ >= b.maxZ - slack) {
						continue;
					}
					if (move > 0 && b.minX >= maxX - slack) {
						move = Math.min(move, Math.max(0, b.minX - maxX));
					} else if (move < 0 && b.maxX <= minX + slack) {
						move = Math.max(move, Math.min(0, b.maxX - minX));
					}
				} else {
					if (maxX <= b.minX + slack || minX >= b.maxX - slack) {
						continue;
					}
					if (move > 0 && b.minZ >= maxZ - slack) {
						move = Math.min(move, Math.max(0, b.minZ - maxZ));
					} else if (move < 0 && b.maxZ <= minZ + slack) {
						move = Math.max(move, Math.min(0, b.maxZ - minZ));
					}
				}
			}
		}
		return move;
	}

	private static boolean overlaps(List<Box> mine, List<Box> theirs, double dx, double dz) {
		final double inset = 0.1;
		for (Box a : mine) {
			for (Box b : theirs) {
				if (a.minX + dx + inset < b.maxX && a.maxX + dx - inset > b.minX && a.minZ + dz + inset < b.maxZ && a.maxZ + dz - inset > b.minZ
						&& a.minY < b.maxY && a.maxY > b.minY) {
					return true;
				}
			}
		}
		return false;
	}

	/** Who stands on the vehicle, and where in the world they were when it last looked: they are carried along. */
	private final Map<Entity, Vec3d> aboard = new java.util.WeakHashMap<>();
	/** Where on the vehicle (along, across) each of them last had a footing. */
	private final Map<Entity, double[]> footing = new java.util.WeakHashMap<>();
	private double carriedX;
	private double carriedY;
	private double carriedZ;
	private float carriedYaw;
	private boolean carriedKnown;
	/** How far below a surface feet may be and still step up onto it. */
	private static final double DECK_STEP = 0.5;

	/**
	 * The bonnet, the boot and a lorry's body lie outside the hitbox, where nothing would stop a creature walking
	 * through them. Whoever is over the outline at the height of its surface stands on it: on a roof, a bonnet, or
	 * the floor of a load bed between its sides, and is carried along as the vehicle moves. Whoever is inside it is
	 * eased back to where they last stood on it, or else out by the shortest way. The server moves creatures, and
	 * each client its own player.
	 */
	private void keepClear() {
		World world = getWorld();
		double yaw = Math.toRadians(getYaw());
		double fx = -Math.sin(yaw);
		double fz = Math.cos(yaw);
		double reach = Math.max(outlineNose(), -outlineTail()) + 1.0;
		Box zone = new Box(getX() - reach, getY(), getZ() - reach, getX() + reach, getY() + this.spec.outlineTop + 2.0, getZ() + reach);
		float turned = this.carriedKnown ? MathHelper.wrapDegrees(getYaw() - this.carriedYaw) : 0f;
		double cos = Math.cos(Math.toRadians(turned));
		double sin = Math.sin(Math.toRadians(turned));
		double fromX = this.carriedX;
		double fromY = this.carriedY;
		double fromZ = this.carriedZ;
		// Not after a teleport
		boolean carries = this.carriedKnown && squaredDistanceTo(fromX, fromY, fromZ) < 64;
		this.carriedX = getX();
		this.carriedY = getY();
		this.carriedZ = getZ();
		this.carriedYaw = getYaw();
		this.carriedKnown = true;
		Map<Entity, Vec3d> before = this.aboard.isEmpty() ? Map.of() : new HashMap<>(this.aboard);
		this.aboard.clear();
		for (Entity entity : world.getOtherEntities(this, zone, e -> (e instanceof LivingEntity || e instanceof ItemEntity) && e.isAlive() && !e.isSpectator() && !e.noClip && !e.hasVehicle())) {
			double r = entity.getWidth() / 2;
			if (entity instanceof PlayerEntity player && !player.isMainPlayer()) {
				// A player is moved by their own client. Here it is only noted that they ride, with room for the
				// distance by which the two sides differ about a moving vehicle
				double along = (entity.getX() - getX()) * fx + (entity.getZ() - getZ()) * fz;
				double across = (entity.getX() - getX()) * fz - (entity.getZ() - getZ()) * fx;
				if (!world.isClient && entity.getY() > getY() + 0.6 && along < outlineNose() + 2 && along > outlineTail() - 2
						&& Math.abs(across) < sliceAt(along)[2] + 1) {
					this.aboard.put(entity, entity.getPos());
					if (player instanceof ServerPlayerEntity rider && rider.networkHandler != null) {
						((dev.golfgti.mixin.FloatingAccessor) rider.networkHandler).golfgti$setFloatingTicks(0);
					}
				}
				continue;
			}
			if (world.isClient && !(entity instanceof PlayerEntity)) {
				continue;
			}
			Vec3d was = before.get(entity);
			if (was != null && carries) {
				double rx = was.x - fromX;
				double rz = was.z - fromZ;
				Vec3d carry = new Vec3d(getX() + rx * cos - rz * sin - was.x, getY() - fromY, getZ() + rz * cos + rx * sin - was.z);
				if (carry.lengthSquared() > 1.0e-8) {
					entity.move(MovementType.SELF, carry);
				}
				if (turned != 0f) {
					entity.setYaw(entity.getYaw() + turned);
					if (entity instanceof LivingEntity living) {
						living.setHeadYaw(living.getHeadYaw() + turned);
						living.setBodyYaw(living.bodyYaw + turned);
					}
				}
			}
			double dx = entity.getX() - getX();
			double dz = entity.getZ() - getZ();
			// The hitbox itself stops whoever walks into the cabin, and bears whoever stands on top of it
			if (Math.abs(dx) < this.spec.width / 2 + r && Math.abs(dz) < this.spec.width / 2 + r) {
				if (Math.abs(entity.getY() - getBoundingBox().maxY) < 0.15) {
					this.aboard.put(entity, entity.getPos());
				}
				continue;
			}
			double along = dx * fx + dz * fz;
			double across = dx * fz - dz * fx;
			double ahead = outlineNose() + r - along;
			double behind = along - outlineTail() + r;
			if (ahead <= 0 || behind <= 0) {
				continue;
			}
			double[] slice = sliceAt(along);
			double beside = slice[2] + r - Math.abs(across);
			if (beside <= 0) {
				continue;
			}
			double feet = entity.getY() - getY();
			boolean over = ahead >= r && behind >= r && beside >= r;
			// Between the sides of a load bed the floor lies lower than they stand
			double deck = slice.length > 4 && Math.abs(across) < slice[2] - 0.3 ? slice[4] : slice[3];
			if (over && feet <= deck + 1.6 && (feet >= deck - DECK_STEP || entity.prevY - fromY >= deck - 0.05 && before.containsKey(entity))) {
				if (feet < deck + 0.02 && entity.getVelocity().y <= 0.05) {
					entity.setPosition(entity.getX(), getY() + deck, entity.getZ());
					entity.setVelocity(entity.getVelocity().multiply(1, 0, 1));
					entity.setOnGround(true);
					entity.fallDistance = 0f;
				}
				this.aboard.put(entity, entity.getPos());
				this.footing.put(entity, new double[] {along, across});
				continue;
			}
			if (feet >= slice[3] - 0.2 || entity.getY() + entity.getHeight() <= getY() + 0.25) {
				continue;
			}
			double[] foot = was != null ? this.footing.get(entity) : null;
			Vec3d out;
			if (foot != null) {
				// Against the side of the bed or the back of the cab from on board: back to where there was footing
				double da = foot[0] - along;
				double dc = foot[1] - across;
				double far = Math.max(1.0e-4, Math.sqrt(da * da + dc * dc));
				double step = Math.min(0.3, far) / far;
				out = new Vec3d((fx * da + fz * dc) * step, 0, (fz * da - fx * dc) * step);
				entity.move(MovementType.SELF, out);
				this.aboard.put(entity, entity.getPos());
				continue;
			}
			this.footing.remove(entity);
			double step = Math.min(0.2, Math.min(beside, Math.min(ahead, behind)));
			if (beside <= ahead && beside <= behind) {
				double side = across < 0 ? -step : step;
				out = new Vec3d(fz * side, 0, -fx * side);
			} else {
				double way = ahead <= behind ? step : -step;
				out = new Vec3d(fx * way, 0, fz * way);
			}
			entity.move(MovementType.SELF, out);
		}
	}

	/**
	 * Where a line of sight first meets the vehicle's outline, as a share of the way from one point to the other,
	 * or -1 if it passes the vehicle by.
	 */
	public double outlineHit(Vec3d from, Vec3d to) {
		double yaw = Math.toRadians(getYaw());
		double fx = -Math.sin(yaw);
		double fz = Math.cos(yaw);
		double[] start = {(from.x - getX()) * fz - (from.z - getZ()) * fx, from.y - getY(), (from.x - getX()) * fx + (from.z - getZ()) * fz};
		double[] end = {(to.x - getX()) * fz - (to.z - getZ()) * fx, to.y - getY(), (to.x - getX()) * fx + (to.z - getZ()) * fz};
		double best = -1;
		for (double[] slice : outline()) {
			double[] low = {-slice[2], 0.15, slice[0]};
			double[] high = {slice[2], slice[3], slice[1]};
			double enter = 0;
			double leave = 1;
			for (int axis = 0; axis < 3 && enter <= leave; axis++) {
				double run = end[axis] - start[axis];
				if (Math.abs(run) < 1.0e-9) {
					if (start[axis] < low[axis] || start[axis] > high[axis]) {
						leave = -1;
					}
					continue;
				}
				double a = (low[axis] - start[axis]) / run;
				double b = (high[axis] - start[axis]) / run;
				enter = Math.max(enter, Math.min(a, b));
				leave = Math.min(leave, Math.max(a, b));
			}
			if (enter <= leave && (best < 0 || enter < best)) {
				best = enter;
			}
		}
		return best;
	}

	@Override
	public float getStepHeight() {
		return isUpset() ? 0.3f : 1.0f;
	}

	@Override
	protected MoveEffect getMoveEffect() {
		return MoveEffect.EVENTS;
	}

	// ------------------------------------------------------------------ server

	private boolean atStop = true;

	/** A bus lets its air off as it comes to rest, with its doors opening, and again as it sets off and they shut. */
	private void busTick() {
		if (!this.spec.passengerDoors) {
			return;
		}
		boolean still = Math.abs(this.speed) < 0.6f;
		if (still != this.atStop) {
			this.atStop = still;
			playSound(GolfGti.AIR_BRAKE, 1.0f, still ? 1.0f : 1.3f);
		}
	}

	private void serverTick() {
		if (this.age % 20 == 1) {
			boolean may = getWorld().getGameRules().getBoolean(GameRules.DO_MOB_GRIEFING)
					&& !(getControllingPassenger() instanceof PlayerEntity driver && !driver.canModifyBlocks());
			this.dataTracker.set(MAY_SMASH, may);
		}
		// Empty seats have no belt done up, so whoever gets in next starts unbelted. Checked here rather than on getting
		// in, as occupants saved with the car climb back in after its belts have been read
		int worn = this.dataTracker.get(BELTS) & (1 << getPassengerList().size()) - 1;
		if (worn != this.dataTracker.get(BELTS)) {
			this.dataTracker.set(BELTS, worn);
		}
		int engine = getEngineState();
		if (engine == ENGINE_CRANKING && --this.crankTicks <= 0) {
			// A damaged engine may need several attempts
			float health = getEngineHealth();
			boolean fires = getFuel() > 0 && getFluidHeight(FluidTags.WATER) < 0.9 && health > 0.05f && this.random.nextFloat() < 0.35f + health * 1.3f;
			this.dataTracker.set(ENGINE, fires ? ENGINE_RUNNING : ENGINE_OFF);
			if (fires && getControllingPassenger() == null) {
				this.rpm = (float) this.spec.rpm(1400);
			}
		} else if (engine == ENGINE_RUNNING) {
			double kw = torqueAt(this.rpm) * this.throttle * this.rpm / 9549.0;
			float fuel = getFuel() - (float) ((0.00028 * this.spec.fuelIdle + kw * 0.000105 * this.spec.fuelPower) / 20);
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
		tickHitParts();
		tickWear(absSpeed);
		tickDamage();
		this.machinery.serverTick();

		if (absSpeed > 3f) {
			runOver(absSpeed);
		}
		tickTiming();
		if (this.age % 2 == 0) {
			updateGlow();
		}
		if (this.damageTaken > 0) {
			this.damageTaken -= 0.25f;
		}
	}

	private static String lapTime(long ticks) {
		long hundredths = ticks * 5;
		return String.format(java.util.Locale.ROOT, "%d:%02d.%02d", hundredths / 6000, hundredths / 100 % 60, hundredths % 100);
	}

	/**
	 * Lap timing. Crossing a timing line starts a lap and ends the one before it; sector blocks on the way give split
	 * times. A lap only counts with a driver at the wheel, and, where the track has sector blocks, with one crossed.
	 */
	private void tickTiming() {
		World world = getWorld();
		BlockState under = world.getBlockState(BlockPos.ofFloored(getX(), getY() - 0.3, getZ()));
		Block on = under.isOf(GolfGti.TIMING_LINE) ? GolfGti.TIMING_LINE : under.isOf(GolfGti.TIMING_SECTOR) ? GolfGti.TIMING_SECTOR : null;
		Block was = this.timedOn;
		this.timedOn = on;
		if (!(getControllingPassenger() instanceof ServerPlayerEntity driver)) {
			this.lapStart = -1;
			return;
		}
		if (on == null || on == was || isUpset()) {
			return;
		}
		long now = world.getTime();
		if (on == GolfGti.TIMING_SECTOR) {
			if (this.lapStart >= 0) {
				this.sectors++;
				driver.sendMessage(Text.translatable("golfgti.msg.sector", this.sectors, lapTime(now - this.sectorStart), lapTime(now - this.lapStart)), true);
				this.sectorStart = now;
			}
			return;
		}
		long lap = now - this.lapStart;
		// Rolling back and forth over the line is not a lap
		if (this.lapStart >= 0 && lap >= 100) {
			this.laps++;
			boolean best = this.bestLap < 0 || lap < this.bestLap;
			if (best) {
				this.bestLap = lap;
			}
			driver.sendMessage(Text.translatable(best ? "golfgti.msg.lap_best" : "golfgti.msg.lap", this.laps, lapTime(lap), lapTime(this.bestLap))
					.formatted(best ? Formatting.GREEN : Formatting.WHITE), false);
			playSound(GolfGti.SWITCH, 0.9f, best ? 1.6f : 1.2f);
		} else if (this.lapStart < 0) {
			driver.sendMessage(Text.translatable("golfgti.msg.lap_start"), true);
		} else {
			return;
		}
		this.lapStart = now;
		this.sectorStart = now;
		this.sectors = 0;
	}

	private void runOver(float absSpeed) {
		double yaw = Math.toRadians(getYaw());
		double dir = Math.signum(this.speed);
		double fx = -Math.sin(yaw) * dir;
		double fz = Math.cos(yaw) * dir;
		double ahead = (dir >= 0 ? this.spec.nose : -this.spec.tail) - 1.06;
		Box zone = getBoundingBox().expand(0.1, 0, 0.1).offset(fx * ahead, 0, fz * ahead);
		DamageSource source = new DamageSource(
				getWorld().getRegistryManager().get(RegistryKeys.DAMAGE_TYPE).entryOf(GolfGti.RUN_OVER), this, getControllingPassenger());
		for (Entity entity : getWorld().getOtherEntities(this, zone, e -> e instanceof LivingEntity && e.isAlive() && !e.isSpectator() && !isConnectedThroughVehicle(e) && !this.aboard.containsKey(e))) {
			if (entity.damage(source, (absSpeed - 2f) * 0.7f)) {
				entity.addVelocity(fx * absSpeed * 0.05, 0.25 + absSpeed * 0.01, fz * absSpeed * 0.05);
				entity.velocityModified = true;
				// A body dents the panel it lands on, the bigger the worse
				float blow = Math.min(absSpeed * 0.3f * Math.min(1.5f, entity.getWidth()), 9f);
				applyImpact((float) -dir * blow, (this.random.nextFloat() - 0.5f) * blow * 0.4f, 0, 0, false);
			}
		}
	}

	// ------------------------------------------------------------------ crash damage

	/** Effect kinds of {@link CrashFxPayload}. */
	public static final int FX_METAL = 1;
	public static final int FX_GLASS = 2;
	public static final int FX_SPARKS = 4;
	public static final int FX_BLAST = 8;

	/** A crash reported by the driver's client. The claim is bounded by what the server saw the car doing. */
	public void applyDriverImpact(CarImpactPayload impact) {
		if (this.impactGuard > 0) {
			return;
		}
		this.impactGuard = 2;
		float limit = this.recentSpeed * 1.2f + 5f;
		float forward = Float.isFinite(impact.forward()) ? MathHelper.clamp(impact.forward(), -limit, limit) : 0;
		float lateral = Float.isFinite(impact.lateral()) ? MathHelper.clamp(impact.lateral(), -limit, limit) : 0;
		float vertical = Float.isFinite(impact.vertical()) ? MathHelper.clamp(impact.vertical(), 0f, 3.9f) : 0;
		// The roof can only be hit by a car the server knows to be off its wheels
		float roof = Float.isFinite(impact.roof()) && inverted() > 0.1f ? MathHelper.clamp(impact.roof(), 0f, 0.5f) : 0;
		applyImpact(forward, lateral, vertical, roof, true);
	}

	private static int brokenBy(float[] zones) {
		float nose = Math.max(zones[Z_FRONT_L], zones[Z_FRONT_R]);
		float tail = Math.max(zones[Z_REAR_L], zones[Z_REAR_R]);
		float roof = zones[Z_ROOF];
		return (zones[Z_FRONT_L] > 0.3f ? P_HEAD_L : 0) | (zones[Z_FRONT_R] > 0.3f ? P_HEAD_R : 0)
				| (zones[Z_REAR_L] > 0.3f ? P_TAIL_L : 0) | (zones[Z_REAR_R] > 0.3f ? P_TAIL_R : 0)
				| (nose > 0.55f || roof > 0.25f ? P_WINDSCREEN : 0) | (tail > 0.55f || roof > 0.25f ? P_REAR_GLASS : 0)
				| (zones[Z_SIDE_L] > 0.4f || roof > 0.25f ? P_GLASS_L : 0) | (zones[Z_SIDE_R] > 0.4f || roof > 0.25f ? P_GLASS_R : 0)
				| (nose > 0.5f ? P_RADIATOR : 0) | (tail > 0.7f ? P_FUEL_LEAK : 0);
	}

	/** A motorcycle goes down: its riders carry on at the speed it had, over the front and a little to the side, and are hurt by the landing. */
	private void throwRiders(float forward, float lateral, float severity) {
		double yaw = Math.toRadians(getYaw());
		double fx = -Math.sin(yaw);
		double fz = Math.cos(yaw);
		// forward is the change of speed along the bike: negative when it stops dead against something ahead
		double ahead = forward < 0 ? 1 : -1;
		double side = lateral < 0 ? 1 : -1;
		for (Entity rider : List.copyOf(getPassengerList())) {
			rider.stopRiding();
			double carried = severity * 0.05 * (0.8 + this.random.nextDouble() * 0.4);
			double vx = ahead * fx * Math.abs(forward) * 0.05 + side * fz * Math.abs(lateral) * 0.05;
			double vz = ahead * fz * Math.abs(forward) * 0.05 - side * fx * Math.abs(lateral) * 0.05;
			rider.setVelocity(vx + fx * ahead * carried * 0.2, 0.22 + severity * 0.01, vz + fz * ahead * carried * 0.2);
			rider.velocityModified = true;
			rider.fallDistance = 0f;
			rider.damage(getDamageSources().flyIntoWall(), Math.max(0f, (severity - BIKE_FALL) * 0.6f + 2f));
		}
		this.dataTracker.set(BELTS, 0);
	}

	/**
	 * Applies the change of velocity (m/s, in the car's frame: forward and to the left) that a collision forced on
	 * the car, the downward speed of a landing on its wheels (blocks per tick) and the crush of a landing on its
	 * roof. Soft hits, such as a mob or a blast, are not solid: they bend metal but tear nothing off.
	 */
	private void applyImpact(float forward, float lateral, float vertical, float roof, boolean solid) {
		if (getWorld().isClient || isRemoved()) {
			return;
		}
		float severity = MathHelper.sqrt(forward * forward + lateral * lateral);
		if (this.spec.bike && severity >= BIKE_FALL) {
			throwRiders(forward, lateral, severity);
		}
		float[] zones = zones();
		int parts = getParts();
		int loose = getLoose();
		float health = getEngineHealth();
		float hurt = 0;
		float contactF = 0;
		float contactL = 0;
		boolean ignites = false;
		int fuseTicks = 0;

		if (severity >= MIN_IMPACT) {
			// Crush grows a little faster than speed: about a quarter at 30 km/h, half at 50, total near 85
			float crush = (float) Math.pow(Math.min(1.5f, (severity - 2f) / (21f * this.spec.tough * Tuning.armour(this.spec, getMods()))), 1.25);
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
			// Past a total write-off of one end, the rest of the shell starts to fold as well
			float spill = Math.max(0f, crush - 0.9f) * 0.5f;
			for (int i = 0; i < ZONES; i++) {
				zones[i] = Math.min(1f, zones[i] + added[i] + spill);
			}
			float nose = Math.max(zones[Z_FRONT_L], zones[Z_FRONT_R]);
			float tail = Math.max(zones[Z_REAR_L], zones[Z_REAR_R]);
			for (int wheel = 0; wheel < 4; wheel++) {
				if (added[wheel] > 0.4f && this.random.nextFloat() < 0.4f) {
					parts |= P_TYRE << wheel;
				}
				if (solid && added[wheel] > 0.6f && this.random.nextFloat() < 0.45f) {
					parts |= P_WHEEL << wheel;
				}
			}
			if (solid) {
				// Things work loose first: catches and hinges give before the panel itself goes
				if (front > 0.5f && nose > 0.3f) {
					loose |= (this.random.nextFloat() < 0.7f ? L_BONNET : 0) | (this.random.nextFloat() < 0.6f ? L_BUMPER_F : 0);
				}
				if (rear > 0.5f && tail > 0.3f) {
					loose |= (this.random.nextFloat() < 0.6f ? L_HATCH : 0) | (this.random.nextFloat() < 0.6f ? L_BUMPER_R : 0);
					loose |= (loose & L_EXHAUST_HANGING) != 0 ? L_EXHAUST_LOST : this.random.nextFloat() < 0.6f ? L_EXHAUST_HANGING : 0;
				}
				if (left > 0.4f && zones[Z_SIDE_L] > 0.2f) {
					loose |= L_MIRROR_L | (zones[Z_SIDE_L] > 0.35f ? L_DOOR_L : 0);
					loose |= zones[Z_SIDE_L] > 0.35f && this.random.nextFloat() < 0.6f ? L_DOOR_RL & looseBitsOf(rearDoors()) : 0;
					addScrape(SCRAPE_LEFT, (int) (crush * 160f));
				}
				if (right > 0.4f && zones[Z_SIDE_R] > 0.2f) {
					loose |= L_MIRROR_R | (zones[Z_SIDE_R] > 0.35f ? L_DOOR_R : 0);
					loose |= zones[Z_SIDE_R] > 0.35f && this.random.nextFloat() < 0.6f ? L_DOOR_RR & looseBitsOf(rearDoors()) : 0;
					addScrape(SCRAPE_RIGHT, (int) (crush * 160f));
				}
				// What is hit hard enough comes off
				if (front > 0.5f && nose > 0.6f && this.random.nextFloat() < 0.75f) {
					parts |= P_BUMPER_F;
				}
				if (front > 0.5f && nose > 0.75f && this.random.nextFloat() < 0.65f) {
					parts |= P_BONNET;
				}
				if (rear > 0.5f && tail > 0.6f && this.random.nextFloat() < 0.75f) {
					parts |= P_BUMPER_R;
				}
				if (rear > 0.5f && tail > 0.8f && this.random.nextFloat() < 0.5f) {
					parts |= P_HATCH;
				}
				if (zones[Z_SIDE_L] > 0.7f && (left > 0.5f || spill > 0.1f) && this.random.nextFloat() < 0.5f) {
					parts |= P_DOOR_L;
				}
				if (zones[Z_SIDE_R] > 0.7f && (right > 0.5f || spill > 0.1f) && this.random.nextFloat() < 0.5f) {
					parts |= P_DOOR_R;
				}
				if (zones[Z_SIDE_L] > 0.7f && (left > 0.5f || spill > 0.1f) && this.random.nextFloat() < 0.4f) {
					parts |= P_DOOR_RL & rearDoors();
				}
				if (zones[Z_SIDE_R] > 0.7f && (right > 0.5f || spill > 0.1f) && this.random.nextFloat() < 0.4f) {
					parts |= P_DOOR_RR & rearDoors();
				}
				if (severity > 30f && this.random.nextFloat() < 0.4f) {
					parts |= P_FUEL_LEAK;
				}
			}
			// The engine sits right behind the front bumper
			health -= crush * (front * 0.55f + rear * 0.05f + (left + right) * 0.1f);
			if (solid) {
				hurt = Math.max(0f, severity - 9f) * 0.7f * (1f + 0.3f * (left + right));
				// Hot engine, torn wiring, spilt fuel: the harder the hit, the likelier a fire
				float chance = (severity - 18f) / 28f * (0.4f + 0.6f * front) + ((parts & P_FUEL_LEAK) != 0 ? 0.25f : 0f);
				if (severity > 18f && getFuel() > 0.5f && this.random.nextFloat() < chance) {
					ignites = true;
					fuseTicks = severity > 36f && this.random.nextFloat() < 0.4f ? 30 : 160 + this.random.nextInt(300);
				}
			}
			playSound(GolfGti.CRASH, MathHelper.clamp(severity / 20f, 0.4f, 1.6f), 0.9f + this.random.nextFloat() * 0.2f);
		}

		if (vertical >= MIN_LANDING) {
			float slam = Math.min(1f, (vertical - MIN_LANDING) / 0.8f);
			for (int wheel = 0; wheel < 4; wheel++) {
				zones[wheel] = Math.min(1f, zones[wheel] + 0.04f + 0.1f * slam);
				if (this.random.nextFloat() < 0.35f * slam) {
					parts |= P_TYRE << wheel;
				}
				if (this.random.nextFloat() < 0.2f * slam * slam) {
					parts |= P_WHEEL << wheel;
				}
			}
			health -= 0.1f * slam;
			if (slam > 0.3f) {
				// The exhaust is the lowest thing under the car
				loose |= (loose & L_EXHAUST_HANGING) != 0 && slam > 0.6f ? L_EXHAUST_LOST : L_EXHAUST_HANGING;
			}
			hurt = Math.max(hurt, (vertical - 1f) * 8f);
			playSound(GolfGti.CRASH, 0.4f + 0.5f * slam, 0.7f);
		}

		if (roof > 0f) {
			// Landing on the roof flattens the cabin and shakes everything loose
			zones[Z_ROOF] = Math.min(1f, zones[Z_ROOF] + roof);
			for (int i = 0; i < Z_ROOF; i++) {
				zones[i] = Math.min(1f, zones[i] + roof * 0.2f);
			}
			health -= roof * 0.1f;
			addScrape(SCRAPE_ROOF, (int) (roof * 200f));
			if (roof > 0.08f) {
				int[] catches = {L_BONNET, L_DOOR_L, L_DOOR_R, L_HATCH, L_MIRROR_L, L_MIRROR_R};
				loose |= catches[this.random.nextInt(catches.length)] | catches[this.random.nextInt(catches.length)];
			}
			hurt = Math.max(hurt, roof * 16f - 1f);
			if (roof > 0.12f && this.random.nextFloat() < 0.4f) {
				int[] shaken = {P_BONNET, P_DOOR_L, P_DOOR_R, P_HATCH, P_BUMPER_F, P_BUMPER_R};
				parts |= shaken[this.random.nextInt(shaken.length)];
			}
			if (this.random.nextFloat() < roof * 0.6f) {
				parts |= P_FUEL_LEAK;
			}
			playSound(GolfGti.CRASH, 0.5f + roof * 1.4f, 0.6f + this.random.nextFloat() * 0.2f);
		}

		parts |= brokenBy(zones);
		if (ignites) {
			parts |= P_FIRE;
		}
		// A hit that is hard enough takes a whole section of the shell with it
		int torn = 0;
		if (solid && this.spec.tears && !this.vandal && severity >= MIN_IMPACT) {
			float[] before = zones();
			float resist = tearResist();
			boolean weakNose = Math.max(before[Z_FRONT_L], before[Z_FRONT_R]) >= 0.95f;
			boolean weakTail = Math.max(before[Z_REAR_L], before[Z_REAR_R]) >= 0.95f;
			// Head-on at about 100 km/h, or at half that into a nose that is already a write-off
			if (contactF > 0.75f && (severity > 27f * resist || weakNose && severity > 15f * resist)) {
				torn |= P_FRONT_CLIP;
			}
			if (contactF < -0.75f && (severity > 27f * resist || weakTail && severity > 15f * resist)) {
				torn |= P_REAR_CLIP;
			}
			// Broadside into something that does not give, the shell breaks its back behind the doors
			if (Math.abs(contactL) > 0.75f && severity > 19f * resist) {
				torn |= P_REAR_CLIP;
			}
			// Beyond 160 km/h nothing holds together
			if (severity > 44f * resist) {
				torn |= P_SHELL;
			}
		}
		// A roof that is already flat is peeled off by the next blow
		if (solid && this.spec.tears && roof > 0f && zones[Z_ROOF] >= 1f && (roof > 0.3f || this.random.nextFloat() < 0.4f)) {
			torn |= P_ROOF;
		}
		if (this.spec.bike) {
			// A motorcycle has no doors, glass or bonnet to lose: only lamps, tyres, wheels and the like
			parts &= ~(P_DOOR_L | P_DOOR_R | P_DOOR_RL | P_DOOR_RR | P_BONNET | P_HATCH | P_WINDSCREEN | P_REAR_GLASS | P_GLASS_L | P_GLASS_R | P_BUMPER_F | P_BUMPER_R);
			loose &= ~(L_DOOR_L | L_DOOR_R | L_DOOR_RL | L_DOOR_RR | L_BONNET | L_HATCH | L_BUMPER_F | L_BUMPER_R);
		}
		int broke = parts & ~getParts();
		if ((broke & P_FIRE) != 0) {
			this.fireAge = 0;
			this.fuse = fuseTicks;
		}
		if ((broke & P_RADIATOR) != 0) {
			playSound(SoundEvents.BLOCK_FIRE_EXTINGUISH, 0.7f, 1.3f);
		}
		if ((broke & (P_TYRES | P_WHEELS)) != 0) {
			playSound(GolfGti.BURST, 0.9f, 0.9f + this.random.nextFloat() * 0.2f);
		}
		if ((broke & P_GLASS) != 0) {
			playSound(SoundEvents.BLOCK_GLASS_BREAK, 0.9f, 0.9f + this.random.nextFloat() * 0.2f);
		}
		setZones(zones);
		this.dataTracker.set(PARTS, parts);
		this.dataTracker.set(ENGINE_HEALTH, MathHelper.clamp(health, 0f, 1f));
		if ((loose & L_EXHAUST_LOST) != 0) {
			loose &= ~L_EXHAUST_HANGING;
		}
		loose &= ~looseBitsOf(parts);
		int shedNow = loose & ~getLoose() & (L_MIRROR_L | L_MIRROR_R | L_EXHAUST_LOST);
		this.dataTracker.set(LOOSE, loose);

		// The wreckage carries on in the direction the car was going; if the car was struck instead, by another
		// vehicle or a blast, it goes the way the blow went
		double yaw = Math.toRadians(getYaw());
		double fx = -Math.sin(yaw);
		double fz = Math.cos(yaw);
		double way = solid ? -0.5 : 0.5;
		Vec3d thrown = new Vec3d((fx * forward + fz * lateral) / 20 * way, 0, (fz * forward - fx * lateral) / 20 * way);
		float force = MathHelper.clamp(Math.max(severity / 30f, roof * 3f), 0.3f, 1.6f);
		spawnDebris(broke, thrown, force, getChar());
		shed(shedNow, thrown, force);
		for (int section : new int[] {P_FRONT_CLIP, P_REAR_CLIP, P_ROOF}) {
			if ((torn & section) != 0) {
				tearShell(section, thrown, force);
			}
		}
		if (solid && (severity >= MIN_IMPACT || roof > 0f)) {
			Vec3d at = roof > 0f && severity < MIN_IMPACT ? getPos().add(0, 0.3, 0) : toWorld(contactL * 0.9 * this.spec.halfWidth, 0.8, contactF * 0.9 * (contactF > 0 ? this.spec.nose : -this.spec.tail));
			int kinds = FX_METAL | FX_SPARKS | ((broke & P_GLASS) != 0 ? FX_GLASS : 0);
			sendFx(at, thrown, Math.max(severity, roof * 40f), kinds);
		}
		if (hurt > 0.5f) {
			List<Entity> riders = List.copyOf(getPassengerList());
			int belts = this.dataTracker.get(BELTS);
			for (int seat = 0; seat < riders.size(); seat++) {
				Entity passenger = riders.get(seat);
				boolean belted = (belts >> seat & 1) != 0;
				passenger.damage(getDamageSources().flyIntoWall(), belted ? hurt * 0.35f : hurt);
				// Without a belt, a heavy crash or a roll throws the occupant out through the glass
				if (!belted && solid && (severity > 21f || roof > 0.2f) && this.random.nextFloat() < 0.7f) {
					passenger.stopRiding();
					passenger.requestTeleport(getX(), getY() + 1.3, getZ());
					passenger.setVelocity(thrown.x * 1.6, 0.35, thrown.z * 1.6);
					passenger.velocityModified = true;
					passenger.damage(getDamageSources().flyIntoWall(), 4f);
				}
			}
		}
		if (severity >= MIN_IMPACT && solid && !this.vandal) {
			shuntOtherCars(forward, lateral, contactF, contactL);
		}
	}

	private void sendFx(Vec3d at, Vec3d thrown, float severity, int kinds) {
		CrashFxPayload fx = new CrashFxPayload(at.x, at.y, at.z, (float) thrown.x, (float) thrown.y, (float) thrown.z, severity, kinds, getColor());
		for (ServerPlayerEntity player : PlayerLookup.tracking(this)) {
			ServerPlayNetworking.send(player, fx);
		}
	}

	/**
	 * Which way a piece that leaves the car at a place is pushed clear of it: away from the middle, less so the nearer
	 * the middle it was, and never against the way it is thrown.
	 */
	private Vec3d outwards(Vec3d at, Vec3d thrown) {
		Vec3d out = at.subtract(getPos()).multiply(1, 0, 1);
		double length = out.length();
		if (length < 1.0e-2) {
			return Vec3d.ZERO;
		}
		out = out.multiply(Math.min(1.0, length) / length);
		double speed = thrown.horizontalLength();
		if (speed > 1.0e-3) {
			double against = (out.x * thrown.x + out.z * thrown.z) / speed;
			if (against < 0) {
				out = out.subtract(thrown.x / speed * against, 0, thrown.z / speed * against);
			}
		}
		return out;
	}

	private void throwDebris(int kind, double lx, double ly, double lz, Vec3d thrown, float force, float charred) {
		DebrisEntity debris = new DebrisEntity(GolfGti.DEBRIS, getWorld());
		debris.setup(kind, getColor(), charred, this.spec);
		debris.setOrigin(getUuid().hashCode(), getFittedMods());
		Vec3d at = toWorld(lx, ly + 0.2, lz);
		Vec3d out = outwards(at, thrown);
		double push = (0.2 + this.random.nextFloat() * 0.5) * force;
		// No two pieces leave at the same speed or quite the same way
		Vec3d flung = thrown.rotateY((this.random.nextFloat() - 0.5f) * 0.9f).multiply(0.5 + this.random.nextFloat() * 0.7);
		debris.refreshPositionAndAngles(at.x, at.y, at.z, getYaw() + (this.random.nextFloat() - 0.5f) * 40f, 0f);
		debris.setVelocity(flung.x + out.x * push, (0.25 + this.random.nextFloat() * 0.35) * force, flung.z + out.z * push);
		getWorld().spawnEntity(debris);
	}

	/** Turns newly lost panels and wheels into wreckage that flies off on its own. */
	private void spawnDebris(int lost, Vec3d thrown, float force, float charred) {
		if ((lost & (P_PANELS | P_WHEELS | P_DOOR_RL | P_DOOR_RR)) == 0) {
			return;
		}
		if ((lost & P_DOOR_RL) != 0) {
			throwDebris(DebrisEntity.DOOR_RL, this.spec.halfWidth, 0.9, this.spec.rearDoor, thrown, force, charred);
		}
		if ((lost & P_DOOR_RR) != 0) {
			throwDebris(DebrisEntity.DOOR_RR, -this.spec.halfWidth, 0.9, this.spec.rearDoor, thrown, force, charred);
		}
		int[] bits = {P_BONNET, P_BUMPER_F, P_BUMPER_R, P_DOOR_L, P_DOOR_R, P_HATCH, P_WHEEL, P_WHEEL << 1, P_WHEEL << 2, P_WHEEL << 3};
		int[] kinds = {DebrisEntity.BONNET, DebrisEntity.BUMPER_FRONT, DebrisEntity.BUMPER_REAR, DebrisEntity.DOOR_L, DebrisEntity.DOOR_R,
				DebrisEntity.HATCH, DebrisEntity.WHEEL, DebrisEntity.WHEEL, DebrisEntity.WHEEL, DebrisEntity.WHEEL};
		double door = this.spec.seats[0][2] + 0.3;
		double[][] from = {{0, 1.15, this.spec.nose - 0.75}, {0, 0.6, this.spec.nose - 0.06}, {0, 0.6, this.spec.tail + 0.07},
				{this.spec.halfWidth, 0.9, door}, {-this.spec.halfWidth, 0.9, door}, {0, 1.2, this.spec.tail + 0.27},
				{this.spec.track, this.spec.wheelRadius, this.spec.frontAxle}, {-this.spec.track, this.spec.wheelRadius, this.spec.frontAxle}, {this.spec.track, this.spec.wheelRadius, this.spec.rearAxle}, {-this.spec.track, this.spec.wheelRadius, this.spec.rearAxle}};
		for (int i = 0; i < bits.length; i++) {
			if ((lost & bits[i]) != 0) {
				throwDebris(kinds[i], from[i][0], from[i][1], from[i][2], thrown, force, charred);
			}
		}
	}

	/** The small parts that drop off: mirrors and the exhaust. */
	private void shed(int lostLoose, Vec3d thrown, float force) {
		if ((lostLoose & L_MIRROR_L) != 0) {
			throwDebris(DebrisEntity.MIRROR_L, this.spec.halfWidth + 0.05, 1.15, this.spec.seats[0][2] + 0.9, thrown, force, getChar());
		}
		if ((lostLoose & L_MIRROR_R) != 0) {
			throwDebris(DebrisEntity.MIRROR_R, -this.spec.halfWidth - 0.05, 1.15, this.spec.seats[0][2] + 0.9, thrown, force, getChar());
		}
		if ((lostLoose & L_EXHAUST_LOST) != 0) {
			throwDebris(DebrisEntity.EXHAUST, this.spec.exhaust[0], this.spec.exhaust[1], this.spec.exhaust[2] + 0.5, thrown, force * 0.5f, getChar());
		}
	}

	/** A car that was hit takes the opposite blow, and rolls away if nobody is holding it. */
	private void shuntOtherCars(float forward, float lateral, float contactF, float contactL) {
		double yaw = Math.toRadians(getYaw());
		double fx = -Math.sin(yaw);
		double fz = Math.cos(yaw);
		double dvx = -(fx * forward + fz * lateral) * 0.8;
		double dvz = -(fz * forward - fx * lateral) * 0.8;
		Vec3d at = toWorld(contactL * 1.1 * this.spec.halfWidth, 0.8, contactF * 1.02 * (contactF > 0 ? this.spec.nose : -this.spec.tail));
		Box reach = new Box(at.x - 0.9, at.y - 0.8, at.z - 0.9, at.x + 0.9, at.y + 0.8, at.z + 0.9);
		// Whatever part of another vehicle was struck, however far that is from the square round its cabin
		for (Entity entity : getWorld().getOtherEntities(this, reach.expand(9.0), e -> e instanceof GolfEntity)) {
			GolfEntity other = (GolfEntity) entity;
			if (!other.getBoundingBox().intersects(reach) && other.outlineBoxes().stream().noneMatch(reach::intersects)) {
				continue;
			}
			double otherYaw = Math.toRadians(other.getYaw());
			double ox = -Math.sin(otherYaw);
			double oz = Math.cos(otherYaw);
			other.applyImpact((float) (dvx * ox + dvz * oz), (float) (dvx * oz - dvz * ox), 0, 0, false);
			if (other.getControllingPassenger() == null) {
				other.addVelocity(dvx / 20 * 0.6, 0, dvz / 20 * 0.6);
			}
		}
	}

	/** Sets the car alight. With fuel on board the tank goes up once the fire has burnt for {@code fuseTicks}. */
	private void ignite(int fuseTicks) {
		if (getWorld().isClient || isBroken(P_FIRE) || isTouchingWater()) {
			return;
		}
		this.dataTracker.set(PARTS, getParts() | P_FIRE);
		this.fireAge = 0;
		this.fuse = fuseTicks;
	}

	private void putOutFire() {
		this.dataTracker.set(PARTS, getParts() & ~P_FIRE);
		this.fuse = -1;
		playSound(SoundEvents.BLOCK_FIRE_EXTINGUISH, 0.9f, 1.0f);
	}

	private void syncCoarse(TrackedData<Float> key, float value) {
		float shown = this.dataTracker.get(key);
		if (Math.abs(shown - value) >= 0.01f || shown != value && (value <= 0f || value >= 1f)) {
			this.dataTracker.set(key, value);
		}
	}

	/** Slow things: coolant temperature, tyre wear, dirt, scraped paint, and loose parts working their way off. */
	private void tickWear(float absSpeed) {
		World world = getWorld();
		if (isEngineRunning()) {
			float load = this.throttle * this.rpm / 7000f;
			// Without coolant the temperature runs away; with it the thermostat holds it near the middle
			this.tempExact += isBroken(P_RADIATOR) ? 0.0007f + load * 0.0016f : (0.5f + load * 0.14f - this.tempExact) * 0.004f;
		} else {
			this.tempExact -= this.tempExact * 0.0015f;
		}
		if (isTouchingWater()) {
			this.tempExact -= 0.01f;
		}
		this.tempExact = MathHelper.clamp(this.tempExact, 0f, 1.3f);
		syncCoarse(TEMP, Math.min(1f, this.tempExact));

		boolean ground = isOnGround();
		boolean sliding = ground && (hasDriveFlag(D_SKID) || hasDriveFlag(D_WHEELSPIN)) && !isOverturned();
		this.tyreWearExact = Math.min(1f, this.tyreWearExact + absSpeed * 2.0e-7f + (sliding ? 0.0005f : 0f));
		syncCoarse(TYRE_WEAR, this.tyreWearExact);
		if (hasDriveFlag(D_BRAKE)) {
			this.padWearExact = Math.min(1f, this.padWearExact + absSpeed * 2.5e-6f);
			syncCoarse(PAD_WEAR, this.padWearExact);
		}
		if (sliding && this.tyreWearExact >= 1f && this.random.nextFloat() < 0.01f) {
			// Down to the canvas: one of them lets go
			int tyre = P_TYRE << this.random.nextInt(4);
			if (!isBroken(tyre)) {
				this.dataTracker.set(PARTS, getParts() | tyre);
				playSound(GolfGti.BURST, 0.9f, 0.9f + this.random.nextFloat() * 0.2f);
			}
		}

		boolean rain = world.hasRain(getBlockPos().up(2));
		Surface under = ground ? surfaceUnder() : Surface.ROAD;
		if (under.loose && under != Surface.SNOW && absSpeed > 2f) {
			this.dirtExact += absSpeed * (rain ? 2.4e-5f : 8.0e-6f);
		}
		if (rain) {
			this.dirtExact -= 0.0008f;
		}
		if (isTouchingWater()) {
			this.dirtExact -= 0.02f;
		}
		this.dirtExact = MathHelper.clamp(this.dirtExact, 0f, 1f);
		syncCoarse(DIRT, this.dirtExact);

		double slide = Math.hypot(getX() - this.prevX, getZ() - this.prevZ) * 20;
		if (ground && slide > 1 && Math.abs(this.roll) > 50f) {
			// Sliding along on its roof or a side takes the paint off, and the mirror with it
			boolean onRoof = Math.abs(this.roll) > 135f;
			boolean leftDown = this.roll < 0f;
			addScrape(onRoof ? SCRAPE_ROOF : leftDown ? SCRAPE_LEFT : SCRAPE_RIGHT, 4);
			int mirror = onRoof ? 0 : leftDown ? L_MIRROR_L : L_MIRROR_R;
			if (mirror != 0 && !isLoose(mirror)) {
				this.dataTracker.set(LOOSE, getLoose() | mirror);
				shed(mirror, Vec3d.ZERO, 0.4f);
			}
		}

		int loose = getLoose();
		if (loose != 0 && absSpeed > 8f && ground) {
			Vec3d behind = new Vec3d(getX() - this.prevX, 0, getZ() - this.prevZ).multiply(0.5);
			if ((loose & L_BONNET) != 0 && absSpeed > 24f && this.random.nextFloat() < 0.02f) {
				// The wind gets under a bonnet that has lost its catch
				tearOff(P_BONNET, behind, 1.0f);
			} else if ((loose & L_BUMPER_F) != 0 && this.random.nextFloat() < 0.004f) {
				tearOff(P_BUMPER_F, behind, 0.4f);
			} else if ((loose & L_BUMPER_R) != 0 && this.random.nextFloat() < 0.004f) {
				tearOff(P_BUMPER_R, behind, 0.4f);
			} else if ((loose & L_EXHAUST_HANGING) != 0 && this.random.nextFloat() < 0.004f) {
				this.dataTracker.set(LOOSE, loose & ~L_EXHAUST_HANGING | L_EXHAUST_LOST);
				shed(L_EXHAUST_LOST, behind, 0.4f);
			}
		}
	}

	/** A panel that was hanging loose finally comes away. */
	private void tearOff(int panel, Vec3d thrown, float force) {
		if (isBroken(panel)) {
			return;
		}
		this.dataTracker.set(PARTS, getParts() | panel);
		this.dataTracker.set(LOOSE, getLoose() & ~looseBitsOf(panel));
		spawnDebris(panel, thrown, force, getChar());
		playSound(GolfGti.CRASH, 0.5f, 1.3f);
	}

	/**
	 * Tears a whole section off the shell: the front clip, everything behind the doors, or the roof. It takes with it
	 * what is bolted to it, and what the car cannot do without: the engine at one end, the fuel tank at the other.
	 */
	/** How much harder than a car's the shell is to tear: heavy steel (see {@link VehicleSpec#tough}) parts only under far harder blows. */
	/** Whether the front wheels are carried off with the front clip: not if the axle lies behind where the shell parts. */
	public boolean frontWheelsGo() {
		return this.spec.frontAxle > this.spec.cutFront;
	}

	public boolean rearWheelsGo() {
		return this.spec.rearAxle < this.spec.cutRear;
	}

	private int withFront() {
		return frontWheelsGo() ? P_WITH_FRONT : P_WITH_FRONT & ~(P_WHEEL | P_WHEEL << 1);
	}

	private int withRear() {
		return rearWheelsGo() ? P_WITH_REAR : P_WITH_REAR & ~(P_WHEEL << 2 | P_WHEEL << 3);
	}

	private float tearResist() {
		return (float) Math.pow(Math.max(1.0, this.spec.tough), 0.9);
	}

	private void tearShell(int section, Vec3d thrown, float force) {
		if (!this.spec.tears || !(getWorld() instanceof ServerWorld world) || (this.dataTracker.get(PARTS) & section) != 0) {
			return;
		}
		int parts = this.dataTracker.get(PARTS);
		int loose = getLoose();
		int record = parts | (isLoose(L_EXHAUST_LOST) ? DebrisEntity.NO_EXHAUST : 0);
		long crush = this.dataTracker.get(DAMAGE);
		int kind;
		double along;
		double height;
		if (section == P_FRONT_CLIP) {
			kind = DebrisEntity.FRONT_CLIP;
			along = (this.spec.cutFront + this.spec.nose) / 2;
			height = 0.25;
			parts |= P_FRONT_CLIP | withFront();
			loose &= ~(L_BONNET | L_BUMPER_F);
			this.dataTracker.set(ENGINE_HEALTH, 0f);
			this.dataTracker.set(ENGINE, ENGINE_OFF);
			if (getFuel() > 0.5f) {
				// The fuel line is pulled apart
				parts |= P_FUEL_LEAK;
			}
		} else if (section == P_REAR_CLIP) {
			kind = DebrisEntity.REAR_CLIP;
			along = (this.spec.cutRear + this.spec.tail) / 2;
			height = 0.25;
			parts = (parts | P_REAR_CLIP | withRear()) & ~P_FUEL_LEAK;
			loose = loose & ~(L_HATCH | L_BUMPER_R | L_EXHAUST_HANGING) | L_EXHAUST_LOST;
			// The tank goes with it
			this.dataTracker.set(FUEL, 0f);
		} else {
			kind = DebrisEntity.ROOF;
			along = (this.spec.cutFront + this.spec.cutRear) / 2;
			height = this.spec.cutRoof;
			parts |= P_ROOF | P_WINDSCREEN | P_GLASS_L | P_GLASS_R;
			float[] zones = zones();
			zones[Z_ROOF] = 0f;
			setZones(zones);
		}
		this.dataTracker.set(PARTS, parts);
		this.dataTracker.set(LOOSE, loose);

		Vec3d at = toWorld(0, height, along);
		Vec3d out = outwards(at, thrown);
		DebrisEntity debris = new DebrisEntity(GolfGti.DEBRIS, world);
		debris.setup(kind, getColor(), getChar(), this.spec);
		debris.setOrigin(getUuid().hashCode(), getFittedMods());
		debris.setShell(record, crush);
		debris.refreshPositionAndAngles(at.x, at.y, at.z, getYaw(), 0f);
		Vec3d flung = thrown.rotateY((this.random.nextFloat() - 0.5f) * 0.5f).multiply(0.6 + this.random.nextFloat() * 0.4);
		debris.setVelocity(flung.x + out.x * 0.3 * force, (section == P_ROOF ? 0.42 : 0.2) * force, flung.z + out.z * 0.3 * force);
		world.spawnEntity(debris);

		if (section == P_REAR_CLIP) {
			// Whoever sat in the back goes with it, and so does the luggage
			List<Entity> riders = List.copyOf(getPassengerList());
			for (int seat = riders.size() - 1; seat >= 0; seat--) {
				if (this.spec.seats[Math.min(seat, this.spec.seats.length - 1)][2] < this.spec.cutRear) {
					Entity passenger = riders.get(seat);
					passenger.stopRiding();
					passenger.requestTeleport(at.x, at.y + 0.8, at.z);
					passenger.damage(getDamageSources().flyIntoWall(), 4f);
				}
			}
			ItemScatterer.spawn(world, BlockPos.ofFloored(at), this.trunk);
			this.trunk.clear();
		}
		playSound(GolfGti.CRASH, 1.3f, 0.5f + this.random.nextFloat() * 0.15f);
		sendFx(at.add(0, 0.6, 0), thrown, 40f, FX_METAL | FX_SPARKS | (section == P_ROOF ? FX_GLASS : 0));
	}

	/** Seats that are still there to be sat in. */
	private int seatCount() {
		if (!isBroken(P_REAR_CLIP)) {
			return this.spec.seats.length;
		}
		int count = 0;
		for (double[] seat : this.spec.seats) {
			if (seat[2] >= this.spec.cutRear) {
				count++;
			}
		}
		return count;
	}

	/** An iron block replaces one missing section of the shell with everything that belongs on it. */
	private void refit() {
		int parts = this.dataTracker.get(PARTS);
		float[] zones = zones();
		if ((parts & P_FRONT_CLIP) != 0) {
			parts &= ~(P_FRONT_CLIP | withFront() | P_TYRE | P_TYRE << 1 | P_FUEL_LEAK);
			zones[Z_FRONT_L] = zones[Z_FRONT_R] = 0f;
			this.dataTracker.set(ENGINE_HEALTH, Math.max(getEngineHealth(), 0.6f));
		} else if ((parts & P_REAR_CLIP) != 0) {
			parts &= ~(P_REAR_CLIP | withRear() | P_TYRE << 2 | P_TYRE << 3);
			zones[Z_REAR_L] = zones[Z_REAR_R] = 0f;
			this.dataTracker.set(LOOSE, getLoose() & ~(L_EXHAUST_LOST | L_EXHAUST_HANGING));
		} else {
			parts &= ~(P_ROOF | P_WINDSCREEN | P_GLASS_L | P_GLASS_R);
			zones[Z_ROOF] = 0f;
		}
		setZones(zones);
		this.dataTracker.set(PARTS, parts);
	}

	/** Where something stands relative to the car: forward and to the left, as a direction. */
	private float[] bearing(Vec3d from) {
		double yaw = Math.toRadians(getYaw());
		double fx = -Math.sin(yaw);
		double fz = Math.cos(yaw);
		double dx = from.x - getX();
		double dz = from.z - getZ();
		double forward = dx * fx + dz * fz;
		double left = dx * fz - dz * fx;
		double length = Math.max(1.0e-3, Math.sqrt(forward * forward + left * left));
		return new float[] {(float) (forward / length), (float) (left / length), (float) forward, (float) left};
	}

	/** A blow from outside, such as a mob's or a hammer's: it dents the side it lands on. */
	private void batter(Vec3d from, float severity) {
		float[] dir = bearing(from);
		this.vandal = true;
		applyImpact(-dir[0] * severity, -dir[1] * severity, 0, 0, true);
		this.vandal = false;
	}

	private void breakGlass(int pane, Vec3d from) {
		this.dataTracker.set(PARTS, this.dataTracker.get(PARTS) | pane);
		playSound(SoundEvents.BLOCK_GLASS_BREAK, 0.9f, 0.9f + this.random.nextFloat() * 0.2f);
		Vec3d at = getPos().add(from.subtract(getPos()).multiply(0.4)).add(0, 1.0, 0);
		sendFx(at, Vec3d.ZERO, 8f, FX_GLASS);
	}

	/**
	 * A pickaxe, axe, shovel, hoe or mace taken to the car. Lamps and glass on the side the blows land go first; after
	 * that each blow dents the metal, and a panel that has been beaten far enough comes away.
	 */
	private void smash(PlayerEntity player, ItemStack tool) {
		float[] dir = bearing(player.getPos());
		boolean front = dir[2] > this.spec.nose * 0.55;
		boolean rear = dir[2] < this.spec.tail * 0.55;
		boolean left = dir[1] > 0;
		boolean above = player.getY() > getY() + 1.2;
		tool.damage(1, player, EquipmentSlot.MAINHAND);
		int[] fragile = above ? new int[] {P_WINDSCREEN, P_REAR_GLASS}
				: front ? new int[] {left ? P_HEAD_L : P_HEAD_R, left ? P_HEAD_R : P_HEAD_L, P_WINDSCREEN}
				: rear ? new int[] {left ? P_TAIL_L : P_TAIL_R, left ? P_TAIL_R : P_TAIL_L, P_REAR_GLASS}
				: new int[] {left ? P_GLASS_L : P_GLASS_R};
		for (int pane : fragile) {
			if (!isBroken(pane)) {
				breakGlass(pane, player.getPos());
				return;
			}
		}
		if (above) {
			this.vandal = true;
			applyImpact(0, 0, 0, 0.12f, true);
			this.vandal = false;
			return;
		}
		batter(player.getPos(), 7.5f);
		Vec3d away = getPos().subtract(player.getPos()).multiply(1, 0, 1);
		Vec3d thrown = away.lengthSquared() < 1.0e-4 ? Vec3d.ZERO : away.normalize().multiply(-0.12);
		if (front && Math.max(getZoneDamage(Z_FRONT_L), getZoneDamage(Z_FRONT_R)) > 0.8f) {
			tearOff(isBroken(P_BUMPER_F) ? P_BONNET : P_BUMPER_F, thrown, 0.5f);
		} else if (rear && Math.max(getZoneDamage(Z_REAR_L), getZoneDamage(Z_REAR_R)) > 0.8f) {
			tearOff(isBroken(P_BUMPER_R) ? P_HATCH : P_BUMPER_R, thrown, 0.5f);
		} else if (!front && !rear) {
			int mirror = left ? L_MIRROR_L : L_MIRROR_R;
			if (!isLoose(mirror) && !isBroken(left ? P_DOOR_L : P_DOOR_R)) {
				this.dataTracker.set(LOOSE, getLoose() | mirror);
				shed(mirror, thrown, 0.5f);
			}
			if (getZoneDamage(left ? Z_SIDE_L : Z_SIDE_R) > 0.8f) {
				// The front door first, then the one behind it
				int door = left ? P_DOOR_L : P_DOOR_R;
				tearOff(isBroken(door) && rearDoors() != 0 ? (left ? P_DOOR_RL : P_DOOR_RR) : door, thrown, 0.5f);
			}
		}
	}

	/** A sword or shears let the air out of the nearest tyre. */
	private void slash(PlayerEntity player, ItemStack blade) {
		float[] dir = bearing(player.getPos());
		int wheel = (dir[2] > 0 ? 0 : 2) + (dir[1] > 0 ? 0 : 1);
		if (this.spec.tracked || isTyreFlat(wheel) || isWheelLost(wheel)) {
			playSound(SoundEvents.ENTITY_IRON_GOLEM_DAMAGE, 0.5f, 1.6f);
			return;
		}
		blade.damage(1, player, EquipmentSlot.MAINHAND);
		this.dataTracker.set(PARTS, this.dataTracker.get(PARTS) | P_TYRE << wheel);
		playSound(GolfGti.BURST, 0.8f, 1.1f + this.random.nextFloat() * 0.2f);
	}

	/** Lightning burns out the electrics, scorches the paint and sets light to whatever fuel there is. */
	@Override
	public void onStruckByLightning(ServerWorld world, LightningEntity lightning) {
		this.dataTracker.set(LIGHTS, LIGHTS_OFF);
		this.dataTracker.set(RADIO_TRACK, "");
		this.dataTracker.set(ENGINE, ENGINE_OFF);
		this.dataTracker.set(ENGINE_HEALTH, Math.min(getEngineHealth(), 0.5f));
		this.dataTracker.set(CHAR, Math.min(1f, getChar() + 0.2f));
		this.dataTracker.set(PARTS, this.dataTracker.get(PARTS) | P_HEAD_L | P_HEAD_R | P_TAIL_L | P_TAIL_R);
		if (getFuel() > 0.5f) {
			ignite(40 + this.random.nextInt(120));
		}
	}

	/** The bits of its back doors, on a vehicle that has them. */
	private int rearDoors() {
		return Double.isNaN(this.spec.rearDoor) ? 0 : P_DOOR_RL | P_DOOR_RR;
	}

	/** The loose flags that stop meaning anything once the given panels are gone. */
	private static int looseBitsOf(int parts) {
		return ((parts & P_DOOR_RL) != 0 ? L_DOOR_RL : 0) | ((parts & P_DOOR_RR) != 0 ? L_DOOR_RR : 0) | ((parts & P_BONNET) != 0 ? L_BONNET : 0) | ((parts & P_BUMPER_F) != 0 ? L_BUMPER_F : 0) | ((parts & P_BUMPER_R) != 0 ? L_BUMPER_R : 0)
				| ((parts & P_DOOR_L) != 0 ? L_DOOR_L : 0) | ((parts & P_DOOR_R) != 0 ? L_DOOR_R : 0) | ((parts & P_HATCH) != 0 ? L_HATCH : 0);
	}

	private void tickDamage() {
		if (isOverturned() && isEngineRunning()) {
			// Upside down the engine starves of oil and fuel
			this.dataTracker.set(ENGINE, ENGINE_OFF);
		}
		int parts = getParts();
		if (parts == 0 && getEngineHealth() >= 1f) {
			return;
		}
		float health = getEngineHealth();
		boolean running = isEngineRunning();
		if (running && this.tempExact > 0.92f && health > 0f) {
			// Boiling: the longer it is driven like this, the sooner the engine seizes
			health = Math.max(0f, health - 0.0005f - (this.tempExact - 0.92f) * 0.004f);
			this.dataTracker.set(ENGINE_HEALTH, health);
			if (health <= 0f && this.random.nextFloat() < 0.3f) {
				ignite(200 + this.random.nextInt(300));
			}
		}
		if (running && health <= 0.05f) {
			this.dataTracker.set(ENGINE, ENGINE_OFF);
			playSound(SoundEvents.BLOCK_FIRE_EXTINGUISH, 0.8f, 0.6f);
		}
		if ((parts & P_FUEL_LEAK) != 0 && getFuel() > 0f) {
			this.dataTracker.set(FUEL, Math.max(0f, getFuel() - 0.012f));
		}
		if (!isBroken(P_FIRE)) {
			return;
		}
		if (isTouchingWater()) {
			putOutFire();
			return;
		}
		this.fireAge++;
		this.dataTracker.set(ENGINE_HEALTH, 0f);
		if (isEngineRunning()) {
			this.dataTracker.set(ENGINE, ENGINE_OFF);
		}
		// Paint blisters, then the whole shell blackens
		this.dataTracker.set(CHAR, Math.min(1f, getChar() + 1f / 500f));
		if (this.age % 20 == 0) {
			playSound(SoundEvents.BLOCK_FIRE_AMBIENT, 1.2f, 0.8f + this.random.nextFloat() * 0.3f);
			for (Entity passenger : getPassengerList()) {
				passenger.setOnFireFor(4);
			}
			for (Entity near : getWorld().getOtherEntities(this, getBoundingBox().expand(0.6, 0.2, 0.6), e -> e instanceof LivingEntity && !isConnectedThroughVehicle(e))) {
				near.setOnFireFor(3);
			}
		}
		if (this.fuse >= 0 && this.fireAge >= this.fuse) {
			if (getFuel() > 1f) {
				explode();
				return;
			}
			this.fuse = -1;
		}
		if (this.fireAge > 700) {
			// Burnt out
			this.dataTracker.set(PARTS, getParts() & ~P_FIRE);
			this.dataTracker.set(CHAR, 1f);
		}
	}

	/** The fuel tank goes up: a blast, the panels and wheels thrown clear, and a burnt-out shell left behind. */
	private void explode() {
		if (!(getWorld() instanceof ServerWorld world)) {
			return;
		}
		// Occupants are thrown out first so that the blast reaches them
		removeAllPassengers();
		ItemScatterer.spawn(world, this, this.trunk);
		this.trunk.clear();
		float power = 1.5f + Math.min(1.0f, getFuel() / 40f);
		this.exploding = true;
		world.createExplosion(this, getX(), getY() + 0.8, getZ(), power, false, World.ExplosionSourceType.MOB);
		this.exploding = false;

		int before = getParts();
		int parts = before | P_PANELS | rearDoors() | P_GLASS | P_RADIATOR | P_TYRES | P_FIRE;
		for (int wheel = 0; wheel < 4; wheel++) {
			if (this.random.nextFloat() < 0.6f) {
				parts |= P_WHEEL << wheel;
			}
		}
		float[] zones = zones();
		for (int i = 0; i < ZONES; i++) {
			zones[i] = Math.max(zones[i], i == Z_ROOF ? 0.35f : 0.7f + this.random.nextFloat() * 0.3f);
		}
		setZones(zones);
		this.dataTracker.set(PARTS, parts & ~P_FUEL_LEAK);
		this.dataTracker.set(FUEL, 0f);
		this.dataTracker.set(ENGINE_HEALTH, 0f);
		this.dataTracker.set(ENGINE, ENGINE_OFF);
		this.dataTracker.set(LIGHTS, LIGHTS_OFF);
		this.dataTracker.set(RADIO_TRACK, "");
		int gone = L_MIRROR_L | L_MIRROR_R | L_EXHAUST_LOST;
		shed(gone & ~getLoose(), Vec3d.ZERO, 1.6f);
		this.dataTracker.set(LOOSE, gone);
		this.dataTracker.set(CHAR, 1f);
		this.fuse = -1;
		// The shell keeps burning for a while
		this.fireAge = 300;
		spawnDebris(parts & ~before, new Vec3d((this.random.nextFloat() - 0.5f) * 0.3, 0, (this.random.nextFloat() - 0.5f) * 0.3), 1.8f, 1f);
		// The blast opens the shell up: more often than not the roof goes, and as often as not an end with it
		for (int section : new int[] {P_ROOF, P_FRONT_CLIP, P_REAR_CLIP}) {
			if (this.random.nextFloat() < (section == P_ROOF ? 0.8f : 0.5f) / tearResist()) {
				tearShell(section, new Vec3d((this.random.nextFloat() - 0.5f) * 0.4, 0, (this.random.nextFloat() - 0.5f) * 0.4), 1.7f);
			}
		}
		sendFx(getPos().add(0, 0.8, 0), Vec3d.ZERO, 60f, FX_METAL | FX_GLASS | FX_SPARKS | FX_BLAST);
		// With nobody left inside, the server simulates the shell being thrown into the air
		upset((this.random.nextFloat() - 0.5f) * 50f, (this.random.nextFloat() - 0.5f) * 20f, 0.55 + this.random.nextFloat() * 0.25);
	}

	/**
	 * One ingot beats out a quarter of the crush and refits what that brings back within reach: lamps, glass,
	 * tyres, and the panels and wheels of any corner that is no longer badly bent.
	 */
	private void repair() {
		float[] zones = zones();
		for (int i = 0; i < ZONES; i++) {
			zones[i] = Math.max(0f, zones[i] - 0.25f);
		}
		int parts = getParts();
		int keep = brokenBy(zones);
		float nose = Math.max(zones[Z_FRONT_L], zones[Z_FRONT_R]);
		float tail = Math.max(zones[Z_REAR_L], zones[Z_REAR_R]);
		keep |= (nose > 0.4f ? parts & (P_BONNET | P_BUMPER_F) : 0) | (tail > 0.4f ? parts & (P_HATCH | P_BUMPER_R) : 0)
				| (zones[Z_SIDE_L] > 0.4f ? parts & (P_DOOR_L | P_DOOR_RL) : 0) | (zones[Z_SIDE_R] > 0.4f ? parts & (P_DOOR_R | P_DOOR_RR) : 0);
		for (int wheel = 0; wheel < 4; wheel++) {
			if (zones[wheel] > 0.4f) {
				keep |= parts & (P_WHEEL << wheel);
			}
		}
		// Ingots beat out dents; a section that was torn off has to be replaced whole
		keep |= parts & P_SHELL;
		if ((parts & P_FRONT_CLIP) != 0) {
			keep |= parts & withFront();
		}
		if ((parts & P_REAR_CLIP) != 0) {
			keep |= parts & withRear();
		}
		if ((parts & P_ROOF) != 0) {
			keep |= parts & P_WINDSCREEN;
		}
		setZones(zones);
		// Catches, mirrors and the exhaust are refitted along with the corner they belong to
		int loose = getLoose();
		this.dataTracker.set(LOOSE, (nose > 0.4f ? loose & (L_BONNET | L_BUMPER_F) : 0)
				| (tail > 0.4f ? loose & (L_HATCH | L_BUMPER_R | L_EXHAUST_HANGING | L_EXHAUST_LOST) : 0)
				| (zones[Z_SIDE_L] > 0.4f ? loose & (L_DOOR_L | L_DOOR_RL | L_MIRROR_L) : 0) | (zones[Z_SIDE_R] > 0.4f ? loose & (L_DOOR_R | L_DOOR_RR | L_MIRROR_R) : 0));
		int scrapes = this.dataTracker.get(SCRAPES);
		this.dataTracker.set(SCRAPES, Math.max(0, (scrapes & 0xFF) - 64) | Math.max(0, (scrapes >> 8 & 0xFF) - 64) << 8 | Math.max(0, (scrapes >> 16 & 0xFF) - 64) << 16);
		this.tyreWearExact = Math.max(0f, this.tyreWearExact - 0.5f);
		this.dataTracker.set(PARTS, parts & keep);
		if ((parts & P_REAR_CLIP) != 0) {
			this.dataTracker.set(LOOSE, getLoose() | L_EXHAUST_LOST);
		}
		if ((parts & P_FRONT_CLIP) == 0) {
			this.dataTracker.set(ENGINE_HEALTH, Math.min(1f, getEngineHealth() + 0.25f));
		}
		this.dataTracker.set(CHAR, Math.max(0f, getChar() - 0.25f));
		this.fuse = -1;
	}

	/** Keeps invisible light blocks where the headlights land so the road ahead is really lit. */
	private void updateGlow() {
		Set<BlockPos> wanted = new HashSet<>();
		if (getLights() == LIGHTS_LOW && !isRemoved() && !(isBroken(P_HEAD_L) && isBroken(P_HEAD_R)) && !isBroken(P_FRONT_CLIP)) {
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
			discardHitParts();
			if (reason.shouldDestroy()) {
				this.machinery.spillPile();
			}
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
				if (this.spec.bike) {
					return;
				}
				setSwitch(F_WIPERS, !hasSwitch(F_WIPERS));
				playSound(GolfGti.SWITCH, 0.7f, 1.2f);
			}
			case CarActionPayload.HANDBRAKE -> {
				if (isOverturned()) {
					// The handbrake key doubles as "rock the car back onto its wheels"
					this.dataTracker.set(RIGHT_SEQ, this.dataTracker.get(RIGHT_SEQ) + 1);
					return;
				}
				setSwitch(F_HANDBRAKE, !hasSwitch(F_HANDBRAKE));
				playSound(GolfGti.SWITCH, 0.9f, hasSwitch(F_HANDBRAKE) ? 0.55f : 0.8f);
			}
			case CarActionPayload.AUTO_SHIFT -> {
				setSwitch(F_AUTO_SHIFT, !hasSwitch(F_AUTO_SHIFT));
				player.sendMessage(Text.translatable(hasSwitch(F_AUTO_SHIFT) ? "golfgti.msg.auto_on" : "golfgti.msg.auto_off"), true);
			}
			case CarActionPayload.STALL, CarActionPayload.BUMP_START -> handleEngineRequest(action);
			case CarActionPayload.WINDOW -> {
				if (this.spec.bike) {
					return;
				}
				// Everybody winds the window on their own side of the car
				int window = getPassengerList().indexOf(player) % 2 == 0 ? F_WINDOW_L : F_WINDOW_R;
				setSwitch(window, !hasSwitch(window));
				playSound(GolfGti.SWITCH, 0.7f, hasSwitch(window) ? 0.7f : 0.9f);
			}
			case CarActionPayload.TOOL -> {
				if (this.spec.tool != VehicleSpec.TOOL_NONE) {
					setSwitch(F_TOOL, !hasSwitch(F_TOOL));
					playSound(GolfGti.SWITCH, 0.9f, hasSwitch(F_TOOL) ? 0.5f : 0.65f);
					String key = this.spec.tool == VehicleSpec.TOOL_BLADE ? "golfgti.msg.blade_" : "golfgti.msg.tipper_";
					player.sendMessage(Text.translatable(key + (hasSwitch(F_TOOL) ? "on" : "off")), true);
				}
			}
			case CarActionPayload.LOCK -> toggleLockFromInside(player);
			case CarActionPayload.MANUAL_CLUTCH -> {
				setSwitch(F_MANUAL_CLUTCH, !hasSwitch(F_MANUAL_CLUTCH));
				player.sendMessage(Text.translatable(hasSwitch(F_MANUAL_CLUTCH) ? "golfgti.msg.clutch_on" : "golfgti.msg.clutch_off"), true);
			}
			default -> this.machinery.action(action, player);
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
		this.wheelRot += spin / 20f / this.spec.wheelRadius;
		this.machinery.clientTick();

		// Wipers always finish their sweep before parking
		if (hasSwitch(F_WIPERS) || this.wiperPhase > 0) {
			this.wiperPhase += 1f / 22f;
			if (this.wiperPhase >= 1f) {
				this.wiperPhase = hasSwitch(F_WIPERS) ? this.wiperPhase - 1f : 0f;
				this.prevWiperPhase = this.wiperPhase;
			}
		}

		// Locking or unlocking blinks the lamps twice
		int lockedNow = isLocked() ? 1 : 0;
		if (this.lockSeen >= 0 && lockedNow != this.lockSeen) {
			this.lockFlash = 12;
		}
		this.lockSeen = lockedNow;
		if (this.lockFlash > 0) {
			this.lockFlash--;
		}
		boolean signalling = hasSwitch(F_LEFT) || hasSwitch(F_RIGHT) || hasSwitch(F_HAZARD);
		if (signalling && !this.wasSignalling) {
			this.blinkStart = this.age;
		}
		this.wasSignalling = signalling;
		// The relay's tick, heard by everyone near the car and not only by its driver
		boolean lit = signalling && isBlinkLit();
		if (signalling && lit != this.blinkSoundLit) {
			getWorld().playSound(getX(), getY(), getZ(), lit ? GolfGti.BLINKER_ON : GolfGti.BLINKER_OFF, SoundCategory.NEUTRAL, 0.35f, 1.0f, false);
		}
		this.blinkSoundLit = lit;

		// Suspension: squat and dive from acceleration, roll from cornering
		float accel = (this.speed - this.animSpeed) * 20f;
		this.animSpeed = this.speed;
		float lateral = (float) -Math.toRadians(this.yawDelta * 20f) * this.speed;
		// Stiffer springs hold the body flatter
		float stiff = Tuning.bodyRoll(this.spec, getMods());
		this.bodyPitch += (MathHelper.clamp(accel * 0.28f, -2.6f, 2.6f) * stiff - this.bodyPitch) * 0.3f;
		if (this.spec.bike) {
			// A motorcycle leans into the corner until its weight and the centrifugal force line up: tan(angle) = a / g
			float lean = -(float) Math.toDegrees(Math.atan(lateral / 9.81f));
			this.bodyRoll += (MathHelper.clamp(lean, -BIKE_MAX_LEAN, BIKE_MAX_LEAN) - this.bodyRoll) * 0.18f;
		} else {
			this.bodyRoll += (MathHelper.clamp(lateral * 0.42f, -4.5f, 4.5f) * stiff - this.bodyRoll) * 0.3f;
		}

		// Each wheel follows the ground under it; the body rides on the plane through the four of them
		double yaw = Math.toRadians(getYaw());
		double fx = -Math.sin(yaw);
		double fz = Math.cos(yaw);
		boolean ground = isOnGround();
		for (int i = 0; i < 4; i++) {
			double lx = i % 2 == 0 ? this.spec.track : -this.spec.track;
			double lz = i < 2 ? this.spec.frontAxle : this.spec.rearAxle;
			this.wheelGround[i] = groundHeight(getX() + fz * lx + fx * lz, getZ() - fx * lx + fz * lz);
		}
		double front = (this.wheelGround[0] + this.wheelGround[1]) / 2;
		double rear = (this.wheelGround[2] + this.wheelGround[3]) / 2;
		double left = (this.wheelGround[0] + this.wheelGround[2]) / 2;
		double right = (this.wheelGround[1] + this.wheelGround[3]) / 2;
		double targetY = (front + rear) / 2;
		float targetPitch = ground ? (float) Math.toDegrees(Math.atan2(front - rear, this.spec.wheelbase)) : 0f;
		float targetRoll = ground ? (float) Math.toDegrees(Math.atan2(left - right, 2 * this.spec.track)) : 0f;
		this.prevVisualY = this.visualY;
		if (Double.isNaN(this.visualY) || Math.abs(this.visualY - getY()) > 1.6) {
			this.visualY = getY();
			this.prevVisualY = getY();
		} else {
			this.visualY += (MathHelper.clamp(targetY, getY() - 0.8, getY() + 0.3) - this.visualY) * 0.4;
		}
		this.terrainPitch += (MathHelper.clamp(targetPitch, -30f, 30f) - this.terrainPitch) * 0.35f;
		this.prevTerrainRoll = this.terrainRoll;
		this.terrainRoll += (MathHelper.clamp(targetRoll, -22f, 22f) - this.terrainRoll) * 0.35f;

		// Springs: the body dips when the car lands, and each wheel takes up what the plane cannot
		this.prevHeave = this.heave;
		if (ground && !this.wasOnGround && this.lastVy < -0.15f) {
			this.heaveVel += Math.max(-0.14f, this.lastVy * 0.3f);
		}
		this.wasOnGround = ground;
		this.lastVy = (float) (getY() - this.prevY);
		this.heaveVel = (this.heaveVel - this.heave * 0.3f) * 0.72f;
		this.heave = MathHelper.clamp(this.heave + this.heaveVel, -0.15f, 0.07f);
		for (int i = 0; i < 4; i++) {
			this.prevWheelTravel[i] = this.wheelTravel[i];
			double plane = targetY + (i < 2 ? 0.5 : -0.5) * (front - rear) + (i % 2 == 0 ? 0.5 : -0.5) * (left - right);
			float target = ground ? (float) MathHelper.clamp(this.wheelGround[i] - plane, -0.16, 0.16) : -0.12f;
			this.wheelTravel[i] += (target - this.wheelTravel[i]) * 0.5f;
			this.wheelContact[i] = ground && this.wheelGround[i] > getY() - 0.6;
		}

		// Loose panels flap: the wind lifts the bonnet, cornering and braking swing the doors, bumps lift the tailgate
		float airflow = Math.max(0f, this.speed);
		flap(0, isLoose(L_BONNET) && !isBroken(P_BONNET), Math.min(72f, 3f + airflow * 2.6f));
		flap(1, isLoose(L_DOOR_L) && !isBroken(P_DOOR_L), MathHelper.clamp(9f - lateral * 5f - accel * 2.5f - airflow * 0.5f, 3f, 62f));
		flap(2, isLoose(L_DOOR_R) && !isBroken(P_DOOR_R), MathHelper.clamp(9f + lateral * 5f - accel * 2.5f - airflow * 0.5f, 3f, 62f));
		flap(3, isLoose(L_HATCH) && !isBroken(P_HATCH), MathHelper.clamp(6f + Math.abs(accel) * 3f + airflow * 0.3f, 3f, 45f));
		flap(4, isLoose(L_DOOR_RL) && !isBroken(P_DOOR_RL), MathHelper.clamp(8f - lateral * 5f - accel * 2.5f - airflow * 0.5f, 3f, 58f));
		flap(5, isLoose(L_DOOR_RR) && !isBroken(P_DOOR_RR), MathHelper.clamp(8f + lateral * 5f - accel * 2.5f - airflow * 0.5f, 3f, 58f));

		spawnEffects(fx, fz);
		tunedEffects(fx, fz);
	}

	/** What a tuned car adds as the driver lifts off: the blow-off valve sneezes, an open exhaust crackles and spits flame. */
	private void tunedEffects(double fx, double fz) {
		long mods = getMods();
		World world = getWorld();
		boolean lifted = this.lastThrottle > 0.6f && this.throttle < 0.35f && isEngineRunning();
		if (getControllingPassenger() == null) {
			// Nobody is simulating the engine here: follow the boost from what the server relays
			this.boost += (float) ((Tuning.boostTarget(mods, this.rpm, this.throttle) - this.boost) * 0.2);
		}
		if (lifted && Tuning.Slot.TURBO.of(mods) != 0 && this.boostPeak > 0.45f) {
			world.playSound(getX(), getY() + 0.8, getZ(), GolfGti.TURBO_BLOWOFF, SoundCategory.NEUTRAL, 0.5f + 0.4f * this.boostPeak, Tuning.Slot.TURBO.of(mods) == 2 ? 0.85f : 1.05f, false);
			this.boostPeak = 0f;
		}
		this.boostPeak = Math.max(this.boostPeak * 0.9f, this.boost);
		if (lifted && this.spec.antiLag && this.rpm > 3800f) {
			// Anti-lag: the turbo flutters as the throttle shuts, and the exhaust crackles through the overrun
			world.playSound(getX(), getY() + 0.8, getZ(), GolfGti.TURBO_BLOWOFF, SoundCategory.NEUTRAL, 0.85f, 1.2f, false);
			this.popTicks = 14 + this.random.nextInt(14);
		}
		if (lifted && Tuning.Slot.EXHAUST.of(mods) == 3 && this.rpm > 3800f) {
			this.popTicks = 6 + this.random.nextInt(10);
		}
		if (this.popTicks > 0 && (--this.popTicks % 3 == 0 || this.random.nextInt(4) == 0) && isEngineRunning() && !isLoose(L_EXHAUST_LOST)) {
			Vec3d p = toWorld(this.spec.exhaust[0], this.spec.exhaust[1] + 0.03, this.spec.exhaust[2] - 0.08);
			world.playSound(p.x, p.y, p.z, GolfGti.EXHAUST_POP, SoundCategory.NEUTRAL, 0.55f + this.random.nextFloat() * 0.3f, 0.85f + this.random.nextFloat() * 0.4f, false);
			for (int i = 0; i < 3; i++) {
				world.addParticle(ParticleTypes.SMALL_FLAME, p.x, p.y, p.z, -fx * (0.05 + this.random.nextFloat() * 0.08) + getVelocity().x,
						0.005, -fz * (0.05 + this.random.nextFloat() * 0.08) + getVelocity().z);
			}
		}
		this.lastThrottle = this.throttle;
	}

	private void flap(int panel, boolean loose, float target) {
		this.prevFlap[panel] = this.flap[panel];
		if (!loose) {
			this.flap[panel] = 0f;
			this.flapVel[panel] = 0f;
			return;
		}
		float shake = (float) this.random.nextGaussian() * Math.min(3f, Math.abs(this.speed) * 0.12f);
		this.flapVel[panel] = (this.flapVel[panel] + (target - this.flap[panel]) * 0.25f + shake) * 0.8f;
		float angle = this.flap[panel] + this.flapVel[panel];
		if (angle < 0f || angle > 75f) {
			// It bangs against its frame or its stop
			this.flapVel[panel] *= -0.3f;
		}
		this.flap[panel] = MathHelper.clamp(angle, 0f, 75f);
	}

	private double groundHeight(double x, double z) {
		Vec3d from = new Vec3d(x, getY() + 1.1, z);
		Vec3d to = new Vec3d(x, getY() - 1.3, z);
		BlockHitResult hit = getWorld().raycast(new RaycastContext(from, to, RaycastContext.ShapeType.COLLIDER, RaycastContext.FluidHandling.NONE, this));
		return hit.getType() == HitResult.Type.MISS ? getY() - (isOnGround() ? 1.0 : 0.0) : hit.getPos().y;
	}

	/** Where the front of the engine is: the nose, unless something is carried ahead of it. */
	private double bonnetZ() {
		return Math.min(this.spec.nose, this.spec.frontAxle + 0.93);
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
				Vec3d p = toWorld(this.spec.exhaust[0], this.spec.exhaust[1], this.spec.exhaust[2]);
				double back = -(0.04 + this.throttle * 0.08) + this.speed / 40.0;
				world.addParticle(GolfGti.EXHAUST, p.x, p.y, p.z,
						fx * back + this.random.nextGaussian() * 0.01, 0.01 + this.random.nextFloat() * 0.02, fz * back + this.random.nextGaussian() * 0.01);
			}
		}
		float health = getEngineHealth();
		if (isBroken(P_FIRE)) {
			// The fire starts under the bonnet and takes the whole car as it burns
			float charred = getChar();
			double reach = 0.5 + 3.9 * Math.min(1f, charred * 1.6f);
			int flames = 2 + (int) (charred * 7f);
			for (int i = 0; i < flames; i++) {
				Vec3d p = toWorld((this.random.nextFloat() - 0.5f) * 1.6, 0.8 + this.random.nextFloat() * 0.7, bonnetZ() - 0.36 - this.random.nextFloat() * reach);
				world.addParticle(this.random.nextInt(4) == 0 ? ParticleTypes.SMALL_FLAME : ParticleTypes.FLAME, p.x, p.y, p.z,
						this.random.nextGaussian() * 0.01, 0.04 + this.random.nextFloat() * 0.07, this.random.nextGaussian() * 0.01);
			}
			if (this.random.nextInt(6) == 0) {
				Vec3d p = toWorld((this.random.nextFloat() - 0.5f) * 1.2, 1.2, bonnetZ() - 0.76 - this.random.nextFloat() * reach);
				world.addParticle(ParticleTypes.LAVA, p.x, p.y, p.z, 0, 0, 0);
			}
			Vec3d p = toWorld((this.random.nextFloat() - 0.5f) * 0.8, 1.5, bonnetZ() - 0.76 - this.random.nextFloat() * reach);
			world.addParticle(ParticleTypes.LARGE_SMOKE, p.x, p.y, p.z, 0, 0.08, 0);
			if (this.age % 3 == 0) {
				// A column of black smoke that can be seen from far away
				world.addParticle(ParticleTypes.CAMPFIRE_SIGNAL_SMOKE, true, p.x, p.y + 0.4, p.z, 0, 0.07, 0);
			}
		} else if (health < 0.45f && this.random.nextFloat() < (0.5f - health) * 1.4f) {
			// Oil smoke seeping out around the bonnet
			Vec3d p = toWorld((this.random.nextBoolean() ? 0.55 : -0.55) + this.random.nextGaussian() * 0.1, 1.1, bonnetZ() - 1.06 + this.random.nextFloat() * 0.8);
			world.addParticle(health < 0.15f ? ParticleTypes.LARGE_SMOKE : ParticleTypes.SMOKE, p.x, p.y, p.z, 0, 0.03, 0);
		}
		if (isUpset() && isOnGround() && hasDriveFlag(D_SKID)) {
			clientScrape.accept(this);
		}
		if (isBroken(P_RADIATOR) && engine == ENGINE_RUNNING && health > 0f && this.random.nextFloat() < 0.6f) {
			Vec3d p = toWorld((this.random.nextFloat() - 0.5f) * 0.9, 0.95, bonnetZ() - 0.36);
			world.addParticle(GolfGti.TIRE_SMOKE, p.x, p.y, p.z, this.random.nextGaussian() * 0.01, 0.05 + this.random.nextFloat() * 0.03, this.random.nextGaussian() * 0.01);
		}
		if (isBroken(P_FUEL_LEAK) && getFuel() > 0f && this.age % 3 == 0) {
			Vec3d p = toWorld(-0.5 + this.random.nextGaussian() * 0.05, 0.3, this.spec.tail + 0.47);
			world.addParticle(ParticleTypes.FALLING_HONEY, p.x, p.y, p.z, 0, 0, 0);
		}
		boolean spin = hasDriveFlag(D_WHEELSPIN);
		boolean sliding = spin || hasDriveFlag(D_SKID);
		float absSpeed = Math.abs(this.speed);
		if (isOnGround() && !isUpset()) {
			Surface surface = surfaceUnder();
			this.surface = surface;
			BlockState below = world.getBlockState(getVelocityAffectingPos());
			// Wheelspin is at the driven front wheels, a slide shows at the rear
			int first = spin ? 0 : 2;
			if (sliding && !surface.loose) {
				for (int wheel = first; wheel < first + 2; wheel++) {
					if (isWheelLost(wheel)) {
						continue;
					}
					Vec3d p = toWorld(wheel % 2 == 0 ? this.spec.track : -this.spec.track, 0.08, (wheel < 2 ? this.spec.frontAxle : this.spec.rearAxle) - 0.2);
					world.addParticle(GolfGti.TIRE_SMOKE, p.x, p.y, p.z,
							this.random.nextGaussian() * 0.03, 0.03 + this.random.nextFloat() * 0.03, this.random.nextGaussian() * 0.03);
					if (surface == Surface.ROAD) {
						clientSkid.mark(this, wheel, p.x, this.wheelGround[wheel] + 0.02, p.z);
					}
				}
			}
			if (surface.loose && (sliding || absSpeed > 4f) && !below.isAir()) {
				// Loose ground is thrown up behind the wheels, and the tyres roar on it
				int count = sliding ? 4 : 1 + (int) (absSpeed / 12f);
				for (int i = 0; i < count; i++) {
					Vec3d p = toWorld(this.random.nextBoolean() ? this.spec.track : -this.spec.track, 0.1, (first == 0 ? this.spec.frontAxle : this.spec.rearAxle) - 0.35);
					world.addParticle(new BlockStateParticleEffect(ParticleTypes.BLOCK, below), p.x, p.y, p.z,
							-fx * this.speed * 0.02 + this.random.nextGaussian() * 0.05, 0.1 + this.random.nextFloat() * 0.15, -fz * this.speed * 0.02 + this.random.nextGaussian() * 0.05);
					if (surface == Surface.SNOW) {
						world.addParticle(ParticleTypes.SNOWFLAKE, p.x, p.y + 0.1, p.z, this.random.nextGaussian() * 0.04, 0.05 + this.random.nextFloat() * 0.05, this.random.nextGaussian() * 0.04);
					} else if (this.random.nextInt(3) == 0) {
						world.addParticle(ParticleTypes.DUST_PLUME, p.x, p.y + 0.1, p.z, this.random.nextGaussian() * 0.02, 0.04, this.random.nextGaussian() * 0.02);
					}
				}
			}
			if (absSpeed > 7f && world.hasRain(getBlockPos().up(2))) {
				// Spray off a wet road
				for (int side = -1; side <= 1; side += 2) {
					Vec3d p = toWorld(side * this.spec.track, 0.12, this.spec.rearAxle - 0.4);
					world.addParticle(ParticleTypes.SPLASH, p.x, p.y, p.z, 0, 0, 0);
					if (this.random.nextInt(3) == 0) {
						world.addParticle(GolfGti.TIRE_SMOKE, p.x, p.y + 0.1, p.z, -fx * 0.05, 0.03, -fz * 0.05);
					}
				}
			}
			if ((isLoose(L_BUMPER_F) && !isBroken(P_BUMPER_F) || isLoose(L_BUMPER_R) && !isBroken(P_BUMPER_R) || isLoose(L_EXHAUST_HANGING)) && absSpeed > 2f) {
				// Something is dragging on the road
				clientScrape.accept(this);
			}
		}
		if (isOnGround() && this.age % 9 == 0 && (isUpset() && hasDriveFlag(D_SKID)
				|| !isUpset() && absSpeed > 2f && (isLoose(L_BUMPER_F) && !isBroken(P_BUMPER_F) || isLoose(L_BUMPER_R) && !isBroken(P_BUMPER_R) || isLoose(L_EXHAUST_HANGING)))) {
			world.playSound(getX(), getY(), getZ(), GolfGti.SCRAPE, SoundCategory.NEUTRAL, 0.7f, 0.85f + this.random.nextFloat() * 0.3f, false);
		}
	}

	// ------------------------------------------------------------------ interaction

	@Override
	public ActionResult interact(PlayerEntity player, Hand hand) {
		ItemStack stack = player.getStackInHand(hand);
		World world = getWorld();
		if (stack.isOf(GolfGti.CAR_KEY)) {
			if (!world.isClient) {
				useKey(player, stack);
			}
			return ActionResult.success(world.isClient);
		}
		if (!canAccess(player) && !isOverturned() && !(stack.isOf(Items.WATER_BUCKET) && isBroken(P_FIRE))) {
			// Locked: no doors, no tailgate, no fuel cap, no workshop, without the key
			refuse(player);
			return ActionResult.success(world.isClient);
		}
		ActionResult serviced = service(player, stack);
		if (serviced != null && serviced != ActionResult.PASS) {
			return serviced;
		}
		if (stack.isOf(GolfGti.FUEL_CANISTER)) {
			if (getFuel() > this.spec.tank - 0.5f) {
				return ActionResult.PASS;
			}
			if (!world.isClient) {
				this.dataTracker.set(FUEL, Math.min(this.spec.tank, getFuel() + 10f));
				if (!player.getAbilities().creativeMode) {
					stack.decrement(1);
				}
				playSound(SoundEvents.ITEM_BUCKET_EMPTY, 0.8f, 1.2f);
				player.sendMessage(Text.translatable("golfgti.msg.fuel", Math.round(getFuel()), Math.round(this.spec.tank)), true);
			}
			return ActionResult.success(world.isClient);
		}
		if (stack.isOf(Items.WATER_BUCKET) && isBroken(P_FIRE)) {
			if (!world.isClient) {
				putOutFire();
			}
			return ActionResult.success(world.isClient);
		}
		if (stack.isOf(Items.IRON_BLOCK) && isBroken(P_SHELL) && !isBroken(P_FIRE)) {
			if (!world.isClient) {
				refit();
				if (!player.getAbilities().creativeMode) {
					stack.decrement(1);
				}
				playSound(SoundEvents.BLOCK_ANVIL_USE, 0.8f, 0.8f);
				player.sendMessage(Text.translatable("golfgti.msg.refit"), true);
			}
			return ActionResult.success(world.isClient);
		}
		if (stack.isOf(Items.IRON_INGOT) && isDamaged() && !isBroken(P_FIRE)) {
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
			if (color == getFittedColor()) {
				return ActionResult.PASS;
			}
			if (!world.isClient) {
				respray(color);
				if (!player.getAbilities().creativeMode) {
					stack.decrement(1);
				}
				playSound(SoundEvents.ITEM_DYE_USE, 1.0f, 1.0f);
			}
			return ActionResult.success(world.isClient);
		}
		ActionResult worked = this.machinery.interact(player, stack, hand);
		if (worked != null) {
			return worked;
		}
		if (isOverturned()) {
			// Heave it back onto its wheels
			if (!world.isClient) {
				this.dataTracker.set(RIGHT_SEQ, this.dataTracker.get(RIGHT_SEQ) + 1);
				playSound(GolfGti.DOOR, 0.9f, 0.6f);
			}
			return ActionResult.success(world.isClient);
		}
		if (isLocked()) {
			// Neither the doors nor the tailgate open without the key
			if (!world.isClient) {
				playSound(GolfGti.SWITCH, 0.8f, 0.6f);
				player.sendMessage(Text.translatable("golfgti.msg.is_locked"), true);
			}
			return ActionResult.success(world.isClient);
		}
		if (player.shouldCancelInteraction() && !isBroken(P_REAR_CLIP)) {
			if (!world.isClient) {
				player.openHandledScreen(new SimpleNamedScreenHandlerFactory(
						(syncId, inventory, p) -> new GenericContainerScreenHandler(TRUNK_SCREENS.get(this.spec.trunkRows - 1), syncId, inventory, this.trunk, this.spec.trunkRows),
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
		if (isInvulnerableTo(source) || this.exploding) {
			return false;
		}
		if (source.getAttacker() instanceof PlayerEntity vandal && !canAccess(vandal)) {
			// A locked vehicle cannot be smashed up, set alight or broken into pieces by somebody without its key
			refuse(vandal);
			return false;
		}
		if (source.isIn(DamageTypeTags.IS_EXPLOSION)) {
			// A blast nearby batters the side facing it and may set the car alight
			Vec3d from = source.getPosition();
			Vec3d away = from == null ? new Vec3d(0, 0, 1) : getPos().subtract(from).multiply(1, 0, 1);
			away = away.lengthSquared() < 1.0e-4 ? new Vec3d(0, 0, 1) : away.normalize();
			double yaw = Math.toRadians(getYaw());
			double fx = -Math.sin(yaw);
			double fz = Math.cos(yaw);
			float force = Math.min(30f, amount * 1.2f);
			applyImpact((float) (away.x * fx + away.z * fz) * force, (float) (away.x * fz - away.z * fx) * force, 0, 0, false);
			if (this.spec.tears && amount > 16f * tearResist()) {
				// Close by, the blast takes off whatever faces it, or lifts the roof
				double along = away.x * fx + away.z * fz;
				tearShell(along > 0.6 ? P_REAR_CLIP : along < -0.6 ? P_FRONT_CLIP : P_ROOF, away.multiply(MathHelper.clamp(amount / 45f, 0.4f, 0.9f)), 1.4f);
			}
			if (amount > 8f && getFuel() > 0.5f && this.random.nextFloat() < 0.5f) {
				ignite(100 + this.random.nextInt(200));
			}
			return true;
		}
		if (source.isIn(DamageTypeTags.IS_FIRE)) {
			if (source.isOf(net.minecraft.entity.damage.DamageTypes.LAVA) || this.random.nextFloat() < 0.05f) {
				ignite(60 + this.random.nextInt(200));
			}
			return false;
		}
		if (source.getSource() instanceof ProjectileEntity projectile) {
			// An arrow or a trident goes through the glass on the side it comes from
			float[] dir = bearing(projectile.getPos());
			int pane = Math.abs(dir[0]) > 0.75f ? dir[0] > 0 ? P_WINDSCREEN : P_REAR_GLASS : dir[1] > 0 ? P_GLASS_L : P_GLASS_R;
			if (!isBroken(pane)) {
				breakGlass(pane, projectile.getPos());
			}
			return true;
		}
		if (source.getAttacker() instanceof LivingEntity mob && !(mob instanceof PlayerEntity)) {
			// A golem or a ravager leaves dents; it does not pack the car up
			batter(mob.getPos(), Math.min(14f, 3f + amount));
			return true;
		}
		if (source.getAttacker() instanceof PlayerEntity vandalising && !vandalising.getAbilities().creativeMode) {
			ItemStack held = vandalising.getMainHandStack();
			if (held.getItem() instanceof MiningToolItem || held.getItem() instanceof MaceItem) {
				smash(vandalising, held);
				return true;
			}
			if (held.getItem() instanceof SwordItem || held.isOf(Items.SHEARS)) {
				slash(vandalising, held);
				return true;
			}
		}
		this.damageTaken += amount * 10f;
		emitGameEvent(GameEvent.ENTITY_DAMAGE, source.getAttacker());
		boolean creative = source.getAttacker() instanceof PlayerEntity player && player.getAbilities().creativeMode;
		if (creative || this.damageTaken > 60f) {
			if (!creative && getWorld().getGameRules().getBoolean(GameRules.DO_ENTITY_DROPS)) {
				// A burnt-out wreck is only worth its scrap
				if (getChar() > 0.9f) {
					dropStack(new ItemStack(Items.IRON_INGOT, 3));
				} else {
					dropItem(this.spec.item());
				}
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

	/** Wreckage in the road is run over and knocked aside, not crashed into. */
	@Override
	public boolean collidesWith(Entity other) {
		// Panels in the road are run over; half a car is an obstacle
		return !(other instanceof DebrisEntity debris && !debris.isShell()) && super.collidesWith(other);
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
		return new ItemStack(this.spec.item());
	}

	@Override
	public Box getVisibilityBoundingBox() {
		double reach = Math.max(2.0, Math.max(this.spec.nose, -this.spec.tail) - this.spec.width / 2 + 1.0);
		return getBoundingBox().expand(reach, this.spec.height > 2f ? 1.4 : 0.6, reach);
	}

	// ------------------------------------------------------------------ torn body and hit cells

	private int bodyKey = -1;
	private List<double[]> bodyOutline;
	private double bodyMass;
	private HitParts.Cell[] bodyCells = new HitParts.Cell[0];
	private final List<HitPartEntity> hitParts = new ArrayList<>();
	private int hitPartsKey = -1;
	private DamageSource lastBlast;

	private void refreshBody() {
		int key = TornBody.sections(this.dataTracker.get(PARTS));
		if (key != this.bodyKey || this.bodyOutline == null) {
			this.bodyKey = key;
			this.bodyOutline = TornBody.outline(this.spec, key);
			this.bodyMass = TornBody.mass(this.spec, key);
			this.bodyCells = HitParts.layout(this.bodyOutline);
		}
	}

	/** The outline of what is left of the vehicle: whole, or with the torn sections gone. */
	public List<double[]> outline() {
		refreshBody();
		return this.bodyOutline;
	}

	public double outlineNose() {
		List<double[]> outline = outline();
		return outline.get(outline.size() - 1)[1];
	}

	public double outlineTail() {
		return outline().get(0)[0];
	}

	/** The slice of the remaining outline at this distance along the vehicle; beyond its ends, the last one. */
	public double[] sliceAt(double along) {
		List<double[]> outline = outline();
		double tail = outlineTail();
		int index = (int) Math.floor((along - tail) / (outlineNose() - tail) * outline.size());
		return outline.get(Math.max(0, Math.min(outline.size() - 1, index)));
	}

	/** Mass in kilograms of what is left of the vehicle: torn sections took their share with them. */
	public double mass() {
		refreshBody();
		return this.bodyMass;
	}

	/** The cells that make up the vehicle's hit area, in its own frame. */
	public HitParts.Cell[] hitCells() {
		refreshBody();
		return this.bodyCells;
	}

	/** Server: keeps one hit cell entity per cell, made again whenever the shape of the vehicle changes. */
	private void tickHitParts() {
		refreshBody();
		boolean intact = this.hitPartsKey == this.bodyKey && this.hitParts.size() == this.bodyCells.length;
		for (int i = 0; intact && i < this.hitParts.size(); i++) {
			intact = !this.hitParts.get(i).isRemoved();
		}
		if (intact) {
			return;
		}
		discardHitParts();
		this.hitPartsKey = this.bodyKey;
		for (int i = 0; i < this.bodyCells.length; i++) {
			HitPartEntity part = new HitPartEntity(GolfGti.HIT_PART, getWorld());
			part.attach(this, i);
			part.follow();
			getWorld().spawnEntity(part);
			this.hitParts.add(part);
		}
	}

	private void discardHitParts() {
		for (HitPartEntity part : this.hitParts) {
			part.discard();
		}
		this.hitParts.clear();
	}

	/** A blow, shot or explosion on a hit cell lands on the vehicle; a blast that reaches several cells counts once. */
	public boolean damageThroughPart(DamageSource source, float amount) {
		if (source.isIn(DamageTypeTags.IS_EXPLOSION)) {
			if (this.lastBlast == source) {
				return true;
			}
			this.lastBlast = source;
		}
		return damage(source, amount);
	}

	// ------------------------------------------------------------------ passengers

	@Override
	protected boolean canAddPassenger(Entity passenger) {
		if (this.machinery.isCarried()) {
			return false;
		}
		return getPassengerList().size() < seatCount();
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
		int seat = getPassengerList().indexOf(passenger);
		super.removePassenger(passenger);
		if (!getWorld().isClient && seat >= 0) {
			// The others move up a seat, and their belts with them
			int belts = this.dataTracker.get(BELTS);
			this.dataTracker.set(BELTS, belts & (1 << seat) - 1 | belts >> seat + 1 << seat);
		}
		if (!getWorld().isClient && !isRemoved()) {
			playSound(GolfGti.DOOR, 0.8f, 0.92f);
		}
	}

	/** How far a flattened roof presses the occupants down. */
	public static final float ROOF_CRUSH = 0.45f;

	/** The furthest a motorcycle leans over in a corner, in degrees. */
	public static final float BIKE_MAX_LEAN = 42f;
	/** A change of speed at which a motorcycle goes down and throws its riders, in m/s (about 25 km/h). */
	private static final float BIKE_FALL = 7f;

	/** Where a seat is in the car: across, up and along. */
	public double[] seat(int index) {
		return this.spec.seats[MathHelper.clamp(index, 0, this.spec.seats.length - 1)];
	}

	@Override
	protected Vec3d getPassengerAttachmentPos(Entity passenger, EntityDimensions dimensions, float scaleFactor) {
		double[] seat = this.spec.seats[MathHelper.clamp(getPassengerList().indexOf(passenger), 0, this.spec.seats.length - 1)];
		// The occupants go up and down with a body that the workshop has lowered or lifted
		double lift = (Double.isNaN(this.visualY) ? 0 : this.visualY - getY()) - Tuning.rideDrop(this.spec, getMods());
		// Under a flattened roof the occupants are pressed down into their seats
		// Taller mobs ride lower than a player; meet them half way, between legs through the floor and a head through the roof
		double sit = Math.max(0.0, passenger.getVehicleAttachmentPos(this).y - 0.6) * 0.5;
		Vec3d at = new Vec3d(seat[0], seat[1] + sit + lift - ROOF_CRUSH * getZoneDamage(Z_ROOF), seat[2]);
		if (this.roll != 0f || this.tumblePitch != 0f) {
			// The head stays where it belongs inside the turned-over car; the renderer turns the body about it
			Vector3f head = new Vector3f((float) at.x, (float) (at.y + HEAD_HEIGHT - this.spec.rollPivot), (float) at.z)
					.rotateZ(this.roll * MathHelper.RADIANS_PER_DEGREE).rotateX(-this.tumblePitch * MathHelper.RADIANS_PER_DEGREE);
			at = new Vec3d(head.x, head.y + this.spec.rollPivot + rollRise(this.roll, this.tumblePitch) - HEAD_HEIGHT, head.z);
		}
		return at.rotateY((float) -Math.toRadians(getYaw()));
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
		double[] seat = this.spec.seats[Math.min(index, this.spec.seats.length - 1)];
		double side = seat[0] >= 0 ? 1 : -1;
		// Step out of the nearest door, or the far one if that side is blocked
		for (double x : new double[] {side * this.spec.doorX, -side * this.spec.doorX}) {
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
		nbt.putInt("FireAge", this.fireAge);
		nbt.putInt("Fuse", this.fuse);
		nbt.putFloat("Char", getChar());
		nbt.putFloat("Roll", this.roll);
		nbt.putInt("Loose", getLoose());
		nbt.putInt("Belts", this.dataTracker.get(BELTS));
		nbt.putLong("Mods", this.dataTracker.get(MODS));
		nbt.putFloat("Temp", this.tempExact);
		nbt.putFloat("TyreWear", this.tyreWearExact);
		nbt.putFloat("PadWear", this.padWearExact);
		if (this.owner != null) {
			nbt.putUuid("Owner", this.owner);
			if (this.ownerName != null) {
				nbt.putString("OwnerName", this.ownerName);
			}
		}
		if (this.keyId != null) {
			nbt.putUuid("KeyId", this.keyId);
		}
		nbt.putFloat("Dirt", this.dirtExact);
		nbt.putInt("Scrapes", this.dataTracker.get(SCRAPES));
		nbt.putString("RadioTrack", getRadioTrack());
		nbt.putInt("RadioVolume", getRadioVolume());
		nbt.putInt("RadioPosition", getRadioPosition());
		nbt.put("Trunk", this.trunk.toNbtList(getRegistryManager()));
		this.machinery.write(nbt);
	}

	@Override
	protected void readCustomDataFromNbt(NbtCompound nbt) {
		this.dataTracker.set(ENGINE, nbt.getBoolean("EngineRunning") ? ENGINE_RUNNING : ENGINE_OFF);
		this.dataTracker.set(LIGHTS, MathHelper.clamp(nbt.getInt("Lights"), 0, 2));
		if (nbt.contains("Switches", NbtElement.INT_TYPE)) {
			this.dataTracker.set(FLAGS, nbt.getInt("Switches"));
		}
		this.gear = MathHelper.clamp(nbt.getInt("Gear"), -1, this.spec.topGear);
		this.dataTracker.set(GEAR, this.gear);
		if (nbt.contains("Color", NbtElement.INT_TYPE)) {
			this.dataTracker.set(COLOR, nbt.getInt("Color"));
		}
		if (nbt.contains("Fuel", NbtElement.FLOAT_TYPE)) {
			this.dataTracker.set(FUEL, MathHelper.clamp(nbt.getFloat("Fuel"), 0f, this.spec.tank));
		}
		this.dataTracker.set(ODOMETER, nbt.getFloat("Odometer"));
		this.dataTracker.set(DAMAGE, nbt.getLong("Damage") & 0xFFFFFFFFFFFFFFL);
		this.dataTracker.set(PARTS, nbt.getInt("BrokenParts"));
		if (nbt.contains("EngineHealth", NbtElement.FLOAT_TYPE)) {
			this.dataTracker.set(ENGINE_HEALTH, MathHelper.clamp(nbt.getFloat("EngineHealth"), 0f, 1f));
		}
		this.fireAge = nbt.getInt("FireAge");
		this.fuse = nbt.contains("Fuse", NbtElement.INT_TYPE) ? nbt.getInt("Fuse") : -1;
		this.dataTracker.set(CHAR, MathHelper.clamp(nbt.getFloat("Char"), 0f, 1f));
		// A car saved in mid-roll is put down on whichever side was nearer
		this.roll = Math.abs(MathHelper.wrapDegrees(nbt.getFloat("Roll"))) > 90f ? 180f : 0f;
		this.dataTracker.set(ROLL, this.roll);
		this.dataTracker.set(LOOSE, nbt.getInt("Loose"));
		this.dataTracker.set(BELTS, nbt.getInt("Belts") & 15);
		this.dataTracker.set(MODS, Tuning.fits(this.spec) ? nbt.getLong("Mods") : 0L);
		this.tempExact = MathHelper.clamp(nbt.getFloat("Temp"), 0f, 1.3f);
		this.tyreWearExact = MathHelper.clamp(nbt.getFloat("TyreWear"), 0f, 1f);
		this.padWearExact = MathHelper.clamp(nbt.getFloat("PadWear"), 0f, 1f);
		this.dataTracker.set(PAD_WEAR, this.padWearExact);
		this.owner = nbt.containsUuid("Owner") ? nbt.getUuid("Owner") : null;
		this.ownerName = this.owner != null && nbt.contains("OwnerName") ? nbt.getString("OwnerName") : null;
		this.keyId = nbt.containsUuid("KeyId") ? nbt.getUuid("KeyId") : null;
		this.dirtExact = MathHelper.clamp(nbt.getFloat("Dirt"), 0f, 1f);
		this.dataTracker.set(TEMP, Math.min(1f, this.tempExact));
		this.dataTracker.set(TYRE_WEAR, this.tyreWearExact);
		this.dataTracker.set(DIRT, this.dirtExact);
		this.dataTracker.set(SCRAPES, nbt.getInt("Scrapes") & 0xFFFFFF);
		if (nbt.contains("RadioVolume", NbtElement.INT_TYPE)) {
			setRadio(nbt.getString("RadioTrack"), nbt.getInt("RadioVolume"), false, Math.max(0, nbt.getInt("RadioPosition")), null);
		}
		this.trunk.readNbtList(nbt.getList("Trunk", NbtElement.COMPOUND_TYPE), getRegistryManager());
		this.machinery.read(nbt);
	}
}
