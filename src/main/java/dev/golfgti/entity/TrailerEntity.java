package dev.golfgti.entity;

import java.util.List;
import java.util.UUID;
import net.minecraft.entity.Entity;
import net.minecraft.entity.EntityType;
import net.minecraft.entity.MovementType;
import net.minecraft.entity.damage.DamageSource;
import net.minecraft.entity.data.DataTracker;
import net.minecraft.entity.data.TrackedData;
import net.minecraft.entity.data.TrackedDataHandlerRegistry;
import net.minecraft.entity.player.PlayerEntity;
import net.minecraft.item.ItemStack;
import net.minecraft.nbt.NbtCompound;
import net.minecraft.server.world.ServerWorld;
import net.minecraft.sound.SoundEvents;
import net.minecraft.text.Text;
import net.minecraft.util.ActionResult;
import net.minecraft.util.Hand;
import net.minecraft.util.math.Box;
import net.minecraft.util.math.MathHelper;
import net.minecraft.util.math.Vec3d;
import net.minecraft.world.World;

/**
 * A two-wheeled car trailer. Its position is that of its axle. Hitched to a vehicle with a tow hitch it follows with
 * articulated kinematics, forwards or in reverse; a car brought up behind it is winched up the ramps and held on the
 * deck until it is let down again.
 */
public class TrailerEntity extends Entity {
	/** Axle to hitch, along the drawbar. */
	public static final double DRAWBAR = 3.9;
	/** Deck extents from the axle, and its height above the ground. */
	public static final double DECK_FRONT = 2.4;
	public static final double DECK_REAR = -3.4;
	public static final double DECK_HEIGHT = 0.7;
	public static final double HALF_WIDTH = 1.2;
	public static final int STATE_EMPTY = 0;
	public static final int STATE_LOADED = 1;
	public static final int STATE_WINCHING = 2;
	private static final int WINCH_TICKS = 40;
	private static final double TRAILER_KG = 650;

	private static final TrackedData<Integer> STATE = DataTracker.registerData(TrailerEntity.class, TrackedDataHandlerRegistry.INTEGER);
	private static final TrackedData<Boolean> HITCHED = DataTracker.registerData(TrailerEntity.class, TrackedDataHandlerRegistry.BOOLEAN);

	private UUID tractor;
	private int tractorLost;
	private UUID carried;
	private int carriedLost;
	private int winch;
	private boolean unloading;
	private Vec3d winchFrom = Vec3d.ZERO;
	private float winchYaw;

	private int lerpSteps;
	private double lerpX;
	private double lerpY;
	private double lerpZ;
	private double lerpYaw;
	/** Client: wheel turning, and how far the ramps are up (0 down, 1 up). */
	public float wheelSpin;
	public float prevWheelSpin;
	public float ramp;
	public float prevRamp;
	private Vec3d lastPos = Vec3d.ZERO;

	public TrailerEntity(EntityType<? extends TrailerEntity> type, World world) {
		super(type, world);
	}

	/** Whether this vehicle has a hitch the trailer will go on. */
	public static boolean canTow(VehicleSpec spec) {
		return switch (spec.id) {
			case "pickup", "crew_pickup", "box_truck", "dump_truck" -> true;
			default -> false;
		};
	}

	public boolean carries(GolfEntity car) {
		return car.getUuid().equals(this.carried);
	}

	public int state() {
		return this.dataTracker.get(STATE);
	}

	public boolean isHitched() {
		return this.dataTracker.get(HITCHED);
	}

	@Override
	protected void initDataTracker(DataTracker.Builder builder) {
		builder.add(STATE, STATE_EMPTY);
		builder.add(HITCHED, false);
	}

	// ------------------------------------------------------------------ geometry

	private Vec3d toWorld(double x, double y, double z) {
		return new Vec3d(x, y, z).rotateY((float) -Math.toRadians(getYaw())).add(getPos());
	}

	private Vec3d hitchPoint() {
		return toWorld(0, 0.6, DRAWBAR);
	}

	private static Vec3d tractorHitch(GolfEntity tractor) {
		return tractor.bodyToWorld(0, 0.6, tractor.spec.tail - 0.15);
	}

	// ------------------------------------------------------------------ ticking

	@Override
	public void tick() {
		super.tick();
		if (getWorld().isClient) {
			clientTick();
			return;
		}
		if (!(getWorld() instanceof ServerWorld server)) {
			return;
		}
		tickTractor(server);
		tickCarried(server);
		if (this.tractor == null || !isHitched()) {
			// Parked: it settles on the ground and stays there
			move(MovementType.SELF, new Vec3d(0, isOnGround() ? -0.05 : -0.3, 0));
		}
	}

	private void clientTick() {
		if (this.lerpSteps > 0) {
			lerpPosAndRotation(this.lerpSteps, this.lerpX, this.lerpY, this.lerpZ, this.lerpYaw, 0);
			this.lerpSteps--;
		}
		this.prevWheelSpin = this.wheelSpin;
		this.prevRamp = this.ramp;
		Vec3d now = getPos();
		Vec3d step = now.subtract(this.lastPos);
		this.lastPos = now;
		double yaw = Math.toRadians(getYaw());
		double along = step.x * -Math.sin(yaw) + step.z * Math.cos(yaw);
		if (step.lengthSquared() < 25) {
			this.wheelSpin += (float) (along / 0.42);
		}
		float target = state() == STATE_LOADED ? 1f : 0f;
		this.ramp += MathHelper.clamp(target - this.ramp, -0.05f, 0.05f);
	}

	/** Follows the tractor: the axle runs along the trailer's own heading, so the hitch pulls it into line behind. */
	private void tickTractor(ServerWorld server) {
		if (this.tractor == null) {
			return;
		}
		if (!(server.getEntity(this.tractor) instanceof GolfEntity car) || car.isRemoved()) {
			if (++this.tractorLost > 200) {
				unhitch(null);
			}
			return;
		}
		this.tractorLost = 0;
		car.machinery.addTowed(TRAILER_KG + (this.carried != null && server.getEntity(this.carried) instanceof GolfEntity on ? on.spec.mass : 0));
		Vec3d hitch = tractorHitch(car);
		double yaw = Math.toRadians(getYaw());
		double hx = -Math.sin(yaw);
		double hz = Math.cos(yaw);
		double rx = getX() - hitch.x;
		double rz = getZ() - hitch.z;
		double along = rx * hx + rz * hz;
		double c = rx * rx + rz * rz - DRAWBAR * DRAWBAR;
		double disc = along * along - c;
		double s;
		if (disc >= 0) {
			double root = Math.sqrt(disc);
			double s1 = -along + root;
			double s2 = -along - root;
			s = Math.abs(s1) < Math.abs(s2) ? s1 : s2;
		} else {
			s = -along;
		}
		s = MathHelper.clamp(s, -2.0, 2.0);
		Vec3d before = getPos();
		move(MovementType.SELF, new Vec3d(hx * s, 0, hz * s));
		move(MovementType.SELF, new Vec3d(0, isOnGround() ? -0.05 : -0.3, 0));
		double dx = hitch.x - getX();
		double dz = hitch.z - getZ();
		double gap = Math.sqrt(dx * dx + dz * dz);
		if (gap > DRAWBAR + 1.5) {
			// Stuck on something while the tractor drove on: the drawbar slips off
			unhitch(null);
			return;
		}
		if (gap > 0.5) {
			setYaw((float) Math.toDegrees(Math.atan2(-dx, dz)));
		}
		this.velocityDirty = true;
		if (before.squaredDistanceTo(getPos()) > 1.0e-6) {
			this.velocityModified = true;
		}
	}

	private void tickCarried(ServerWorld server) {
		if (this.carried == null) {
			return;
		}
		if (!(server.getEntity(this.carried) instanceof GolfEntity car) || car.isRemoved()) {
			if (++this.carriedLost > 400) {
				this.carried = null;
				this.dataTracker.set(STATE, STATE_EMPTY);
			}
			return;
		}
		this.carriedLost = 0;
		car.machinery.setCarried(true);
		Vec3d deck = deckPosition(car);
		if (this.winch > 0) {
			this.winch--;
			float t = 1f - this.winch / (float) WINCH_TICKS;
			t = t * t * (3 - 2 * t);
			Vec3d from = this.unloading ? deck : this.winchFrom;
			Vec3d to = this.unloading ? this.winchFrom : deck;
			Vec3d at = from.lerp(to, t);
			place(car, at, MathHelper.lerpAngleDegrees(t, this.unloading ? getYaw() : this.winchYaw, this.unloading ? this.winchYaw : getYaw()));
			if (this.winch == 0) {
				if (this.unloading) {
					car.machinery.setCarried(false);
					this.carried = null;
					this.unloading = false;
					this.dataTracker.set(STATE, STATE_EMPTY);
					car.playSound(SoundEvents.BLOCK_PISTON_EXTEND, 0.8f, 0.7f);
				} else {
					this.dataTracker.set(STATE, STATE_LOADED);
					car.playSound(SoundEvents.BLOCK_IRON_TRAPDOOR_CLOSE, 0.9f, 0.6f);
				}
			} else if (this.winch % 6 == 0) {
				playSound(SoundEvents.BLOCK_CHAIN_STEP, 0.6f, 0.8f);
			}
			return;
		}
		place(car, deck, getYaw());
	}

	private Vec3d deckPosition(GolfEntity car) {
		double centre = (car.spec.nose + car.spec.tail) / 2;
		return toWorld(0, DECK_HEIGHT, (DECK_FRONT + DECK_REAR) / 2 - centre);
	}

	private static void place(GolfEntity car, Vec3d at, float yaw) {
		car.setPosition(at);
		car.setYaw(yaw);
		car.setVelocity(Vec3d.ZERO);
		car.velocityModified = true;
	}

	// ------------------------------------------------------------------ using it

	@Override
	public ActionResult interact(PlayerEntity player, Hand hand) {
		if (!(getWorld() instanceof ServerWorld server)) {
			return ActionResult.SUCCESS;
		}
		if (player.isSneaking()) {
			if (this.tractor != null) {
				unhitch(player);
			} else {
				hitch(server, player);
			}
		} else if (this.carried != null) {
			unload(server, player);
		} else {
			load(server, player);
		}
		return ActionResult.CONSUME;
	}

	private void hitch(ServerWorld server, PlayerEntity player) {
		Vec3d here = hitchPoint();
		GolfEntity best = null;
		double bestGap = 2.4;
		for (GolfEntity car : server.getEntitiesByClass(GolfEntity.class, Box.of(here, 8, 6, 8), c -> canTow(c.spec))) {
			double gap = tractorHitch(car).distanceTo(here);
			if (gap < bestGap) {
				best = car;
				bestGap = gap;
			}
		}
		if (best == null) {
			player.sendMessage(Text.translatable("golfgti.msg.trailer_no_hitch"), true);
			return;
		}
		UUID wanted = best.getUuid();
		for (TrailerEntity other : server.getEntitiesByClass(TrailerEntity.class, Box.of(best.getPos(), 40, 20, 40), t -> t != this && wanted.equals(t.tractor))) {
			player.sendMessage(Text.translatable("golfgti.msg.trailer_busy"), true);
			return;
		}
		this.tractor = best.getUuid();
		this.tractorLost = 0;
		this.dataTracker.set(HITCHED, true);
		playSound(SoundEvents.BLOCK_IRON_TRAPDOOR_CLOSE, 1f, 1.3f);
		player.sendMessage(Text.translatable("golfgti.msg.trailer_hitched"), true);
	}

	private void unhitch(PlayerEntity player) {
		this.tractor = null;
		this.dataTracker.set(HITCHED, false);
		playSound(SoundEvents.BLOCK_IRON_TRAPDOOR_OPEN, 1f, 1.3f);
		if (player != null) {
			player.sendMessage(Text.translatable("golfgti.msg.trailer_unhitched"), true);
		}
	}

	/** Winches the car standing behind the ramps up onto the deck. */
	private void load(ServerWorld server, PlayerEntity player) {
		Vec3d rear = toWorld(0, 0, DECK_REAR - 2.6);
		GolfEntity best = null;
		double bestGap = 4.5;
		for (GolfEntity car : server.getEntitiesByClass(GolfEntity.class, Box.of(rear, 14, 6, 14), c -> true)) {
			double gap = car.getPos().multiply(1, 0, 1).distanceTo(rear.multiply(1, 0, 1));
			if (gap < bestGap) {
				best = car;
				bestGap = gap;
			}
		}
		if (best == null) {
			player.sendMessage(Text.translatable("golfgti.msg.trailer_no_car"), true);
			return;
		}
		double length = best.spec.nose - best.spec.tail;
		if (best.spec.tracked || best.spec.tool != VehicleSpec.TOOL_NONE || best.spec.mass > 2600 || length > DECK_FRONT - DECK_REAR + 0.8) {
			player.sendMessage(Text.translatable("golfgti.msg.trailer_too_big"), true);
			return;
		}
		if (best.isLocked() || best.towLeaderId() != 0 || best.machinery.isCarried()) {
			player.sendMessage(Text.translatable("golfgti.msg.trailer_car_busy"), true);
			return;
		}
		float off = MathHelper.wrapDegrees(best.getYaw() - getYaw());
		if (Math.abs(off) > 40) {
			player.sendMessage(Text.translatable("golfgti.msg.trailer_align"), true);
			return;
		}
		best.removeAllPassengers();
		this.carried = best.getUuid();
		this.carriedLost = 0;
		this.unloading = false;
		this.winch = WINCH_TICKS;
		this.winchFrom = best.getPos();
		this.winchYaw = best.getYaw();
		best.machinery.setCarried(true);
		this.dataTracker.set(STATE, STATE_WINCHING);
		playSound(SoundEvents.BLOCK_CHAIN_PLACE, 1f, 0.7f);
	}

	private void unload(ServerWorld server, PlayerEntity player) {
		if (this.winch > 0 || !(server.getEntity(this.carried) instanceof GolfEntity car)) {
			return;
		}
		Vec3d down = toWorld(0, 0.1, DECK_REAR - 2.9);
		this.winchFrom = down;
		this.winchYaw = getYaw();
		this.unloading = true;
		this.winch = WINCH_TICKS;
		this.dataTracker.set(STATE, STATE_WINCHING);
		playSound(SoundEvents.BLOCK_CHAIN_PLACE, 1f, 0.9f);
	}

	@Override
	public boolean canHit() {
		return !isRemoved();
	}

	@Override
	public boolean isAttackable() {
		return true;
	}

	@Override
	public boolean damage(DamageSource source, float amount) {
		if (getWorld().isClient || isRemoved() || isInvulnerableTo(source)) {
			return false;
		}
		if (source.getAttacker() instanceof PlayerEntity player) {
			freeCarried();
			if (!player.getAbilities().creativeMode) {
				dropStack(new ItemStack(MachineryRegistry.TRAILER_ITEM));
			}
			discard();
			return true;
		}
		return false;
	}

	@Override
	public void remove(RemovalReason reason) {
		if (!getWorld().isClient && reason.shouldDestroy()) {
			freeCarried();
		}
		super.remove(reason);
	}

	private void freeCarried() {
		if (this.carried != null && getWorld() instanceof ServerWorld server && server.getEntity(this.carried) instanceof GolfEntity car) {
			car.machinery.setCarried(false);
			car.setPosition(toWorld(0, DECK_HEIGHT + 0.2, DECK_REAR - 1.0));
		}
		this.carried = null;
	}

	@Override
	public ItemStack getPickBlockStack() {
		return new ItemStack(MachineryRegistry.TRAILER_ITEM);
	}

	// ------------------------------------------------------------------ interpolation and saving

	@Override
	public void updateTrackedPositionAndAngles(double x, double y, double z, float yaw, float pitch, int interpolationSteps) {
		this.lerpX = x;
		this.lerpY = y;
		this.lerpZ = z;
		this.lerpYaw = yaw;
		this.lerpSteps = Math.max(interpolationSteps, 2);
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
	public float getStepHeight() {
		return 0.6f;
	}

	@Override
	protected void readCustomDataFromNbt(NbtCompound nbt) {
		this.tractor = nbt.containsUuid("Tractor") ? nbt.getUuid("Tractor") : null;
		this.carried = nbt.containsUuid("Carried") ? nbt.getUuid("Carried") : null;
		this.dataTracker.set(HITCHED, this.tractor != null);
		this.dataTracker.set(STATE, this.carried != null ? STATE_LOADED : STATE_EMPTY);
	}

	@Override
	protected void writeCustomDataToNbt(NbtCompound nbt) {
		if (this.tractor != null) {
			nbt.putUuid("Tractor", this.tractor);
		}
		if (this.carried != null) {
			nbt.putUuid("Carried", this.carried);
		}
	}
}
