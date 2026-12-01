package dev.golfgti.entity;

import dev.golfgti.GolfGti;
import net.minecraft.item.Item;
import net.minecraft.registry.Registries;
import net.minecraft.registry.Registry;

/** Items and entities added with the heavy machinery; loaded from the mod initialiser. */
public final class MachineryRegistry {
	public static final Item TOW_ROPE = Registry.register(Registries.ITEM, GolfGti.id("tow_rope"), new Item(new Item.Settings().maxCount(1)));

	private MachineryRegistry() {
	}

	public static void init() {
	}
}
