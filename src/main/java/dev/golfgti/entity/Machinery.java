package dev.golfgti.entity;

import java.util.List;
import net.minecraft.block.Block;
import net.minecraft.block.BlockEntityProvider;
import net.minecraft.block.BlockState;
import net.minecraft.entity.ItemEntity;
import net.minecraft.entity.player.PlayerEntity;
import net.minecraft.inventory.SimpleInventory;
import net.minecraft.item.BlockItem;
import net.minecraft.item.ItemStack;
import net.minecraft.nbt.NbtCompound;
import net.minecraft.screen.GenericContainerScreenHandler;
import net.minecraft.screen.ScreenHandlerType;
import net.minecraft.screen.SimpleNamedScreenHandlerFactory;
import net.minecraft.sound.SoundEvents;
import net.minecraft.text.Text;
import net.minecraft.util.ActionResult;
import net.minecraft.util.Hand;
import net.minecraft.util.math.BlockPos;
import net.minecraft.util.math.Box;
import net.minecraft.util.math.MathHelper;
import net.minecraft.util.math.Vec3d;
import net.minecraft.world.World;

/**
 * The working side of the heavy vehicles: what a tipper body or box body carries, how a tipper empties it, and the
 * dozer blade's state. Server logic lives here; the entity keeps only the synced fields (see its machinery accessors).
 */
public final class Machinery {
	/** Machinery bits in the vehicle's synced state. */
	public static final int CARGO_DOOR = 1;
	public static final int BLADE_FLOAT = 2;
	/** Two bits: 0 level, 1 low on the left, 2 low on the right. */
	public static final int TILT_SHIFT = 2;

	/** Heap of the tipper bed in model space: where the load sits. */
	public static final float BED_HALF = 1.38f;
	public static final float BED_Z0 = -6.2f;
	public static final float BED_Z1 = -0.95f;
	public static final float BED_FLOOR = 1.66f;
	public static final float BED_RIM = 2.52f;

	private static final List<ScreenHandlerType<GenericContainerScreenHandler>> SCREENS = List.of(ScreenHandlerType.GENERIC_9X1,
			ScreenHandlerType.GENERIC_9X2, ScreenHandlerType.GENERIC_9X3, ScreenHandlerType.GENERIC_9X4, ScreenHandlerType.GENERIC_9X5,
			ScreenHandlerType.GENERIC_9X6);

	private final GolfEntity car;
	/** How far the tipper body has come up, 0 to 1; the client works this out for itself from the switch. */
	private float tip;
	private int loadCheck;

	public Machinery(GolfEntity car) {
		this.car = car;
	}

	// ------------------------------------------------------------------ what a body carries

	public boolean isTipper() {
		return this.car.spec.tool == VehicleSpec.TOOL_TIPPER;
	}

	public boolean isBox() {
		return this.car.spec.id.equals("box_truck");
	}

	/** What a full body weighs, in kilograms; nothing for vehicles whose boot is not a working body. */
	public int payloadKg() {
		return isTipper() ? 12000 : isBox() ? 3200 : 0;
	}

	/** 0 for an empty body to 1 for a full one. */
	public float fill() {
		int payload = payloadKg();
		return payload == 0 ? 0f : MathHelper.clamp(this.car.loadKg() / (float) payload, 0f, 1f);
	}

	/** Weight in stack-equivalents: a full stack of anything counts 64, so a bucket weighs as much as a block of stone. */
	private static double units(ItemStack stack) {
		return stack.isEmpty() ? 0 : stack.getCount() * 64.0 / stack.getMaxCount();
	}

	private void refreshLoad() {
		SimpleInventory cargo = this.car.cargo();
		int payload = payloadKg();
		if (payload == 0) {
			this.car.setLoad(0, ItemStack.EMPTY);
			return;
		}
		double total = 0;
		ItemStack best = ItemStack.EMPTY;
		double bestUnits = 0;
		for (int slot = 0; slot < cargo.size(); slot++) {
			ItemStack stack = cargo.getStack(slot);
			double u = units(stack);
			total += u;
			if (u > bestUnits) {
				bestUnits = u;
				best = stack;
			}
		}
		int kg = (int) Math.round(total / (cargo.size() * 64.0) * payload);
		this.car.setLoad(kg, best.isEmpty() ? ItemStack.EMPTY : best.copyWithCount(1));
	}

	// ------------------------------------------------------------------ ticking

	public void serverTick() {
		World world = this.car.getWorld();
		if (isTipper()) {
			boolean up = this.car.hasSwitch(GolfEntity.F_TOOL);
			this.tip = MathHelper.clamp(this.tip + (up ? 1f : -1f) / 45f, 0f, 1f);
			if (this.tip < 0.2f && this.car.age % 5 == 0) {
				catchFallingItems();
			}
			if (this.tip > 0.55f && this.car.age % 2 == 0) {
				tipLoad();
			}
		}
		if (isBox() && (this.car.machineBits() & CARGO_DOOR) != 0 && Math.abs(this.car.getSpeed()) > 3f) {
			// Rear doors cannot stay open at speed: they swing shut
			this.car.setMachineBits(this.car.machineBits() & ~CARGO_DOOR);
			this.car.playSound(SoundEvents.BLOCK_IRON_DOOR_CLOSE, 0.8f, 0.8f);
		}
		if (++this.loadCheck >= 5) {
			this.loadCheck = 0;
			refreshLoad();
		}
	}

	/** Items dropped, or let fall from a dropper, into an open body stay in it. */
	private void catchFallingItems() {
		World world = this.car.getWorld();
		Vec3d centre = this.car.bodyToWorld(0, BED_FLOOR + 0.8, (BED_Z0 + BED_Z1) / 2);
		for (ItemEntity item : world.getEntitiesByClass(ItemEntity.class, Box.of(centre, 6.2, 3.4, 6.2), e -> !e.cannotPickup())) {
			Vec3d local = item.getPos().subtract(this.car.getPos()).rotateY((float) Math.toRadians(this.car.getYaw()));
			if (Math.abs(local.x) < BED_HALF && local.z > BED_Z0 && local.z < BED_Z1 && local.y > BED_FLOOR - 0.3 && local.y < BED_RIM + 1.2) {
				ItemStack left = this.car.cargo().addStack(item.getStack().copy());
				if (left.isEmpty()) {
					item.discard();
				} else {
					item.setStack(left);
				}
				this.car.playSound(SoundEvents.BLOCK_GRAVEL_HIT, 0.4f, 1.0f);
			}
		}
	}

	/** With the body well up, the load slides out over the tail: blocks heap up on the ground, anything else drops. */
	private void tipLoad() {
		SimpleInventory cargo = this.car.cargo();
		World world = this.car.getWorld();
		int moved = 0;
		for (int slot = cargo.size() - 1; slot >= 0 && moved < 6; slot--) {
			ItemStack stack = cargo.getStack(slot);
			while (!stack.isEmpty() && moved < 6) {
				moved++;
				if (!heapBlock(stack)) {
					Vec3d at = this.car.bodyToWorld((this.car.getRandom().nextFloat() - 0.5f) * 1.6, 1.0, this.car.spec.tail - 0.4);
					Vec3d back = this.car.bodyToWorld(0, 0, -1).subtract(this.car.getPos()).multiply(0.12);
					ItemEntity dropped = new ItemEntity(world, at.x, at.y, at.z, stack.copyWithCount(1), back.x, 0.05, back.z);
					dropped.setToDefaultPickupDelay();
					world.spawnEntity(dropped);
				}
				stack.decrement(1);
			}
			if (stack.isEmpty()) {
				cargo.setStack(slot, ItemStack.EMPTY);
			}
		}
		if (moved > 0) {
			cargo.markDirty();
			if (this.car.age % 6 == 0) {
				this.car.playSound(SoundEvents.BLOCK_GRAVEL_FALL, 0.9f, 0.7f + this.car.getRandom().nextFloat() * 0.2f);
			}
		}
	}

	/** Puts one block of the stack on the ground behind the truck, on top of any heap already there. */
	private boolean heapBlock(ItemStack stack) {
		if (!(stack.getItem() instanceof BlockItem item)) {
			return false;
		}
		World world = this.car.getWorld();
		Block block = item.getBlock();
		BlockState state = block.getDefaultState();
		if (block instanceof BlockEntityProvider || !state.isFullCube(world, BlockPos.ORIGIN) || state.isAir()) {
			return false;
		}
		float spread = this.car.getRandom().nextFloat();
		Vec3d at = this.car.bodyToWorld((this.car.getRandom().nextFloat() - 0.5f) * 2.0, 0, this.car.spec.tail - 1.0 - spread * 2.2);
		BlockPos column = BlockPos.ofFloored(at.x, this.car.getY() + 1.5, at.z);
		int floor = this.car.getBlockY() - 2;
		BlockPos pos = column;
		while (pos.getY() > floor && world.getBlockState(pos).getCollisionShape(world, pos).isEmpty() && world.getFluidState(pos).isEmpty()) {
			pos = pos.down();
		}
		BlockPos place = pos.up();
		// Heaps stop at a sensible height; the rest falls loose
		if (pos.getY() <= floor || place.getY() > this.car.getBlockY() + 2 || !world.getBlockState(place).isReplaceable()) {
			return false;
		}
		return world.setBlockState(place, state);
	}

	// ------------------------------------------------------------------ using the body

	/** Right-click on the vehicle with whatever is in hand; null to let the ordinary handling go on. */
	public ActionResult interact(PlayerEntity player, ItemStack stack, Hand hand) {
		World world = this.car.getWorld();
		if (this.car.isOverturned() || this.car.isLocked()) {
			return null;
		}
		if (isTipper() && !stack.isEmpty()) {
			if (world.isClient) {
				return ActionResult.SUCCESS;
			}
			if (this.tip > 0.1f) {
				player.sendMessage(Text.translatable("golfgti.msg.tipper_up"), true);
				return ActionResult.CONSUME;
			}
			int before = stack.getCount();
			ItemStack left = this.car.cargo().addStack(player.isSneaking() ? stack.copyWithCount(1) : stack.copy());
			int taken = (player.isSneaking() ? 1 : before) - left.getCount();
			if (taken <= 0) {
				player.sendMessage(Text.translatable("golfgti.msg.load_full"), true);
				return ActionResult.CONSUME;
			}
			if (!player.getAbilities().creativeMode) {
				stack.decrement(taken);
			}
			refreshLoad();
			this.car.playSound(SoundEvents.BLOCK_GRAVEL_PLACE, 0.8f, 0.8f);
			player.sendMessage(Text.translatable("golfgti.msg.loaded", Math.round(fill() * 100)), true);
			return ActionResult.CONSUME;
		}
		if (isBox()) {
			Vec3d local = player.getPos().subtract(this.car.getPos()).rotateY((float) Math.toRadians(this.car.getYaw()));
			boolean atRear = local.z < this.car.spec.tail + 2.6 && Math.abs(local.x) < this.car.spec.halfWidth + 1.2;
			boolean open = (this.car.machineBits() & CARGO_DOOR) != 0;
			if (!atRear && !player.isSneaking()) {
				return null;
			}
			if (world.isClient) {
				return ActionResult.SUCCESS;
			}
			if (!atRear) {
				player.sendMessage(Text.translatable("golfgti.msg.cargo_rear"), true);
				return ActionResult.CONSUME;
			}
			if (player.isSneaking() || !open) {
				this.car.setMachineBits(open ? this.car.machineBits() & ~CARGO_DOOR : this.car.machineBits() | CARGO_DOOR);
				this.car.playSound(open ? SoundEvents.BLOCK_IRON_DOOR_CLOSE : SoundEvents.BLOCK_IRON_DOOR_OPEN, 0.9f, 0.7f);
				player.sendMessage(Text.translatable(open ? "golfgti.msg.cargo_closed" : "golfgti.msg.cargo_open"), true);
				return ActionResult.CONSUME;
			}
			int rows = this.car.spec.trunkRows;
			player.openHandledScreen(new SimpleNamedScreenHandlerFactory(
					(syncId, inventory, p) -> new GenericContainerScreenHandler(SCREENS.get(rows - 1), syncId, inventory, this.car.cargo(), rows),
					Text.translatable("container.golfgti.cargo")));
			return ActionResult.CONSUME;
		}
		return null;
	}

	// ------------------------------------------------------------------ saving

	public void write(NbtCompound nbt) {
		nbt.putInt("Machinery", this.car.machineBits());
	}

	public void read(NbtCompound nbt) {
		this.car.setMachineBits(nbt.getInt("Machinery"));
		refreshLoad();
	}
}
