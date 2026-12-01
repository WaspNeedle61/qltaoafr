package dev.golfgti.block;

import com.mojang.serialization.MapCodec;
import net.minecraft.block.Block;
import net.minecraft.block.BlockState;
import net.minecraft.block.HorizontalFacingBlock;
import net.minecraft.block.ShapeContext;
import net.minecraft.item.ItemPlacementContext;
import net.minecraft.state.StateManager;
import net.minecraft.util.math.BlockPos;
import net.minecraft.util.math.Direction;
import net.minecraft.util.shape.VoxelShape;
import net.minecraft.world.BlockView;

/** The workshop's neon sign: a lit panel that hangs flat on the wall behind it. */
public class CustomsSignBlock extends HorizontalFacingBlock {
	public static final MapCodec<CustomsSignBlock> CODEC = createCodec(CustomsSignBlock::new);
	private static final VoxelShape NORTH = Block.createCuboidShape(0, 2, 13, 16, 14, 16);
	private static final VoxelShape SOUTH = Block.createCuboidShape(0, 2, 0, 16, 14, 3);
	private static final VoxelShape WEST = Block.createCuboidShape(13, 2, 0, 16, 14, 16);
	private static final VoxelShape EAST = Block.createCuboidShape(0, 2, 0, 3, 14, 16);

	public CustomsSignBlock(Settings settings) {
		super(settings);
		setDefaultState(getDefaultState().with(FACING, Direction.NORTH));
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
		Direction side = context.getSide();
		return getDefaultState().with(FACING, side.getAxis().isHorizontal() ? side : context.getHorizontalPlayerFacing().getOpposite());
	}

	@Override
	protected VoxelShape getOutlineShape(BlockState state, BlockView world, BlockPos pos, ShapeContext context) {
		return switch (state.get(FACING)) {
			case SOUTH -> SOUTH;
			case WEST -> WEST;
			case EAST -> EAST;
			default -> NORTH;
		};
	}
}
