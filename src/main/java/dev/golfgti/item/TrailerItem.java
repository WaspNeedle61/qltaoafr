package dev.golfgti.item;

import dev.golfgti.entity.MachineryRegistry;
import dev.golfgti.entity.TrailerEntity;
import net.minecraft.item.Item;
import net.minecraft.item.ItemUsageContext;
import net.minecraft.server.world.ServerWorld;
import net.minecraft.util.ActionResult;
import net.minecraft.util.math.Vec3d;
import net.minecraft.world.World;
import net.minecraft.world.event.GameEvent;

/** Parks a car trailer where it is used, drawbar towards the player. */
public class TrailerItem extends Item {
	public TrailerItem(Settings settings) {
		super(settings);
	}

	@Override
	public ActionResult useOnBlock(ItemUsageContext context) {
		World world = context.getWorld();
		if (!(world instanceof ServerWorld)) {
			return ActionResult.SUCCESS;
		}
		Vec3d pos = context.getHitPos();
		TrailerEntity trailer = new TrailerEntity(MachineryRegistry.CAR_TRAILER, world);
		trailer.refreshPositionAndAngles(pos.x, pos.y, pos.z, context.getPlayerYaw(), 0.0f);
		world.spawnEntity(trailer);
		world.emitGameEvent(context.getPlayer(), GameEvent.ENTITY_PLACE, pos);
		if (context.getPlayer() == null || !context.getPlayer().getAbilities().creativeMode) {
			context.getStack().decrement(1);
		}
		return ActionResult.CONSUME;
	}
}
