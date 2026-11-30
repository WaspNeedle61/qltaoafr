package dev.golfgti.tuning;

import dev.golfgti.GolfGti;
import dev.golfgti.block.CustomsWorkbenchBlock;
import dev.golfgti.entity.GolfEntity;
import dev.golfgti.entity.VehicleSpec;
import dev.golfgti.net.TunePayload;
import net.minecraft.item.Items;
import net.minecraft.server.network.ServerPlayerEntity;
import net.minecraft.sound.SoundCategory;
import net.minecraft.sound.SoundEvent;
import net.minecraft.text.Text;

/** The workshop's till: checks an order against the car, the bay and the customer's emeralds, and fits what was paid for. */
public final class Customs {
	private Customs() {
	}

	public static int emeralds(ServerPlayerEntity player) {
		return player.getInventory().count(Items.EMERALD);
	}

	public static void order(ServerPlayerEntity player, TunePayload order) {
		if (!(player.getWorld().getEntityById(order.car()) instanceof GolfEntity car) || car.spec != VehicleSpec.GOLF || !car.isAlive()
				|| car.squaredDistanceTo(player) > 16 * 16 || !CustomsWorkbenchBlock.inBay(player.getWorld(), car)) {
			player.sendMessage(Text.translatable("golfgti.msg.customs_no_car"), true);
			return;
		}
		int price;
		Tuning.Slot slot = null;
		if (order.slot() == TunePayload.PAINT) {
			if ((order.option() & 0xFFFFFF) == car.getFittedColor()) {
				return;
			}
			price = Tuning.PAINT_PRICE;
		} else if (order.slot() >= 0 && order.slot() < Tuning.Slot.ALL.length) {
			slot = Tuning.Slot.ALL[order.slot()];
			if (order.option() < 0 || order.option() >= slot.options() || slot.of(car.getFittedMods()) == order.option()) {
				return;
			}
			price = slot.price(order.option());
		} else {
			return;
		}
		if (!player.getAbilities().creativeMode) {
			if (emeralds(player) < price) {
				player.sendMessage(Text.translatable("golfgti.msg.customs_short", price), true);
				return;
			}
			player.getInventory().remove(stack -> stack.isOf(Items.EMERALD), price, player.playerScreenHandler.getCraftingInput());
		}
		Tuning.Work work;
		if (slot == null) {
			car.respray(order.option());
			work = Tuning.Work.SPRAY;
		} else {
			car.fit(slot, order.option());
			work = slot.work;
		}
		SoundEvent sound = switch (work) {
			case SPRAY -> GolfGti.CUSTOMS_SPRAY;
			case WELD -> GolfGti.CUSTOMS_WELD;
			case WRENCH -> GolfGti.CUSTOMS_WRENCH;
			case RATCHET -> GolfGti.CUSTOMS_RATCHET;
			case DYNO -> GolfGti.CUSTOMS_DYNO;
			case NEON -> GolfGti.CUSTOMS_NEON;
		};
		player.getWorld().playSound(null, car.getX(), car.getY() + 0.8, car.getZ(), sound, SoundCategory.BLOCKS, 0.9f, 1.0f);
	}
}
