package dev.golfgti.item;

import dev.golfgti.GolfGti;
import dev.golfgti.entity.GolfEntity;
import java.util.List;
import net.minecraft.item.Item;
import net.minecraft.item.ItemStack;
import net.minecraft.item.ItemUsageContext;
import net.minecraft.item.tooltip.TooltipType;
import net.minecraft.server.world.ServerWorld;
import net.minecraft.text.Text;
import net.minecraft.util.ActionResult;
import net.minecraft.util.Formatting;
import net.minecraft.util.math.Vec3d;
import net.minecraft.world.World;
import net.minecraft.world.event.GameEvent;

public class GolfItem extends Item {
	public GolfItem(Settings settings) {
		super(settings);
	}

	@Override
	public ActionResult useOnBlock(ItemUsageContext context) {
		World world = context.getWorld();
		if (!(world instanceof ServerWorld)) {
			return ActionResult.SUCCESS;
		}
		Vec3d pos = context.getHitPos();
		GolfEntity car = new GolfEntity(GolfGti.GOLF, world);
		car.refreshPositionAndAngles(pos.x, pos.y, pos.z, context.getPlayerYaw(), 0.0f);
		if (!world.isSpaceEmpty(car, car.getBoundingBox())) {
			return ActionResult.FAIL;
		}
		world.spawnEntity(car);
		world.emitGameEvent(context.getPlayer(), GameEvent.ENTITY_PLACE, pos);
		if (context.getPlayer() == null || !context.getPlayer().getAbilities().creativeMode) {
			context.getStack().decrement(1);
		}
		return ActionResult.CONSUME;
	}

	@Override
	public void appendTooltip(ItemStack stack, TooltipContext context, List<Text> tooltip, TooltipType type) {
		tooltip.add(Text.translatable("item.golfgti.golf_gti.tooltip.1").formatted(Formatting.GRAY));
		tooltip.add(Text.translatable("item.golfgti.golf_gti.tooltip.2").formatted(Formatting.DARK_GRAY));
	}
}
