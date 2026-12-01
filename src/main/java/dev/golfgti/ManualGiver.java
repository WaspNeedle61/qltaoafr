package dev.golfgti;

import dev.golfgti.entity.GolfEntity;
import net.minecraft.item.ItemStack;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.network.ServerPlayerEntity;
import net.minecraft.text.Text;

/** Hands every player one owner's manual the first time they sit in a vehicle (remembered as a player tag). */
public final class ManualGiver {
	private static final String TAG = "golfgti_manual_given";

	private ManualGiver() {
	}

	public static void tick(MinecraftServer server) {
		if (server.getTicks() % 40 != 0) {
			return;
		}
		for (ServerPlayerEntity player : server.getPlayerManager().getPlayerList()) {
			if (player.getVehicle() instanceof GolfEntity && !player.getCommandTags().contains(TAG)) {
				player.addCommandTag(TAG);
				ItemStack book = new ItemStack(GolfGti.OWNERS_MANUAL);
				if (!player.getInventory().insertStack(book)) {
					player.dropItem(book, false);
				}
				player.sendMessage(Text.translatable("golfgti.msg.manual_given"), true);
			}
		}
	}
}
