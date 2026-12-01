package dev.golfgti.entity;

import net.minecraft.entity.Entity;
import net.minecraft.entity.EntityType;
import net.minecraft.entity.damage.DamageSource;
import net.minecraft.entity.data.DataTracker;
import net.minecraft.entity.data.TrackedData;
import net.minecraft.entity.data.TrackedDataHandlerRegistry;
import net.minecraft.item.ItemStack;
import net.minecraft.nbt.NbtCompound;
import net.minecraft.entity.player.PlayerEntity;
import net.minecraft.text.Text;
import net.minecraft.util.ActionResult;
import net.minecraft.util.Hand;
import net.minecraft.util.math.Box;
import net.minecraft.world.World;

/**
 * One cell of a long vehicle's hit area. The game's hit tests, projectiles and reach checks only know square,
 * axis-aligned entity boxes, so a lorry carries a row of these, each following its place on the body at any yaw.
 * Pointing, striking, shooting and mounting through a cell act on the vehicle itself. Cells are not collidable (the
 * vehicle's own outline keeps walkers and traffic clear) and are never saved: the vehicle makes them again.
 */
public class HitPartEntity extends Entity {
	private static final TrackedData<Integer> PARENT = DataTracker.registerData(HitPartEntity.class, TrackedDataHandlerRegistry.INTEGER);
	private static final TrackedData<Integer> INDEX = DataTracker.registerData(HitPartEntity.class, TrackedDataHandlerRegistry.INTEGER);

	private double half = 0.5;
	private double height = 1.0;
	private int orphanTicks;

	public HitPartEntity(EntityType<? extends HitPartEntity> type, World world) {
		super(type, world);
		this.noClip = true;
		setNoGravity(true);
	}

	public void attach(GolfEntity car, int index) {
		this.dataTracker.set(PARENT, car.getId());
		this.dataTracker.set(INDEX, index);
	}

	public GolfEntity car() {
		return getWorld().getEntityById(this.dataTracker.get(PARENT)) instanceof GolfEntity car ? car : null;
	}

	@Override
	protected void initDataTracker(DataTracker.Builder builder) {
		builder.add(PARENT, -1);
		builder.add(INDEX, 0);
	}

	@Override
	protected Box calculateBoundingBox() {
		return new Box(getX() - this.half, getY(), getZ() - this.half, getX() + this.half, getY() + this.height, getZ() + this.half);
	}

	/** Puts the cell where its place on the vehicle is now. Returns false if the vehicle or the place is gone. */
	public boolean follow() {
		GolfEntity car = car();
		if (car == null || car.isRemoved()) {
			return false;
		}
		HitParts.Cell[] cells = car.hitCells();
		int index = this.dataTracker.get(INDEX);
		if (index >= cells.length) {
			return false;
		}
		HitParts.Cell cell = cells[index];
		double yaw = Math.toRadians(car.getYaw());
		double fx = -Math.sin(yaw);
		double fz = Math.cos(yaw);
		this.half = cell.half();
		this.height = cell.top() - 0.1;
		setPosition(car.getX() + fx * cell.along() + fz * cell.across(), car.getY() + 0.1, car.getZ() + fz * cell.along() - fx * cell.across());
		return true;
	}

	@Override
	public void tick() {
		if (!follow()) {
			// Client: the vehicle may not have arrived yet. Server: it is gone, or its shape has changed
			if (!getWorld().isClient || ++this.orphanTicks > 200) {
				discard();
			}
			return;
		}
		this.orphanTicks = 0;
		this.prevX = getX();
		this.prevY = getY();
		this.prevZ = getZ();
	}

	@Override
	public void updateTrackedPositionAndAngles(double x, double y, double z, float yaw, float pitch, int interpolationSteps) {
		if (car() == null) {
			setPosition(x, y, z);
		}
	}

	@Override
	public boolean canHit() {
		return !isRemoved();
	}

	@Override
	public boolean isPushable() {
		return false;
	}

	@Override
	public boolean isCollidable() {
		return false;
	}

	@Override
	public boolean shouldSave() {
		return false;
	}

	@Override
	public boolean isAttackable() {
		return true;
	}

	@Override
	public Entity getRootVehicle() {
		GolfEntity car = car();
		return car != null ? car.getRootVehicle() : this;
	}

	@Override
	public boolean isConnectedThroughVehicle(Entity other) {
		GolfEntity car = car();
		return car != null ? car == other || car.isConnectedThroughVehicle(other) : super.isConnectedThroughVehicle(other);
	}

	@Override
	public ActionResult interact(PlayerEntity player, Hand hand) {
		GolfEntity car = car();
		return car != null ? car.interact(player, hand) : ActionResult.PASS;
	}

	@Override
	public boolean damage(DamageSource source, float amount) {
		GolfEntity car = car();
		return car != null && car.damageThroughPart(source, amount);
	}

	@Override
	public ItemStack getPickBlockStack() {
		GolfEntity car = car();
		return car != null ? car.getPickBlockStack() : ItemStack.EMPTY;
	}

	@Override
	public Text getName() {
		GolfEntity car = car();
		return car != null ? car.getName() : super.getName();
	}

	@Override
	protected void readCustomDataFromNbt(NbtCompound nbt) {
	}

	@Override
	protected void writeCustomDataToNbt(NbtCompound nbt) {
	}
}
