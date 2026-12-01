package dev.golfgti.tuning;

import java.util.Map;
import dev.golfgti.GolfGti;
import dev.golfgti.block.CustomsWorkbenchBlock;
import dev.golfgti.entity.GolfEntity;
import dev.golfgti.net.TunePayload;
import net.minecraft.item.Items;
import net.minecraft.server.network.ServerPlayerEntity;
import net.minecraft.sound.SoundCategory;
import net.minecraft.sound.SoundEvent;
import net.minecraft.text.Text;

/** The workshop's till: checks an order against the car, the bay and the customer's emeralds, and fits or mends what was paid for. */
public final class Customs {
	private Customs() {
	}

	public static int emeralds(ServerPlayerEntity player) {
		return player.getInventory().count(Items.EMERALD);
	}

	public static void order(ServerPlayerEntity player, TunePayload order) {
		if (!(player.getWorld().getEntityById(order.car()) instanceof GolfEntity car) || !Tuning.fits(car.spec) || !car.isAlive()
				|| car.squaredDistanceTo(player) > 16 * 16 || !CustomsWorkbenchBlock.inBay(player.getWorld(), car) || !car.canAccess(player)) {
			player.sendMessage(Text.translatable("golfgti.msg.customs_no_car"), true);
			return;
		}
		int price;
		Tuning.Slot slot = null;
		Tuning.Preset preset = null;
		boolean repair = order.slot() == TunePayload.REPAIR;
		if (repair) {
			price = car.repairCost();
			if (price == 0 || car.isBroken(GolfEntity.P_FIRE)) {
				return;
			}
		} else if (order.slot() == TunePayload.PAINT) {
			if ((order.option() & 0xFFFFFF) == car.getFittedColor()) {
				return;
			}
			price = Tuning.PAINT_PRICE;
		} else if (order.slot() == TunePayload.PRESET) {
			if (order.option() < 0 || order.option() >= Tuning.PRESETS.size()) {
				return;
			}
			preset = Tuning.PRESETS.get(order.option());
			if (!preset.offered(car.spec) || preset.apply(car.spec, car.getFittedMods()) == car.getFittedMods()) {
				return;
			}
			price = preset.price(car.spec, car.getFittedMods());
		} else if (order.slot() >= 0 && order.slot() < Tuning.Slot.ALL.length) {
			slot = Tuning.Slot.ALL[order.slot()];
			if (order.option() < 0 || order.option() >= Tuning.options(car.spec, slot) || slot.of(car.getFittedMods()) == order.option()) {
				return;
			}
			price = Tuning.price(car.spec, slot, order.option());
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
		if (repair) {
			car.workshopRepair();
			work = Tuning.Work.WRENCH;
			// Panels are beaten out and welded while the wheels go back on
			player.getWorld().playSound(null, car.getX(), car.getY() + 0.8, car.getZ(), GolfGti.CUSTOMS_WELD, SoundCategory.BLOCKS, 0.8f, 1.0f);
		} else if (preset != null) {
			for (Map.Entry<Tuning.Slot, Integer> part : preset.parts(car.spec).entrySet()) {
				car.fit(part.getKey(), part.getValue());
			}
			work = Tuning.Work.WRENCH;
		} else if (slot == null) {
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
