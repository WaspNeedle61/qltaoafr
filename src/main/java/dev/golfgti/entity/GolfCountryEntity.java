package dev.golfgti.entity;

import dev.golfgti.GolfGti;
import net.minecraft.entity.EntityType;
import net.minecraft.item.Item;
import net.minecraft.world.World;

/**
 * Golf Country: the same car on a raised chassis with four-wheel drive, a bull bar and its spare wheel on the tail.
 * Everything the GTI does it does too; what differs is in {@link GolfEntity#COUNTRY}.
 */
public class GolfCountryEntity extends GolfEntity {
	public static final int DEFAULT_COLOR = 0x2F5E45;

	public GolfCountryEntity(EntityType<? extends GolfEntity> type, World world) {
		super(type, world);
		setDefaultColor(DEFAULT_COLOR);
	}

	@Override
	public Spec spec() {
		return COUNTRY;
	}

	@Override
	protected Item asItem() {
		return GolfGti.GOLF_COUNTRY_ITEM;
	}
}
