package dev.golfgti.village;

import dev.golfgti.GolfGti;
import dev.golfgti.entity.GolfEntity;
import dev.golfgti.entity.VehicleSpec;
import dev.golfgti.net.BuyCarPayload;
import dev.golfgti.net.OpenDealerPayload;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import net.fabricmc.fabric.api.networking.v1.PayloadTypeRegistry;
import net.fabricmc.fabric.api.networking.v1.ServerPlayNetworking;
import net.minecraft.component.DataComponentTypes;
import net.minecraft.component.type.NbtComponent;
import net.minecraft.entity.Entity;
import net.minecraft.entity.passive.VillagerEntity;
import net.minecraft.inventory.Inventory;
import net.minecraft.item.Item;
import net.minecraft.item.ItemStack;
import net.minecraft.item.Items;
import net.minecraft.nbt.NbtCompound;
import net.minecraft.server.network.ServerPlayerEntity;
import net.minecraft.server.world.ServerWorld;
import net.minecraft.sound.SoundCategory;
import net.minecraft.sound.SoundEvents;
import net.minecraft.text.Text;
import net.minecraft.util.math.BlockPos;
import net.minecraft.util.math.Box;
import net.minecraft.util.math.Direction;
import net.minecraft.util.math.MathHelper;
import net.minecraft.world.Heightmap;

/**
 * Buying vehicles from the dealer villager for emeralds. The client only shows the list; the server
 * decides everything: who may buy, what it costs, taking the emeralds and delivering the car.
 */
public final class Dealership {
	/** Longest reach between a buyer and the dealer, in blocks. */
	private static final double REACH = 10.0;
	/** The search for a free bay on the forecourt, in blocks around the dealer. */
	private static final int BAY_MIN = 2;
	private static final int BAY_MAX = 16;

	/** Prices in emeralds for the vehicles known by name; everything else is priced by {@link #price}. */
	private static final Map<String, Integer> PRICES = new HashMap<>();
	static {
		PRICES.put("saloon", 16);
		PRICES.put("estate", 22);
		PRICES.put("golf_gti", 30);
		PRICES.put("coupe", 38);
		PRICES.put("pickup", 46);
		PRICES.put("crew_pickup", 58);
		PRICES.put("box_truck", 120);
		PRICES.put("dump_truck", 240);
		PRICES.put("bulldozer", 360);
	}

	private Dealership() {
	}

	public static void init() {
		PayloadTypeRegistry.playS2C().register(OpenDealerPayload.ID, OpenDealerPayload.CODEC);
		PayloadTypeRegistry.playC2S().register(BuyCarPayload.ID, BuyCarPayload.CODEC);
		ServerPlayNetworking.registerGlobalReceiver(BuyCarPayload.ID, (payload, context) -> buy(context.player(), payload));
	}

	/** The price in emeralds. Vehicles without an explicit price cost about a 58th of their mass in kilograms, plus a share for the engine. */
	public static int price(VehicleSpec spec) {
		Integer fixed = PRICES.get(spec.id);
		if (fixed != null) {
			return fixed;
		}
		double raw = spec.mass / 58.0 + spec.torque / 20.0;
		int step = raw >= 64 ? 8 : 2;
		return Math.max(8, (int) Math.round(raw / step) * step);
	}

	/** Every vehicle the dealer can sell: all of the fleet that has an entity type and an item. */
	public static List<VehicleSpec> catalogue() {
		List<VehicleSpec> list = new ArrayList<>();
		for (VehicleSpec spec : VehicleSpec.all()) {
			if (spec.type() != null && spec.item() != null) {
				list.add(spec);
			}
		}
		list.sort(Comparator.comparingInt(Dealership::price));
		return list;
	}

	public static void open(ServerPlayerEntity player, VillagerEntity dealer) {
		ServerPlayNetworking.send(player, new OpenDealerPayload(dealer.getId()));
	}

	/** Using the counter itself opens the list of the nearest dealer. */
	public static void openFromDesk(ServerPlayerEntity player, BlockPos desk) {
		VillagerEntity dealer = player.getServerWorld().getEntitiesByClass(VillagerEntity.class, new Box(desk).expand(8), Village::isDealer).stream()
				.min(Comparator.comparingDouble(candidate -> candidate.squaredDistanceTo(desk.toCenterPos()))).orElse(null);
		if (dealer == null) {
			player.sendMessage(Text.translatable("golfgti.dealer.no_dealer"), true);
		} else {
			open(player, dealer);
		}
	}

	private static void buy(ServerPlayerEntity player, BuyCarPayload payload) {
		ServerWorld world = player.getServerWorld();
		Entity entity = world.getEntityById(payload.dealer());
		if (!(entity instanceof VillagerEntity dealer) || !Village.isDealer(dealer) || !dealer.isAlive() || dealer.isBaby()
				|| player.squaredDistanceTo(dealer) > REACH * REACH) {
			player.sendMessage(Text.translatable("golfgti.dealer.too_far"), true);
			return;
		}
		VehicleSpec spec = catalogue().stream().filter(candidate -> candidate.id.equals(payload.vehicle())).findFirst().orElse(null);
		if (spec == null) {
			return;
		}
		int price = price(spec);
		if (!charge(player, price)) {
			player.sendMessage(Text.translatable("golfgti.dealer.cant_afford", price), true);
			return;
		}
		boolean parked = deliver(player, spec, world, dealer.getBlockPos());
		world.playSound(null, dealer.getBlockPos(), SoundEvents.ENTITY_VILLAGER_YES, SoundCategory.NEUTRAL, 1.0f, 1.0f);
		player.sendMessage(Text.translatable(parked ? "golfgti.dealer.bought" : "golfgti.dealer.bought_item",
				Text.translatable("item.golfgti." + spec.id), price), false);
	}

	/**
	 * Delivers a bought vehicle: the new car is parked on a free spot of the forecourt near {@code near}
	 * (the dealer's position), and the buyer is handed its key. If there is no room it is handed over as
	 * an item instead. Returns true if a car was parked.
	 */
	public static boolean deliver(ServerPlayerEntity buyer, VehicleSpec spec, ServerWorld world, BlockPos near) {
		Vec3 bay = findBay(world, spec, near);
		if (bay == null) {
			buyer.getInventory().offerOrDrop(new ItemStack(spec.item()));
			return false;
		}
		GolfEntity car = spec.type().create(world);
		if (car == null) {
			buyer.getInventory().offerOrDrop(new ItemStack(spec.item()));
			return false;
		}
		car.refreshPositionAndAngles(bay.x, bay.y, bay.z, bay.yaw, 0.0f);
		car.addFuel(spec.tank);

		// HOOK(ownership): make the buyer the owner of the car and hand over its key.
		// Written against what exists today: the owner is the "Owner" entry in the car's saved data and a
		// cut key carries the car's uuid in its custom data (see GolfEntity#useKey). When the final API
		// (GolfEntity#setOwner and a static key helper) is in, replace the next two statements with it.
		setOwner(car, buyer);
		buyer.getInventory().offerOrDrop(cutKey(car));

		world.spawnEntity(car);
		return true;
	}

	private static void setOwner(GolfEntity car, ServerPlayerEntity owner) {
		NbtCompound data = new NbtCompound();
		car.writeNbt(data);
		data.putUuid("Owner", owner.getUuid());
		car.readNbt(data);
	}

	private static ItemStack cutKey(GolfEntity car) {
		ItemStack key = new ItemStack(GolfGti.CAR_KEY);
		NbtComponent.set(DataComponentTypes.CUSTOM_DATA, key, data -> data.putUuid("Car", car.getUuid()));
		key.set(DataComponentTypes.CUSTOM_NAME, Text.translatable("golfgti.msg.key_name", car.getUuid().toString().substring(0, 4).toUpperCase(java.util.Locale.ROOT))
				.styled(style -> style.withItalic(false)));
		return key;
	}

	private record Vec3(double x, double y, double z, float yaw) {
	}

	/** The free spot nearest to the dealer, in the open and at about the dealer's height, with the nose pointing away from him. */
	private static Vec3 findBay(ServerWorld world, VehicleSpec spec, BlockPos near) {
		double half = Math.max(Math.max(spec.nose, spec.tail), spec.width / 2.0) + 0.4;
		List<BlockPos> candidates = new ArrayList<>();
		for (int dx = -BAY_MAX; dx <= BAY_MAX; dx++) {
			for (int dz = -BAY_MAX; dz <= BAY_MAX; dz++) {
				int ring = Math.max(Math.abs(dx), Math.abs(dz));
				if (ring >= BAY_MIN && dx * dx + dz * dz <= BAY_MAX * BAY_MAX) {
					candidates.add(near.add(dx, 0, dz));
				}
			}
		}
		candidates.sort(Comparator.comparingDouble(pos -> pos.getSquaredDistance(near)));
		for (BlockPos column : candidates) {
			int y = world.getTopY(Heightmap.Type.MOTION_BLOCKING_NO_LEAVES, column.getX(), column.getZ());
			if (Math.abs(y - near.getY()) > 3) {
				continue;
			}
			double x = column.getX() + 0.5;
			double z = column.getZ() + 0.5;
			if (!roomFor(world, x, y, z, half, spec.height)) {
				continue;
			}
			float yaw = (float) (Math.round(Math.toDegrees(Math.atan2(-(x - near.getX() - 0.5), z - near.getZ() - 0.5)) / 90.0) * 90.0);
			return new Vec3(x, y, z, MathHelper.wrapDegrees(yaw));
		}
		return null;
	}

	private static boolean roomFor(ServerWorld world, double x, double y, double z, double half, double height) {
		Box box = new Box(x - half, y, z - half, x + half, y + height + 0.2, z + half);
		if (!world.isSpaceEmpty(box) || world.containsFluid(box)
				|| !world.getEntitiesByClass(GolfEntity.class, box.expand(1.0), Entity::isAlive).isEmpty()) {
			return false;
		}
		for (double[] corner : new double[][] {{-half, -half}, {half, -half}, {-half, half}, {half, half}, {0, 0}}) {
			BlockPos below = BlockPos.ofFloored(x + corner[0], y - 1, z + corner[1]);
			if (!world.getBlockState(below).isSideSolidFullSquare(world, below, Direction.UP)) {
				return false;
			}
		}
		return true;
	}

	private static int emeralds(Inventory inventory, Item item) {
		int total = 0;
		for (int i = 0; i < inventory.size(); i++) {
			ItemStack stack = inventory.getStack(i);
			if (stack.isOf(item)) {
				total += stack.getCount();
			}
		}
		return total;
	}

	private static void take(Inventory inventory, Item item, int count) {
		for (int i = 0; i < inventory.size() && count > 0; i++) {
			ItemStack stack = inventory.getStack(i);
			if (stack.isOf(item)) {
				int part = Math.min(count, stack.getCount());
				stack.decrement(part);
				count -= part;
			}
		}
	}

	/** Takes {@code price} emeralds, using emerald blocks first and giving change if a block has to be broken. */
	static boolean charge(ServerPlayerEntity player, int price) {
		Inventory inventory = player.getInventory();
		int blocks = emeralds(inventory, Items.EMERALD_BLOCK);
		int loose = emeralds(inventory, Items.EMERALD);
		if (blocks * 9 + loose < price) {
			return false;
		}
		int useBlocks = Math.min(blocks, price / 9);
		int rest = price - useBlocks * 9;
		int useLoose = Math.min(loose, rest);
		rest -= useLoose;
		int change = 0;
		if (rest > 0) {
			useBlocks++;
			change = 9 - rest;
		}
		take(inventory, Items.EMERALD_BLOCK, useBlocks);
		take(inventory, Items.EMERALD, useLoose);
		if (change > 0) {
			player.getInventory().offerOrDrop(new ItemStack(Items.EMERALD, change));
		}
		return true;
	}
}
