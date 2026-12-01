package dev.golfgti.entity;

import dev.golfgti.GolfGti;
import dev.golfgti.item.TrailerItem;
import net.minecraft.entity.EntityType;
import net.minecraft.entity.SpawnGroup;
import net.minecraft.item.Item;
import net.minecraft.registry.Registries;
import net.minecraft.registry.Registry;

/** Items and entities added with the heavy machinery; loaded from the mod initialiser. */
public final class MachineryRegistry {
	public static final Item TOW_ROPE = Registry.register(Registries.ITEM, GolfGti.id("tow_rope"), new Item(new Item.Settings().maxCount(1)));
	public static final EntityType<TrailerEntity> CAR_TRAILER = Registry.register(Registries.ENTITY_TYPE, GolfGti.id("car_trailer"),
			EntityType.Builder.<TrailerEntity>create(TrailerEntity::new, SpawnGroup.MISC)
					.dimensions(3.0f, 1.0f)
					.maxTrackingRange(10)
					.trackingTickInterval(1)
					.build("car_trailer"));
	public static final Item TRAILER_ITEM = Registry.register(Registries.ITEM, GolfGti.id("car_trailer"), new TrailerItem(new Item.Settings().maxCount(1)));

	private MachineryRegistry() {
	}

	public static void init() {
	}
}
