package dev.golfgti.block;

import com.mojang.serialization.MapCodec;
import dev.golfgti.entity.GolfEntity;
import java.util.Comparator;
import net.minecraft.block.Block;
import net.minecraft.block.BlockState;
import net.minecraft.block.HorizontalFacingBlock;
import net.minecraft.entity.Entity;
import net.minecraft.entity.player.PlayerEntity;
import net.minecraft.item.ItemPlacementContext;
import net.minecraft.sound.SoundCategory;
import net.minecraft.sound.SoundEvents;
import net.minecraft.state.StateManager;
import net.minecraft.text.Text;
import net.minecraft.util.ActionResult;
import net.minecraft.util.hit.BlockHitResult;
import net.minecraft.util.math.BlockPos;
import net.minecraft.util.math.Box;
import net.minecraft.world.World;

/** A petrol pump: using it puts fuel into the nearest car parked beside it, a few litres at a time. */
public class FuelPumpBlock extends HorizontalFacingBlock {
	public static final MapCodec<FuelPumpBlock> CODEC = createCodec(FuelPumpBlock::new);
	private static final double HOSE = 4.5;
	private static final float LITRES = 5f;

	public FuelPumpBlock(Settings settings) {
		super(settings);
		setDefaultState(getDefaultState().with(FACING, net.minecraft.util.math.Direction.NORTH));
	}

	@Override
	protected MapCodec<? extends HorizontalFacingBlock> getCodec() {
		return CODEC;
	}

	@Override
	protected void appendProperties(StateManager.Builder<Block, BlockState> builder) {
		builder.add(FACING);
	}

	@Override
	public BlockState getPlacementState(ItemPlacementContext context) {
		return getDefaultState().with(FACING, context.getHorizontalPlayerFacing().getOpposite());
	}

	@Override
	protected ActionResult onUse(BlockState state, World world, BlockPos pos, PlayerEntity player, BlockHitResult hit) {
		if (world.isClient) {
			return ActionResult.SUCCESS;
		}
		GolfEntity car = world.getEntitiesByClass(GolfEntity.class, new Box(pos).expand(HOSE), Entity::isAlive).stream()
				.min(Comparator.comparingDouble(candidate -> candidate.squaredDistanceTo(pos.toCenterPos()))).orElse(null);
		if (car == null) {
			player.sendMessage(Text.translatable("golfgti.msg.pump_no_car"), true);
		} else if (!car.canAccess(player)) {
			player.sendMessage(Text.translatable("golfgti.msg.is_locked"), true);
		} else if (car.isEngineRunning()) {
			player.sendMessage(Text.translatable("golfgti.msg.pump_engine"), true);
		} else if (car.addFuel(LITRES)) {
			world.playSound(null, pos, SoundEvents.ITEM_BUCKET_EMPTY, SoundCategory.BLOCKS, 0.7f, 1.3f);
			player.sendMessage(Text.translatable("golfgti.msg.fuel", Math.round(car.getFuel()), Math.round(car.spec.tank)), true);
		} else {
			player.sendMessage(Text.translatable("golfgti.msg.pump_full"), true);
		}
		return ActionResult.CONSUME;
	}
}
