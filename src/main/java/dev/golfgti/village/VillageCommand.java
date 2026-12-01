package dev.golfgti.village;

import com.mojang.brigadier.CommandDispatcher;
import com.mojang.brigadier.arguments.IntegerArgumentType;
import com.mojang.brigadier.builder.LiteralArgumentBuilder;
import com.mojang.brigadier.builder.RequiredArgumentBuilder;
import com.mojang.brigadier.exceptions.SimpleCommandExceptionType;
import dev.golfgti.GolfGti;
import dev.golfgti.entity.VehicleSpec;
import java.util.List;
import net.minecraft.block.Blocks;
import net.minecraft.command.CommandSource;
import net.minecraft.entity.passive.VillagerEntity;
import net.minecraft.registry.RegistryKey;
import net.minecraft.registry.RegistryKeys;
import net.minecraft.server.command.CommandManager;
import net.minecraft.server.command.ServerCommandSource;
import net.minecraft.server.network.ServerPlayerEntity;
import net.minecraft.server.world.ServerWorld;
import net.minecraft.structure.StructurePlacementData;
import net.minecraft.structure.StructureTemplate;
import net.minecraft.text.Text;
import net.minecraft.util.BlockRotation;
import net.minecraft.util.math.BlockBox;
import net.minecraft.util.math.BlockPos;
import net.minecraft.util.math.Direction;
import net.minecraft.world.poi.PointOfInterestStorage;
import net.minecraft.world.poi.PointOfInterestType;

/**
 * {@code /golfgti village <dealership|customs> <type>} puts a building where the player stands, street side
 * towards the player, for testing; {@code /golfgti village census [radius]} counts the buildings' workstations
 * in the loaded part of the world around the player.
 */
final class VillageCommand {
	private static final SimpleCommandExceptionType MISSING = new SimpleCommandExceptionType(Text.literal("No such structure template"));

	private VillageCommand() {
	}

	static void register(CommandDispatcher<ServerCommandSource> dispatcher) {
		LiteralArgumentBuilder<ServerCommandSource> village = CommandManager.literal("village").requires(source -> source.hasPermissionLevel(2));
		for (String building : Village.BUILDINGS) {
			LiteralArgumentBuilder<ServerCommandSource> node = CommandManager.literal(building);
			for (String type : Village.TYPES) {
				node.then(CommandManager.literal(type).executes(context -> place(context.getSource(), building, type)));
			}
			village.then(node);
		}
		village.then(CommandManager.literal("census")
				.executes(context -> census(context.getSource(), 96))
				.then(RequiredArgumentBuilder.<ServerCommandSource, Integer>argument("radius", IntegerArgumentType.integer(8, 512))
						.executes(context -> census(context.getSource(), IntegerArgumentType.getInteger(context, "radius")))));
		dispatcher.register(CommandManager.literal("golfgti").then(village));
	}

	private static int place(ServerCommandSource source, String building, String type) throws com.mojang.brigadier.exceptions.CommandSyntaxException {
		ServerPlayerEntity player = source.getPlayerOrThrow();
		ServerWorld world = source.getWorld();
		StructureTemplate template = world.getStructureTemplateManager().getTemplate(GolfGti.id("village/" + type + "/" + building)).orElseThrow(MISSING::create);
		Direction facing = player.getHorizontalFacing();
		// The templates are built with the street to the west and the building towards the east
		BlockRotation rotation = switch (facing) {
			case SOUTH -> BlockRotation.CLOCKWISE_90;
			case WEST -> BlockRotation.CLOCKWISE_180;
			case NORTH -> BlockRotation.COUNTERCLOCKWISE_90;
			default -> BlockRotation.NONE;
		};
		StructurePlacementData data = new StructurePlacementData().setRotation(rotation).setIgnoreEntities(false);
		BlockPos entrance = StructureTemplate.transform(data, new BlockPos(0, 1, 6));
		BlockPos front = player.getBlockPos().offset(facing, 2);
		BlockPos origin = new BlockPos(front.getX() - entrance.getX(), player.getBlockY() - 1, front.getZ() - entrance.getZ());
		template.place(world, origin, origin, data, world.getRandom(), 2);
		for (StructureTemplate.StructureBlockInfo info : template.getInfosForBlock(origin, data, Blocks.JIGSAW, true)) {
			world.setBlockState(info.pos(), Blocks.AIR.getDefaultState(), 2);
		}
		source.sendFeedback(() -> Text.literal("Placed " + building + " (" + type + ") at " + player.getBlockPos().toShortString()), true);
		return 1;
	}

	private static int census(ServerCommandSource source, int radius) {
		ServerWorld world = source.getWorld();
		BlockPos centre = BlockPos.ofFloored(source.getPosition());
		PointOfInterestStorage storage = world.getPointOfInterestStorage();
		long desks = storage.getInSquare(type -> type.matchesKey(poi("dealer")), centre, radius, PointOfInterestStorage.OccupationStatus.ANY).count();
		long benches = storage.getInSquare(type -> type.matchesKey(poi("mechanic")), centre, radius, PointOfInterestStorage.OccupationStatus.ANY).count();
		List<VillagerEntity> villagers = world.getEntitiesByClass(VillagerEntity.class, new net.minecraft.util.math.Box(centre).expand(radius), v -> true);
		long dealers = villagers.stream().filter(Village::isDealer).count();
		long mechanics = villagers.stream().filter(v -> v.getVillagerData().getProfession() == Village.MECHANIC).count();
		source.sendFeedback(() -> Text.literal("Within " + radius + " blocks: " + desks + " dealer desks, " + benches + " customs workbenches, "
				+ dealers + " dealers, " + mechanics + " mechanics"), false);
		return (int) (desks + benches);
	}

	private static RegistryKey<PointOfInterestType> poi(String name) {
		return RegistryKey.of(RegistryKeys.POINT_OF_INTEREST_TYPE, GolfGti.id(name));
	}
}
