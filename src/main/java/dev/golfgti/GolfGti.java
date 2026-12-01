package dev.golfgti;

import dev.golfgti.block.CustomsSignBlock;
import dev.golfgti.block.CustomsWorkbenchBlock;
import dev.golfgti.block.FuelPumpBlock;
import dev.golfgti.block.HeadlightGlowBlock;
import net.minecraft.item.BlockItem;
import net.minecraft.sound.BlockSoundGroup;
import dev.golfgti.entity.DebrisEntity;
import dev.golfgti.entity.GolfEntity;
import dev.golfgti.entity.HitPartEntity;
import dev.golfgti.entity.MachineryRegistry;
import dev.golfgti.entity.VehicleSpec;
import dev.golfgti.item.GolfItem;
import dev.golfgti.net.CarActionPayload;
import dev.golfgti.net.CarImpactPayload;
import dev.golfgti.net.CarStatePayload;
import dev.golfgti.net.CrashFxPayload;
import dev.golfgti.net.RadioPayload;
import dev.golfgti.net.SmashPayload;
import dev.golfgti.net.TrackChunkPayload;
import dev.golfgti.net.TrackRequestPayload;
import dev.golfgti.net.OpenCustomsPayload;
import dev.golfgti.net.TunePayload;
import dev.golfgti.tuning.Customs;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import java.util.ArrayList;
import java.util.List;
import net.fabricmc.api.ModInitializer;
import net.fabricmc.fabric.api.itemgroup.v1.FabricItemGroup;
import net.fabricmc.fabric.api.networking.v1.PayloadTypeRegistry;
import net.fabricmc.fabric.api.networking.v1.ServerPlayNetworking;
import net.fabricmc.fabric.api.particle.v1.FabricParticleTypes;
import net.minecraft.block.AbstractBlock;
import net.minecraft.block.Block;
import net.minecraft.block.piston.PistonBehavior;
import net.minecraft.entity.EntityType;
import net.minecraft.entity.SpawnGroup;
import net.minecraft.entity.damage.DamageType;
import net.minecraft.item.Item;
import net.minecraft.item.ItemGroup;
import net.minecraft.item.ItemStack;
import net.minecraft.particle.SimpleParticleType;
import net.minecraft.registry.Registries;
import net.minecraft.registry.Registry;
import net.minecraft.registry.RegistryKey;
import net.minecraft.registry.RegistryKeys;
import net.minecraft.sound.SoundEvent;
import net.minecraft.text.Text;
import net.minecraft.util.Identifier;

public class GolfGti implements ModInitializer {
	public static final String MOD_ID = "golfgti";

	public static Identifier id(String path) {
		return Identifier.of(MOD_ID, path);
	}

	public static final EntityType<GolfEntity> GOLF = Registry.register(Registries.ENTITY_TYPE, id("golf_gti"),
			EntityType.Builder.<GolfEntity>create(GolfEntity::new, SpawnGroup.MISC)
					.dimensions(1.9f, 1.6f)
					.maxTrackingRange(10)
					.trackingTickInterval(2)
					.build("golf_gti"));

	/** A panel or wheel torn off a car in a crash. */
	public static final EntityType<DebrisEntity> DEBRIS = Registry.register(Registries.ENTITY_TYPE, id("debris"),
			EntityType.Builder.<DebrisEntity>create(DebrisEntity::new, SpawnGroup.MISC)
					.dimensions(0.7f, 0.4f)
					.maxTrackingRange(8)
					.trackingTickInterval(2)
					.build("debris"));

	/** One cell of a long vehicle's hit area. */
	public static final EntityType<HitPartEntity> HIT_PART = Registry.register(Registries.ENTITY_TYPE, id("hit_part"),
			EntityType.Builder.<HitPartEntity>create(HitPartEntity::new, SpawnGroup.MISC)
					.dimensions(1f, 1f)
					.maxTrackingRange(10)
					.trackingTickInterval(20)
					.disableSummon()
					.makeFireImmune()
					.build("hit_part"));

	public static final Block HEADLIGHT_GLOW = Registry.register(Registries.BLOCK, id("headlight_glow"),
			new HeadlightGlowBlock(AbstractBlock.Settings.create()
					.replaceable()
					.noCollision()
					.dropsNothing()
					.nonOpaque()
					.noBlockBreakParticles()
					.pistonBehavior(PistonBehavior.DESTROY)
					.luminance(state -> 15)));

	public static final Item GOLF_ITEM = Registry.register(Registries.ITEM, id("golf_gti"), new GolfItem(VehicleSpec.GOLF, new Item.Settings().maxCount(1)));
	/** The rest of the fleet: the items that park them, in the order of data/golfgti/fleet.json. */
	public static final List<Item> FLEET_ITEMS = registerFleet();
	public static final Item FUEL_CANISTER = Registry.register(Registries.ITEM, id("fuel_canister"), new Item(new Item.Settings().maxCount(16)));
	/** Cut to a car by using it on one; after that it locks and unlocks that car. */
	public static final Item CAR_KEY = Registry.register(Registries.ITEM, id("car_key"), new Item(new Item.Settings().maxCount(1)));
	public static final Item OWNERS_MANUAL = Registry.register(Registries.ITEM, id("owners_manual"), new dev.golfgti.item.ManualItem(new Item.Settings().maxCount(1)));
	public static final Item JACK = Registry.register(Registries.ITEM, id("jack"), new Item(new Item.Settings().maxCount(1)));
	public static final Item SPARE_WHEEL = Registry.register(Registries.ITEM, id("spare_wheel"), new Item(new Item.Settings().maxCount(4)));
	public static final Item TYRE_SET = Registry.register(Registries.ITEM, id("tyre_set"), new Item(new Item.Settings().maxCount(4)));
	public static final Item BRAKE_PADS = Registry.register(Registries.ITEM, id("brake_pads"), new Item(new Item.Settings().maxCount(16)));
	public static final Item COOLANT = Registry.register(Registries.ITEM, id("coolant"), new Item(new Item.Settings().maxCount(16)));
	public static final Block FUEL_PUMP = Registry.register(Registries.BLOCK, id("fuel_pump"),
			new FuelPumpBlock(AbstractBlock.Settings.create().strength(3.5f).requiresTool().sounds(BlockSoundGroup.METAL)));
	public static final Item FUEL_PUMP_ITEM = Registry.register(Registries.ITEM, id("fuel_pump"), new BlockItem(FUEL_PUMP, new Item.Settings()));

	/** The customs workshop: the tool chest that takes the orders, the floor of its bay and the sign over the door. */
	public static final Block CUSTOMS_WORKBENCH = Registry.register(Registries.BLOCK, id("customs_workbench"),
			new CustomsWorkbenchBlock(AbstractBlock.Settings.create().strength(3.5f).requiresTool().nonOpaque().sounds(BlockSoundGroup.METAL)));
	public static final Item CUSTOMS_WORKBENCH_ITEM = Registry.register(Registries.ITEM, id("customs_workbench"), new BlockItem(CUSTOMS_WORKBENCH, new Item.Settings()));
	public static final Block CUSTOMS_FLOOR = Registry.register(Registries.BLOCK, id("customs_floor"),
			new Block(AbstractBlock.Settings.create().strength(2.5f, 6f).requiresTool().sounds(BlockSoundGroup.NETHERITE)));
	public static final Item CUSTOMS_FLOOR_ITEM = Registry.register(Registries.ITEM, id("customs_floor"), new BlockItem(CUSTOMS_FLOOR, new Item.Settings()));
	/** Laid across a track: a vehicle that crosses it starts its lap, and finishes the one it was on. */
	public static final Block TIMING_LINE = Registry.register(Registries.BLOCK, id("timing_line"),
			new Block(AbstractBlock.Settings.create().strength(1.8f).requiresTool().sounds(BlockSoundGroup.STONE)));
	public static final Item TIMING_LINE_ITEM = Registry.register(Registries.ITEM, id("timing_line"), new BlockItem(TIMING_LINE, new Item.Settings()));
	/** Laid across a track part of the way round: gives a split time, and shows that the lap was driven in full. */
	public static final Block TIMING_SECTOR = Registry.register(Registries.BLOCK, id("timing_sector"),
			new Block(AbstractBlock.Settings.create().strength(1.8f).requiresTool().sounds(BlockSoundGroup.STONE)));
	public static final Item TIMING_SECTOR_ITEM = Registry.register(Registries.ITEM, id("timing_sector"), new BlockItem(TIMING_SECTOR, new Item.Settings()));
	public static final Block CUSTOMS_SIGN = Registry.register(Registries.BLOCK, id("customs_sign"),
			new CustomsSignBlock(AbstractBlock.Settings.create().strength(1.0f).nonOpaque().noCollision().luminance(state -> 13).sounds(BlockSoundGroup.GLASS)));
	public static final Item CUSTOMS_SIGN_ITEM = Registry.register(Registries.ITEM, id("customs_sign"), new BlockItem(CUSTOMS_SIGN, new Item.Settings()));

	public static final SoundEvent ENGINE_LOW = sound("engine_low");
	public static final SoundEvent ENGINE_HIGH = sound("engine_high");
	public static final SoundEvent ENGINE_LOW_IN = sound("engine_low_in");
	public static final SoundEvent ENGINE_HIGH_IN = sound("engine_high_in");
	public static final SoundEvent STARTER = sound("starter");
	public static final SoundEvent HORN = sound("horn");
	public static final SoundEvent BLINKER_ON = sound("blinker_on");
	public static final SoundEvent BLINKER_OFF = sound("blinker_off");
	public static final SoundEvent SKID = sound("skid");
	public static final SoundEvent CRASH = sound("crash");
	public static final SoundEvent SHIFT = sound("shift");
	public static final SoundEvent DOOR = sound("door");
	public static final SoundEvent SWITCH = sound("switch");
	public static final SoundEvent STALL = sound("stall");
	public static final SoundEvent GRIND = sound("grind");
	public static final SoundEvent BELT = sound("belt");
	public static final SoundEvent SCRAPE = sound("scrape");
	public static final SoundEvent BURST = sound("burst");
	public static final SoundEvent WIND = sound("wind");
	public static final SoundEvent GRAVEL = sound("gravel");
	public static final SoundEvent CABIN = sound("cabin");
	/** Carrier for the head unit: the audio itself is streamed from the listener's own track files. */
	public static final SoundEvent RADIO = sound("radio");

	public static final SoundEvent CUSTOMS_OPEN = sound("customs_open");
	public static final SoundEvent CUSTOMS_CLOSE = sound("customs_close");
	public static final SoundEvent CUSTOMS_NAV = sound("customs_nav");
	public static final SoundEvent CUSTOMS_SELECT = sound("customs_select");
	public static final SoundEvent CUSTOMS_BACK = sound("customs_back");
	public static final SoundEvent CUSTOMS_BUY = sound("customs_buy");
	public static final SoundEvent CUSTOMS_DENY = sound("customs_deny");
	public static final SoundEvent CUSTOMS_SPRAY = sound("customs_spray");
	public static final SoundEvent CUSTOMS_WRENCH = sound("customs_wrench");
	public static final SoundEvent CUSTOMS_RATCHET = sound("customs_ratchet");
	public static final SoundEvent CUSTOMS_WELD = sound("customs_weld");
	public static final SoundEvent CUSTOMS_LIFT = sound("customs_lift");
	public static final SoundEvent CUSTOMS_DYNO = sound("customs_dyno");
	public static final SoundEvent CUSTOMS_NEON = sound("customs_neon");
	public static final SoundEvent CUSTOMS_AMBIENCE = sound("customs_ambience");
	public static final SoundEvent TURBO_SPOOL = sound("turbo_spool");
	public static final SoundEvent TURBO_BLOWOFF = sound("turbo_blowoff");
	public static final SoundEvent EXHAUST_POP = sound("exhaust_pop");
	public static final SoundEvent HORN_SPORT = sound("horn_sport");
	public static final SoundEvent HORN_TRUCK = sound("horn_truck");
	public static final SoundEvent HORN_CLASSIC = sound("horn_classic");
	public static final SoundEvent AIR_BRAKE = sound("air_brake");

	public static final SimpleParticleType EXHAUST = Registry.register(Registries.PARTICLE_TYPE, id("exhaust"), FabricParticleTypes.simple());
	public static final SimpleParticleType TIRE_SMOKE = Registry.register(Registries.PARTICLE_TYPE, id("tire_smoke"), FabricParticleTypes.simple());

	/** Shards of metal and glass and sparks; only ever spawned by the client's crash effects. */
	public static final SimpleParticleType SHARD = Registry.register(Registries.PARTICLE_TYPE, id("shard"), FabricParticleTypes.simple());

	public static final RegistryKey<DamageType> RUN_OVER = RegistryKey.of(RegistryKeys.DAMAGE_TYPE, id("run_over"));

	public static final ItemGroup GROUP = Registry.register(Registries.ITEM_GROUP, id("main"), FabricItemGroup.builder()
			.displayName(Text.translatable("itemGroup.golfgti.main"))
			.icon(() -> new ItemStack(GOLF_ITEM))
			.entries((context, entries) -> {
				entries.add(GOLF_ITEM);
				FLEET_ITEMS.forEach(entries::add);
				entries.add(FUEL_CANISTER);
				entries.add(FUEL_PUMP_ITEM);
				entries.add(CUSTOMS_WORKBENCH_ITEM);
				entries.add(CUSTOMS_FLOOR_ITEM);
				entries.add(CUSTOMS_SIGN_ITEM);
				entries.add(TIMING_LINE_ITEM);
				entries.add(TIMING_SECTOR_ITEM);
				entries.add(CAR_KEY);
				entries.add(OWNERS_MANUAL);
				entries.add(JACK);
				entries.add(SPARE_WHEEL);
				entries.add(TYRE_SET);
				entries.add(BRAKE_PADS);
				entries.add(COOLANT);
				entries.add(MachineryRegistry.TOW_ROPE);
				entries.add(MachineryRegistry.TRAILER_ITEM);
			})
			.build());

	private static List<Item> registerFleet() {
		VehicleSpec.GOLF.bind(GOLF, GOLF_ITEM);
		List<Item> items = new ArrayList<>();
		for (VehicleSpec spec : VehicleSpec.all()) {
			if (spec == VehicleSpec.GOLF) {
				continue;
			}
			EntityType<GolfEntity> type = Registry.register(Registries.ENTITY_TYPE, id(spec.id),
					EntityType.Builder.<GolfEntity>create(GolfEntity::new, SpawnGroup.MISC)
							.dimensions(spec.width, spec.height)
							.maxTrackingRange(10)
							.trackingTickInterval(2)
							.build(spec.id));
			Item item = Registry.register(Registries.ITEM, id(spec.id), new GolfItem(spec, new Item.Settings().maxCount(1)));
			spec.bind(type, item);
			items.add(item);
		}
		return List.copyOf(items);
	}

	private static SoundEvent sound(String name) {
		Identifier id = id(name);
		return Registry.register(Registries.SOUND_EVENT, id, SoundEvent.of(id));
	}

	@Override
	public void onInitialize() {
		MachineryRegistry.init();
		PayloadTypeRegistry.playC2S().register(CarStatePayload.ID, CarStatePayload.CODEC);
		PayloadTypeRegistry.playC2S().register(CarActionPayload.ID, CarActionPayload.CODEC);
		PayloadTypeRegistry.playC2S().register(CarImpactPayload.ID, CarImpactPayload.CODEC);
		PayloadTypeRegistry.playS2C().register(CrashFxPayload.ID, CrashFxPayload.CODEC);
		PayloadTypeRegistry.playC2S().register(RadioPayload.ID, RadioPayload.CODEC);
		PayloadTypeRegistry.playC2S().register(SmashPayload.ID, SmashPayload.CODEC);
		PayloadTypeRegistry.playC2S().register(TrackRequestPayload.ID, TrackRequestPayload.CODEC);
		PayloadTypeRegistry.playS2C().register(TrackRequestPayload.ID, TrackRequestPayload.CODEC);
		PayloadTypeRegistry.playC2S().register(TrackChunkPayload.ID, TrackChunkPayload.CODEC);
		PayloadTypeRegistry.playS2C().register(TrackChunkPayload.ID, TrackChunkPayload.CODEC);
		PayloadTypeRegistry.playC2S().register(TunePayload.ID, TunePayload.CODEC);
		PayloadTypeRegistry.playS2C().register(OpenCustomsPayload.ID, OpenCustomsPayload.CODEC);
		ServerPlayNetworking.registerGlobalReceiver(TunePayload.ID, (payload, context) -> Customs.order(context.player(), payload));
		ServerPlayNetworking.registerGlobalReceiver(TrackRequestPayload.ID, (payload, context) -> TrackRelay.request(context.player(), payload));
		ServerPlayNetworking.registerGlobalReceiver(TrackChunkPayload.ID, (payload, context) -> TrackRelay.receive(context.player(), payload));
		ServerTickEvents.END_SERVER_TICK.register(TrackRelay::tick);
		ServerTickEvents.END_SERVER_TICK.register(ManualGiver::tick);

		// Only the player in the driver's seat may steer the car's state.
		ServerPlayNetworking.registerGlobalReceiver(CarStatePayload.ID, (payload, context) -> {
			if (context.player().getVehicle() instanceof GolfEntity car && car.getControllingPassenger() == context.player()) {
				car.applyDriverState(payload);
			}
		});
		ServerPlayNetworking.registerGlobalReceiver(CarImpactPayload.ID, (payload, context) -> {
			if (context.player().getVehicle() instanceof GolfEntity car && car.getControllingPassenger() == context.player()) {
				car.applyDriverImpact(payload);
			}
		});
		// Anybody sitting in the car can reach the head unit
		ServerPlayNetworking.registerGlobalReceiver(RadioPayload.ID, (payload, context) -> {
			if (context.player().getVehicle() instanceof GolfEntity car) {
				car.setRadio(payload.track(), payload.volume(), payload.restart(), payload.position(), context.player().getUuid());
			}
		});
		ServerPlayNetworking.registerGlobalReceiver(SmashPayload.ID, (payload, context) -> {
			if (context.player().getVehicle() instanceof GolfEntity car && car.getControllingPassenger() == context.player()) {
				car.smashFromDriver(payload.pos(), context.player());
			}
		});
		ServerPlayNetworking.registerGlobalReceiver(CarActionPayload.ID, (payload, context) -> {
			if (!(context.player().getVehicle() instanceof GolfEntity car)) {
				return;
			}
			if (payload.action() == CarActionPayload.SEATBELT) {
				car.toggleBelt(context.player());
			} else if (car.getControllingPassenger() == context.player()) {
				car.handleAction(payload.action(), context.player());
			}
		});
	}
}
