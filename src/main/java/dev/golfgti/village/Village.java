package dev.golfgti.village;

import com.mojang.datafixers.util.Pair;
import dev.golfgti.GolfGti;
import dev.golfgti.block.DealerDeskBlock;
import dev.golfgti.mixin.StructurePoolAccessor;
import java.util.ArrayList;
import java.util.List;
import net.fabricmc.fabric.api.command.v2.CommandRegistrationCallback;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents;
import net.fabricmc.fabric.api.event.player.UseEntityCallback;
import net.fabricmc.fabric.api.object.builder.v1.trade.TradeOfferHelper;
import net.fabricmc.fabric.api.object.builder.v1.villager.VillagerProfessionBuilder;
import net.fabricmc.fabric.api.object.builder.v1.world.poi.PointOfInterestHelper;
import net.minecraft.block.AbstractBlock;
import net.minecraft.block.Block;
import net.minecraft.entity.passive.VillagerEntity;
import net.minecraft.item.BlockItem;
import net.minecraft.item.Item;
import net.minecraft.item.ItemStack;
import net.minecraft.item.Items;
import net.minecraft.registry.Registries;
import net.minecraft.registry.Registry;
import net.minecraft.registry.RegistryKey;
import net.minecraft.registry.RegistryKeys;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.network.ServerPlayerEntity;
import net.minecraft.sound.BlockSoundGroup;
import net.minecraft.sound.SoundEvents;
import net.minecraft.structure.pool.StructurePool;
import net.minecraft.structure.pool.StructurePoolElement;
import net.minecraft.util.ActionResult;
import net.minecraft.util.Hand;
import net.minecraft.util.Identifier;
import net.minecraft.village.TradeOffer;
import net.minecraft.village.TradedItem;
import net.minecraft.village.VillagerProfession;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * The car dealership and the Golf Customs workshop in the villages: the two jobs (a dealer, who sells the
 * fleet, and a mechanic, who sells workshop supplies), their workstations, and the injection of the two
 * buildings into the vanilla house pools of all five village types.
 */
public final class Village {
	static final Logger LOGGER = LoggerFactory.getLogger("golfgti/village");
	/** The village types the buildings are made for: their directory under data/golfgti/structure/village. */
	public static final String[] TYPES = {"plains", "desert", "savanna", "snowy", "taiga"};
	public static final String[] BUILDINGS = {"dealership", "customs"};
	/** Weight in a house pool whose vanilla entries add up to about 70 to 90. */
	public static final int WEIGHT = 4;

	public static final Block DEALER_DESK = Registry.register(Registries.BLOCK, GolfGti.id("dealer_desk"),
			new DealerDeskBlock(AbstractBlock.Settings.create().strength(2.5f).sounds(BlockSoundGroup.WOOD)));
	public static final Item DEALER_DESK_ITEM = Registry.register(Registries.ITEM, GolfGti.id("dealer_desk"), new BlockItem(DEALER_DESK, new Item.Settings()));

	private static final Identifier DEALER_ID = GolfGti.id("dealer");
	private static final Identifier MECHANIC_ID = GolfGti.id("mechanic");
	static {
		PointOfInterestHelper.register(DEALER_ID, 1, 1, DEALER_DESK);
		PointOfInterestHelper.register(MECHANIC_ID, 1, 1, GolfGti.CUSTOMS_WORKBENCH);
	}
	public static final VillagerProfession DEALER = Registry.register(Registries.VILLAGER_PROFESSION, DEALER_ID,
			VillagerProfessionBuilder.create().id(DEALER_ID).workstation(RegistryKey.of(RegistryKeys.POINT_OF_INTEREST_TYPE, DEALER_ID))
					.workSound(SoundEvents.ENTITY_VILLAGER_WORK_CARTOGRAPHER).build());
	public static final VillagerProfession MECHANIC = Registry.register(Registries.VILLAGER_PROFESSION, MECHANIC_ID,
			VillagerProfessionBuilder.create().id(MECHANIC_ID).workstation(RegistryKey.of(RegistryKeys.POINT_OF_INTEREST_TYPE, MECHANIC_ID))
					.workSound(SoundEvents.ENTITY_VILLAGER_WORK_TOOLSMITH).build());

	private Village() {
	}

	public static void init() {
		Dealership.init();
		ServerLifecycleEvents.SERVER_STARTING.register(Village::injectIntoPools);
		CommandRegistrationCallback.EVENT.register((dispatcher, registryAccess, environment) -> VillageCommand.register(dispatcher));
		UseEntityCallback.EVENT.register((player, world, hand, entity, hit) -> {
			if (!(entity instanceof VillagerEntity villager) || !isDealer(villager) || player.isSpectator() || villager.isBaby()) {
				return ActionResult.PASS;
			}
			if (hand == Hand.MAIN_HAND && !world.isClient && player instanceof ServerPlayerEntity server) {
				Dealership.open(server, villager);
			}
			return ActionResult.SUCCESS;
		});
		registerMechanicTrades();
	}

	public static boolean isDealer(VillagerEntity villager) {
		return villager.getVillagerData().getProfession() == DEALER;
	}

	/** Adds both buildings to the vanilla house pool of each village type. A pool that is missing (another mod removed it) is skipped. */
	private static void injectIntoPools(MinecraftServer server) {
		Registry<StructurePool> pools = server.getRegistryManager().get(RegistryKeys.TEMPLATE_POOL);
		for (String type : TYPES) {
			StructurePool pool = pools.get(Identifier.ofVanilla("village/" + type + "/houses"));
			if (pool == null) {
				LOGGER.warn("No house pool for village type {}: dealership and customs not added", type);
				continue;
			}
			StructurePoolAccessor access = (StructurePoolAccessor) pool;
			List<Pair<StructurePoolElement, Integer>> counts = new ArrayList<>(access.golfgti$getElementCounts());
			for (String building : BUILDINGS) {
				String location = GolfGti.id("village/" + type + "/" + building).toString();
				if (counts.stream().anyMatch(pair -> pair.getFirst().toString().contains(location))) {
					continue;
				}
				StructurePoolElement element = StructurePoolElement.ofLegacySingle(location).apply(StructurePool.Projection.RIGID);
				counts.add(Pair.of(element, WEIGHT));
				for (int i = 0; i < WEIGHT; i++) {
					access.golfgti$getElements().add(element);
				}
			}
			access.golfgti$setElementCounts(counts);
			LOGGER.info("Added the dealership and the Golf Customs workshop to village/{}/houses (weight {} each)", type, WEIGHT);
		}
	}

	/** The mechanic sells workshop supplies; he starts at level 1 and offers more as he is traded with. */
	private static void registerMechanicTrades() {
		TradeOfferHelper.registerVillagerOffers(MECHANIC, 1, factories -> {
			factories.add((entity, random) -> sell(4, GolfGti.FUEL_CANISTER, 2, 16, 2));
			factories.add((entity, random) -> sell(8, GolfGti.SPARE_WHEEL, 1, 8, 3));
		});
		TradeOfferHelper.registerVillagerOffers(MECHANIC, 2, factories -> {
			factories.add((entity, random) -> sell(6, GolfGti.BRAKE_PADS, 2, 12, 5));
			factories.add((entity, random) -> sell(4, GolfGti.COOLANT, 2, 12, 5));
		});
		TradeOfferHelper.registerVillagerOffers(MECHANIC, 3, factories -> {
			factories.add((entity, random) -> sell(14, GolfGti.TYRE_SET, 1, 8, 10));
			factories.add((entity, random) -> sell(10, GolfGti.JACK, 1, 4, 10));
		});
		TradeOfferHelper.registerVillagerOffers(MECHANIC, 4, factories -> {
			factories.add((entity, random) -> sell(24, GolfGti.FUEL_PUMP_ITEM, 1, 3, 15));
			factories.add((entity, random) -> sell(32, GolfGti.CUSTOMS_WORKBENCH_ITEM, 1, 3, 15));
		});
		TradeOfferHelper.registerVillagerOffers(MECHANIC, 5, factories ->
				factories.add((entity, random) -> sell(16, GolfGti.CUSTOMS_SIGN_ITEM, 1, 3, 30)));
	}

	private static TradeOffer sell(int emeralds, Item item, int count, int maxUses, int xp) {
		return new TradeOffer(new TradedItem(Items.EMERALD, emeralds), new ItemStack(item, count), maxUses, xp, 0.05f);
	}
}
