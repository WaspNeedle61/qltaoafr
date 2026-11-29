package dev.golfgti.client.radio;

import dev.golfgti.entity.GolfEntity;
import dev.golfgti.net.RadioPayload;
import java.nio.file.Path;
import java.util.Iterator;
import java.util.Map;
import java.util.WeakHashMap;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;
import net.fabricmc.fabric.api.client.keybinding.v1.KeyBindingHelper;
import net.fabricmc.fabric.api.client.networking.v1.ClientPlayNetworking;
import net.minecraft.client.MinecraftClient;
import net.minecraft.client.option.KeyBinding;
import net.minecraft.client.util.InputUtil;
import net.minecraft.entity.Entity;
import org.lwjgl.glfw.GLFW;

/**
 * Plays the head units of the cars around the player. Each car's server-side state names a track; if this
 * computer has a file of that name it is played, otherwise that car stays silent here.
 */
public final class RadioPlayer {
	private static final class Playing {
		RadioSound sound;
		String track;
		int seq;
		boolean heard;
		boolean advanced;
	}

	private static final Map<GolfEntity, Playing> playing = new WeakHashMap<>();
	private static KeyBinding openKey;

	private RadioPlayer() {
	}

	public static void register() {
		openKey = KeyBindingHelper.registerKeyBinding(new KeyBinding("key.golfgti.radio", InputUtil.Type.KEYSYM, GLFW.GLFW_KEY_U, "key.categories.golfgti"));
		TrackLibrary.rescan();
		ClientTickEvents.END_CLIENT_TICK.register(RadioPlayer::tick);
	}

	/** Sends a head unit command for the car the player is sitting in. */
	public static void send(String track, int volume, boolean restart) {
		ClientPlayNetworking.send(new RadioPayload(track, volume, restart));
	}

	private static void tick(MinecraftClient client) {
		if (client.world == null || client.player == null) {
			stopAll(client);
			return;
		}
		while (openKey.wasPressed()) {
			if (client.player.getVehicle() instanceof GolfEntity car && client.currentScreen == null) {
				client.setScreen(new HeadUnitScreen(car));
			}
		}
		if (client.isPaused()) {
			return;
		}

		for (Entity entity : client.world.getEntities()) {
			if (!(entity instanceof GolfEntity car)) {
				continue;
			}
			String track = car.getRadioTrack();
			Playing state = playing.get(car);
			boolean near = client.player.getVehicle() == car || client.player.distanceTo(car) < RadioSound.RANGE * 1.5f;
			if (track.isEmpty() || !near) {
				if (state != null) {
					stop(client, state);
					playing.remove(car);
				}
				continue;
			}
			if (state == null || !state.track.equals(track) || state.seq != car.getRadioSeq()) {
				if (state != null) {
					stop(client, state);
				}
				state = new Playing();
				state.track = track;
				state.seq = car.getRadioSeq();
				Path file = TrackLibrary.find(track);
				if (file != null) {
					state.sound = new RadioSound(car, file);
					client.getSoundManager().play(state.sound);
				}
				playing.put(car, state);
			} else if (state.sound != null) {
				boolean audible = client.getSoundManager().isPlaying(state.sound);
				state.heard |= audible;
				// When a track ends, the foremost occupant's head unit moves on to the next one
				if (state.heard && !audible && !state.advanced && car.getFirstPassenger() == client.player) {
					state.advanced = true;
					String next = TrackLibrary.neighbour(track, 1);
					if (next != null) {
						send(next, car.getRadioVolume(), true);
					}
				}
			}
		}
		for (Iterator<Map.Entry<GolfEntity, Playing>> it = playing.entrySet().iterator(); it.hasNext();) {
			Map.Entry<GolfEntity, Playing> entry = it.next();
			if (entry.getKey().isRemoved() || entry.getKey().getWorld() != client.world) {
				stop(client, entry.getValue());
				it.remove();
			}
		}
	}

	private static void stop(MinecraftClient client, Playing state) {
		if (state.sound != null) {
			client.getSoundManager().stop(state.sound);
		}
	}

	private static void stopAll(MinecraftClient client) {
		for (Playing state : playing.values()) {
			stop(client, state);
		}
		playing.clear();
	}
}
