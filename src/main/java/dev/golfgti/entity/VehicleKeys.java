package dev.golfgti.entity;

import dev.golfgti.GolfGti;
import java.util.Locale;
import java.util.UUID;
import net.minecraft.component.DataComponentTypes;
import net.minecraft.component.type.NbtComponent;
import net.minecraft.entity.player.PlayerEntity;
import net.minecraft.item.ItemStack;
import net.minecraft.text.Text;

/** Car keys: an item whose data names the one lock it turns. A blank key has no data and is cut by using it on a car. */
public final class VehicleKeys {
	/** The data tag holding the key id of the vehicle the key was cut for. */
	public static final String TAG = "Car";

	private VehicleKeys() {
	}

	/** The key id a key was cut for, or null for a blank (or for anything that is not a key). */
	public static UUID keyId(ItemStack key) {
		if (!key.isOf(GolfGti.CAR_KEY)) {
			return null;
		}
		var data = key.getOrDefault(DataComponentTypes.CUSTOM_DATA, NbtComponent.DEFAULT).copyNbt();
		return data.containsUuid(TAG) ? data.getUuid(TAG) : null;
	}

	/** Cuts a key, blank or not, for this lock. */
	public static void bind(ItemStack key, UUID keyId) {
		NbtComponent.set(DataComponentTypes.CUSTOM_DATA, key, data -> data.putUuid(TAG, keyId));
		key.set(DataComponentTypes.CUSTOM_NAME, Text.translatable("golfgti.msg.key_name", keyId.toString().substring(0, 4).toUpperCase(Locale.ROOT))
				.styled(style -> style.withItalic(false)));
	}

	/** Whether anything in the player's hands or pockets turns this lock. */
	public static boolean holds(PlayerEntity player, UUID keyId) {
		if (keyId.equals(keyId(player.getOffHandStack()))) {
			return true;
		}
		for (ItemStack stack : player.getInventory().main) {
			if (keyId.equals(keyId(stack))) {
				return true;
			}
		}
		return false;
	}
}
