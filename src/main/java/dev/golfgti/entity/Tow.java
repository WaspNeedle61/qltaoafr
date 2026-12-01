package dev.golfgti.entity;

import java.util.List;
import java.util.UUID;
import net.minecraft.component.DataComponentTypes;
import net.minecraft.component.type.NbtComponent;
import net.minecraft.entity.Entity;
import net.minecraft.entity.ItemEntity;
import net.minecraft.entity.player.PlayerEntity;
import net.minecraft.item.ItemStack;
import net.minecraft.nbt.NbtCompound;
import net.minecraft.server.world.ServerWorld;
import net.minecraft.sound.SoundEvents;
import net.minecraft.text.Text;
import net.minecraft.util.ActionResult;
import net.minecraft.util.math.Box;
import net.minecraft.util.math.MathHelper;
import net.minecraft.util.math.Vec3d;
import net.minecraft.world.World;

/**
 * Towing with a rope. The rope runs from the leader's tail to the towed vehicle's nose, works in tension only, has a
 * fixed length and parts under too much pull. The towed vehicle needs neither a driver nor a running engine.
 */
public final class Tow {
	/** Pull at which the rope parts, in newtons. */
	private static final double BREAKING_FORCE = 40000;
	private static final String FROM = "TowFrom";

	private Tow() {
	}

	/** Right-click with the rope: tie it on, tow the next one, or let go. */
	public static ActionResult useRope(GolfEntity car, PlayerEntity player, ItemStack stack) {
		World world = car.getWorld();
		if (!(world instanceof ServerWorld server)) {
			return ActionResult.SUCCESS;
		}
		NbtCompound data = stack.getOrDefault(DataComponentTypes.CUSTOM_DATA, NbtComponent.DEFAULT).copyNbt();
		UUID pending = data.containsUuid(FROM) ? data.getUuid(FROM) : null;
		if (pending != null) {
			if (pending.equals(car.getUuid())) {
				forget(stack, data);
				player.sendMessage(Text.translatable("golfgti.msg.tow_cancel"), true);
				return ActionResult.CONSUME;
			}
			if (!(server.getEntity(pending) instanceof GolfEntity leader) || leader.isRemoved()) {
				forget(stack, data);
				player.sendMessage(Text.translatable("golfgti.msg.tow_lost"), true);
				return ActionResult.CONSUME;
			}
			if (car.towLeaderId() != 0 || loops(leader, car)) {
				player.sendMessage(Text.translatable("golfgti.msg.tow_busy"), true);
				return ActionResult.CONSUME;
			}
			if (leader.distanceTo(car) > 24) {
				player.sendMessage(Text.translatable("golfgti.msg.tow_far"), true);
				return ActionResult.CONSUME;
			}
			car.machinery.towLeader = leader.getUuid();
			car.machinery.towLost = 0;
			car.setTowLeaderId(leader.getId());
			forget(stack, data);
			if (!player.getAbilities().creativeMode) {
				stack.decrement(1);
			}
			car.playSound(SoundEvents.ENTITY_LEASH_KNOT_PLACE, 1f, 0.9f);
			player.sendMessage(Text.translatable("golfgti.msg.tow_linked"), true);
			return ActionResult.CONSUME;
		}
		if (car.machinery.towLeader != null) {
			release(car, player);
			return ActionResult.CONSUME;
		}
		List<GolfEntity> followers = followersOf(car);
		if (!followers.isEmpty()) {
			release(followers.get(0), player);
			return ActionResult.CONSUME;
		}
		data.putUuid(FROM, car.getUuid());
		stack.set(DataComponentTypes.CUSTOM_DATA, NbtComponent.of(data));
		car.playSound(SoundEvents.ENTITY_LEASH_KNOT_PLACE, 0.7f, 1.2f);
		player.sendMessage(Text.translatable("golfgti.msg.tow_first"), true);
		return ActionResult.CONSUME;
	}

	private static void forget(ItemStack stack, NbtCompound data) {
		data.remove(FROM);
		if (data.isEmpty()) {
			stack.remove(DataComponentTypes.CUSTOM_DATA);
		} else {
			stack.set(DataComponentTypes.CUSTOM_DATA, NbtComponent.of(data));
		}
	}

	/** Whether tying the follower to this leader would make a ring. */
	private static boolean loops(GolfEntity leader, GolfEntity follower) {
		Entity at = leader;
		for (int i = 0; i < 32 && at instanceof GolfEntity g; i++) {
			if (g == follower) {
				return true;
			}
			at = g.getWorld().getEntityById(g.towLeaderId());
		}
		return false;
	}

	private static List<GolfEntity> followersOf(GolfEntity leader) {
		return leader.getWorld().getEntitiesByClass(GolfEntity.class, Box.of(leader.getPos(), 96, 96, 96), f -> f.towLeaderId() == leader.getId());
	}

	/** Lets go: the rope goes back to whoever did it, or onto the ground. */
	public static void release(GolfEntity follower, PlayerEntity by) {
		untie(follower);
		follower.playSound(SoundEvents.ENTITY_LEASH_KNOT_BREAK, 1f, 1f);
		if (by == null || by.getAbilities().creativeMode) {
			return;
		}
		by.getInventory().offerOrDrop(new ItemStack(MachineryRegistry.TOW_ROPE));
		by.sendMessage(Text.translatable("golfgti.msg.tow_released"), true);
	}

	private static void untie(GolfEntity follower) {
		follower.machinery.towLeader = null;
		follower.machinery.towLost = 0;
		follower.setTowLeaderId(0);
	}

	private static void snap(GolfEntity follower) {
		Vec3d at = follower.bodyToWorld(0, 0.6, follower.spec.nose);
		untie(follower);
		follower.playSound(SoundEvents.ENTITY_LEASH_KNOT_BREAK, 1.2f, 0.7f);
		follower.getWorld().spawnEntity(new ItemEntity(follower.getWorld(), at.x, at.y, at.z, new ItemStack(MachineryRegistry.TOW_ROPE)));
	}

	/** Once a tick on the towed vehicle's server side. */
	public static void tick(GolfEntity car) {
		Machinery m = car.machinery;
		if (m.towLeader == null) {
			if (car.towLeaderId() != 0) {
				car.setTowLeaderId(0);
			}
			return;
		}
		if (!(car.getWorld() instanceof ServerWorld server)) {
			return;
		}
		if (!(server.getEntity(m.towLeader) instanceof GolfEntity leader) || leader.isRemoved()) {
			// Out of reach, perhaps in unloaded ground: the rope waits a while, then lets go
			if (car.towLeaderId() != 0) {
				car.setTowLeaderId(0);
			}
			if (++m.towLost > 600) {
				snap(car);
			}
			return;
		}
		m.towLost = 0;
		leader.machinery.addTowed(car.effectiveMass());
		if (car.towLeaderId() != leader.getId()) {
			car.setTowLeaderId(leader.getId());
		}
		Vec3d tail = leader.bodyToWorld(0, 0.6, leader.spec.tail + 0.1);
		Vec3d nose = car.bodyToWorld(0, 0.6, car.spec.nose - 0.1);
		Vec3d d = tail.subtract(nose).multiply(1, 0, 1);
		double length = d.length();
		double stretch = length - Machinery.ROPE_LENGTH;
		if (length > Machinery.ROPE_LENGTH + 6) {
			snap(car);
			return;
		}
		if (stretch <= 0 || length < 1.0e-4) {
			return;
		}
		Vec3d pull = d.multiply(1 / length);
		// Both ends' speeds along the rope, in metres a second; the leader is driven by its client, so its motion is the step it took
		Vec3d leaderStep = new Vec3d(leader.getX() - leader.prevX, 0, leader.getZ() - leader.prevZ);
		double closing = (leaderStep.subtract(car.getVelocity().multiply(1, 0, 1)).dotProduct(pull)) * 20;
		double force = 12000 * stretch + 9000 * Math.max(0, closing);
		if (force > BREAKING_FORCE) {
			snap(car);
			return;
		}
		if (car.getControllingPassenger() != null) {
			return;
		}
		double mass = car.effectiveMass();
		double dv = MathHelper.clamp(force / mass / 400.0, 0, 0.6);
		car.setVelocity(car.getVelocity().add(pull.multiply(dv)));
		// The nose is drawn to the line of the rope: the machine swings in behind its leader
		float want = (float) Math.toDegrees(Math.atan2(-d.x, d.z));
		float swing = MathHelper.wrapDegrees(want - car.getYaw());
		car.setYaw(car.getYaw() + MathHelper.clamp(swing * 0.12f, -3f, 3f));
	}
}
