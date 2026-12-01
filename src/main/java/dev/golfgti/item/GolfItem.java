package dev.golfgti.item;

import dev.golfgti.entity.GolfEntity;
import dev.golfgti.entity.VehicleSpec;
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

/** Parks one vehicle of the fleet where it is used. */
public class GolfItem extends Item {
	private final VehicleSpec spec;

	public GolfItem(VehicleSpec spec, Settings settings) {
		super(settings);
		this.spec = spec;
	}

	@Override
	public ActionResult useOnBlock(ItemUsageContext context) {
		World world = context.getWorld();
		if (!(world instanceof ServerWorld)) {
			return ActionResult.SUCCESS;
		}
		Vec3d pos = context.getHitPos();
		GolfEntity car = new GolfEntity(this.spec.type(), world);
		car.refreshPositionAndAngles(pos.x, pos.y, pos.z, context.getPlayerYaw(), 0.0f);
		if (!world.isSpaceEmpty(car, car.getBoundingBox())) {
			return ActionResult.FAIL;
		}
		if (context.getPlayer() instanceof net.minecraft.server.network.ServerPlayerEntity placer) {
			// Whoever puts a vehicle down owns it
			car.setOwner(placer);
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
		tooltip.add(Text.translatable("item.golfgti." + this.spec.id + ".tooltip.1").formatted(Formatting.GRAY));
		tooltip.add(Text.translatable("item.golfgti.golf_gti.tooltip.2").formatted(Formatting.DARK_GRAY));
	}
}
