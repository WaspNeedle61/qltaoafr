package dev.golfgti.client.radio;

import dev.golfgti.entity.GolfEntity;
import dev.golfgti.net.RadioPayload;
import java.nio.file.Path;
import java.util.HashMap;
import java.util.ArrayDeque;
import java.util.Arrays;
import java.nio.file.Files;
import java.io.OutputStream;
import java.io.IOException;
import dev.golfgti.net.TrackRequestPayload;
import dev.golfgti.net.TrackChunkPayload;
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
		boolean asked;
	}

	/** Whether the head unit picks the next track at random. */
	public static boolean shuffle;

	// A file on its way to the server for those who lack it, and files on their way here
	private static String uploading;
	private static byte[] upload;
	private static int uploaded;
	private static final Map<String, byte[][]> incoming = new HashMap<>();

	private static final Map<GolfEntity, Playing> playing = new WeakHashMap<>();
	private static KeyBinding openKey;

	private RadioPlayer() {
	}

	public static void register() {
		openKey = KeyBindingHelper.registerKeyBinding(new KeyBinding("key.golfgti.radio", InputUtil.Type.KEYSYM, GLFW.GLFW_KEY_U, "key.categories.golfgti"));
		TrackLibrary.rescan();
		ClientTickEvents.END_CLIENT_TICK.register(RadioPlayer::tick);
		ClientPlayNetworking.registerGlobalReceiver(TrackRequestPayload.ID, (payload, context) -> offer(payload.track()));
		ClientPlayNetworking.registerGlobalReceiver(TrackChunkPayload.ID, (payload, context) -> receive(payload));
	}

	/** Sends a head unit command for the car the player is sitting in. */
	public static void send(String track, int volume, boolean restart) {
		ClientPlayNetworking.send(new RadioPayload(track, volume, restart, -1));
	}

	/** Moves the playing track to a position in seconds. */
	public static void seek(GolfEntity car, float seconds) {
		ClientPlayNetworking.send(new RadioPayload(car.getRadioTrack(), car.getRadioVolume(), false, Math.max(0, Math.round(seconds * 20f))));
	}

	/** The server asks for a track this player chose, for somebody who does not have it. One file goes at a time. */
	private static void offer(String track) {
		if (!wanted.contains(track) && wanted.size() < 8) {
			wanted.add(track);
		}
	}

	private static final ArrayDeque<String> wanted = new ArrayDeque<>();

	private static void startUpload() {
		String track = wanted.poll();
		Path file = track == null ? null : TrackLibrary.find(track);
		try {
			if (file == null || Files.size(file) > (long) TrackChunkPayload.CHUNK * TrackChunkPayload.MAX_CHUNKS) {
				return;
			}
			upload = Files.readAllBytes(file);
			uploading = track;
			uploaded = 0;
		} catch (IOException e) {
			upload = null;
		}
	}

	private static void pump() {
		if (uploading == null) {
			startUpload();
		}
		if (uploading == null) {
			return;
		}
		int count = Math.max(1, (upload.length + TrackChunkPayload.CHUNK - 1) / TrackChunkPayload.CHUNK);
		for (int i = 0; i < 2 && uploaded < count; i++, uploaded++) {
			int from = uploaded * TrackChunkPayload.CHUNK;
			ClientPlayNetworking.send(new TrackChunkPayload(uploading, uploaded, count, Arrays.copyOfRange(upload, from, Math.min(upload.length, from + TrackChunkPayload.CHUNK))));
		}
		if (uploaded >= count) {
			uploading = null;
			upload = null;
		}
	}

	/** A piece of a track somebody nearby is playing; the last piece completes the file in the shared playlist. */
	private static void receive(TrackChunkPayload payload) {
		String track = payload.track();
		if (!TrackLibrary.isSafe(track) || payload.count() < 1 || payload.count() > TrackChunkPayload.MAX_CHUNKS || payload.index() < 0 || payload.index() >= payload.count()) {
			return;
		}
		byte[][] pieces = incoming.computeIfAbsent(track, key -> new byte[payload.count()][]);
		if (pieces.length != payload.count()) {
			incoming.remove(track);
			return;
		}
		pieces[payload.index()] = payload.data();
		for (byte[] piece : pieces) {
			if (piece == null) {
				return;
			}
		}
		incoming.remove(track);
		try {
			Path folder = TrackLibrary.folder().resolve(TrackLibrary.SHARED);
			Files.createDirectories(folder);
			Path file = folder.resolve(TrackLibrary.fileName(track));
			try (OutputStream out = Files.newOutputStream(file)) {
				for (byte[] piece : pieces) {
					out.write(piece);
				}
			}
			TrackLibrary.forget(file);
			TrackLibrary.rescan();
			// Cars that were silent for want of this file get another go
			playing.values().removeIf(state -> state.sound == null && state.track.equals(track));
		} catch (IOException e) {
			// Then that car stays silent here
		}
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
		pump();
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
				} else if (!state.asked && ClientPlayNetworking.canSend(TrackRequestPayload.ID)) {
					state.asked = true;
					ClientPlayNetworking.send(new TrackRequestPayload(car.getId(), track));
				}
				playing.put(car, state);
			} else if (state.sound != null) {
				boolean audible = client.getSoundManager().isPlaying(state.sound);
				state.heard |= audible;
				// When a track ends, the foremost occupant's head unit moves on to the next one
				if (state.heard && !audible && !state.advanced && car.getFirstPassenger() == client.player) {
					state.advanced = true;
					String next = TrackLibrary.neighbour(track, 1, shuffle);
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
