package dev.golfgti.client.radio;

import dev.golfgti.client.config.GolfGtiConfig;
import dev.golfgti.GolfGti;
import dev.golfgti.entity.GolfEntity;
import java.io.IOException;
import java.nio.file.Path;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CompletionException;
import net.minecraft.client.MinecraftClient;
import net.minecraft.client.sound.AudioStream;
import net.minecraft.client.sound.MovingSoundInstance;
import net.minecraft.client.sound.SoundInstance;
import net.minecraft.client.sound.SoundLoader;
import net.minecraft.entity.Entity;
import net.minecraft.sound.SoundCategory;
import net.minecraft.util.Identifier;
import net.minecraft.util.Util;
import net.minecraft.util.math.MathHelper;

/**
 * One track playing on one car's head unit, streamed from a file in the listener's own tracks folder. The sound
 * is not positioned in the world, so stereo files stay stereo; how loud it is follows from where the listener is.
 */
public class RadioSound extends MovingSoundInstance {
	/** Beyond this many blocks the stereo cannot be heard from outside the car. */
	public static final float RANGE = 28f;

	private final GolfEntity car;
	private final Path file;
	private final String track;
	private final int seq;
	private final float from;

	public RadioSound(GolfEntity car, Path file) {
		super(GolfGti.RADIO, SoundCategory.RECORDS, SoundInstance.createRandom());
		this.car = car;
		this.file = file;
		this.track = car.getRadioTrack();
		this.seq = car.getRadioSeq();
		// With nobody aboard to move it on, a stereo left playing goes round and round its one track
		this.from = car.hasPassengers() ? Math.max(0f, car.getRadioPosition() / 20f) : 0f;
		this.repeat = false;
		this.relative = true;
		this.attenuationType = SoundInstance.AttenuationType.NONE;
		this.volume = loudness();
	}

	public GolfEntity car() {
		return this.car;
	}

	private float loudness() {
		float level = this.car.getRadioVolume() / (float) GolfEntity.RADIO_MAX_VOLUME * GolfGtiConfig.get().radioVolume / 100f;
		Entity listener = MinecraftClient.getInstance().getCameraEntity();
		if (listener == null) {
			return 0f;
		}
		if (listener.getVehicle() == this.car) {
			return level;
		}
		// From outside: muffled by the bodywork, fading with distance
		float near = MathHelper.clamp(1f - listener.distanceTo(this.car) / RANGE, 0f, 1f);
		return level * 0.55f * near * near;
	}

	@Override
	public void tick() {
		if (this.car.isRemoved() || !this.track.equals(this.car.getRadioTrack()) || this.seq != this.car.getRadioSeq()) {
			setDone();
			return;
		}
		this.volume = loudness();
	}

	@Override
	public boolean shouldAlwaysPlay() {
		// Keeps playing while silent, so that walking back into earshot does not restart the track
		return true;
	}

	@Override
	public CompletableFuture<AudioStream> getAudioStream(SoundLoader loader, Identifier id, boolean repeatInstantly) {
		return CompletableFuture.supplyAsync(() -> {
			try {
				return TrackLibrary.open(this.file, this.from);
			} catch (IOException e) {
				throw new CompletionException(e);
			}
		}, Util.getMainWorkerExecutor());
	}
}
