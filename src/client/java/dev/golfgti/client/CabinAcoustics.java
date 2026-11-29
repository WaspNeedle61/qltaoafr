package dev.golfgti.client;

import dev.golfgti.GolfGti;
import dev.golfgti.client.radio.RadioSound;
import dev.golfgti.entity.GolfEntity;
import java.util.Set;
import net.minecraft.client.MinecraftClient;
import net.minecraft.client.sound.SoundInstance;
import net.minecraft.entity.Entity;
import net.minecraft.sound.SoundCategory;
import net.minecraft.util.Identifier;
import net.minecraft.util.math.MathHelper;
import org.lwjgl.openal.AL10;
import org.lwjgl.openal.ALC10;
import org.lwjgl.openal.EXTEfx;

/**
 * What the bodywork does to sound. Sitting inside with the doors shut and the glass in, the engine, the tyres and
 * the world outside lose their treble and come through as a dull drone, while the switches and the stereo stay
 * clear; from outside it is the stereo that is muffled. Done with one low-pass filter per playing sound.
 */
public final class CabinAcoustics {
	/** Filter strengths are rounded to this many steps; the top step means no filter at all. */
	public static final int STEPS = 16;

	/** Sounds made inside the cabin, which the bodywork does not stand in the way of. */
	private static final Set<String> INTERIOR = Set.of("blinker_on", "blinker_off", "switch", "shift", "grind", "belt");

	// Only touched on the sound thread
	private static final int[] FILTERS = new int[STEPS];
	private static int filtersEpoch = -1;
	private static Boolean supported;
	private static volatile int epoch;

	private CabinAcoustics() {
	}

	/** The car whose cabin the player is listening from, or null when on foot or watching from the outside camera. */
	public static GolfEntity listenerCar() {
		MinecraftClient client = MinecraftClient.getInstance();
		Entity listener = client.getCameraEntity();
		return listener != null && listener.getVehicle() instanceof GolfEntity car && client.options.getPerspective().isFirstPerson() ? car : null;
	}

	/** How far the cabin is open to the outside: 0 with everything shut and whole, 1 for a bare shell. */
	public static float openness(GolfEntity car) {
		if (car.getChar() > 0.5f) {
			return 1f;
		}
		float roof = car.getZoneDamage(GolfEntity.Z_ROOF);
		float open = 0f;
		// Missing panes, by the same measure the renderer uses to leave them out
		open += Math.max(car.getZoneDamage(GolfEntity.Z_FRONT_L), car.getZoneDamage(GolfEntity.Z_FRONT_R)) > 0.9f || roof > 0.5f ? 0.3f : 0f;
		open += Math.max(car.getZoneDamage(GolfEntity.Z_REAR_L), car.getZoneDamage(GolfEntity.Z_REAR_R)) > 0.9f || roof > 0.5f ? 0.2f : 0f;
		open += car.getZoneDamage(GolfEntity.Z_SIDE_L) > 0.8f || roof > 0.4f ? 0.25f : 0f;
		open += car.getZoneDamage(GolfEntity.Z_SIDE_R) > 0.8f || roof > 0.4f ? 0.25f : 0f;
		for (int door : new int[] {GolfEntity.P_DOOR_L, GolfEntity.P_DOOR_R, GolfEntity.P_HATCH}) {
			open += car.isBroken(door) ? 0.35f : 0f;
		}
		for (int door : new int[] {GolfEntity.L_DOOR_L, GolfEntity.L_DOOR_R, GolfEntity.L_HATCH}) {
			open += car.isLoose(door) ? 0.12f : 0f;
		}
		return Math.min(1f, open);
	}

	/** The share of its treble (0..1) that a sound keeps on its way to the listener. */
	public static float treble(SoundInstance sound) {
		GolfEntity cabin = listenerCar();
		if (sound instanceof RadioSound radio) {
			// Heard from outside, a car stereo is mostly bass coming through the panels
			return radio.car() == cabin ? 1f : MathHelper.lerp(openness(radio.car()), 0.08f, 1f) * outside(cabin);
		}
		if (sound instanceof CarSounds.Loop loop && loop.car == cabin) {
			float kept = switch (loop.kind) {
				// An open throttle lets the induction roar into the cabin
				case ENGINE -> 0.14f + 0.2f * cabin.getThrottle();
				case WIND -> 0.4f;
				case CABIN -> 1f;
				default -> 0.25f;
			};
			return MathHelper.lerp(openness(cabin), kept, 1f);
		}
		if (cabin == null || sound.isRelative()) {
			return 1f;
		}
		SoundCategory category = sound.getCategory();
		if (category == SoundCategory.MASTER || category == SoundCategory.MUSIC || category == SoundCategory.VOICE) {
			return 1f;
		}
		Identifier id = sound.getId();
		if (GolfGti.MOD_ID.equals(id.getNamespace()) && INTERIOR.contains(id.getPath())) {
			return 1f;
		}
		return outside(cabin);
	}

	private static float outside(GolfEntity cabin) {
		return cabin == null ? 1f : MathHelper.lerp(openness(cabin), 0.2f, 1f);
	}

	public static int step(SoundInstance sound) {
		return Math.round(MathHelper.clamp(treble(sound), 0f, 1f) * STEPS);
	}

	/** The sound engine has been shut down, and its filters with it. */
	public static void reset() {
		epoch++;
	}

	/** Sound thread only: puts the filter for a step on an OpenAL source, or takes it off again. */
	public static void apply(int source, int step) {
		if (supported == null) {
			long device = ALC10.alcGetContextsDevice(ALC10.alcGetCurrentContext());
			supported = device != 0L && ALC10.alcIsExtensionPresent(device, "ALC_EXT_EFX");
		}
		if (!supported) {
			return;
		}
		if (filtersEpoch != epoch) {
			filtersEpoch = epoch;
			java.util.Arrays.fill(FILTERS, 0);
		}
		int filter = EXTEfx.AL_FILTER_NULL;
		if (step < STEPS) {
			if (FILTERS[step] == 0) {
				float kept = step / (float) STEPS;
				FILTERS[step] = EXTEfx.alGenFilters();
				EXTEfx.alFilteri(FILTERS[step], EXTEfx.AL_FILTER_TYPE, EXTEfx.AL_FILTER_LOWPASS);
				// A little of the level goes with the treble, as it does through a closed door
				EXTEfx.alFilterf(FILTERS[step], EXTEfx.AL_LOWPASS_GAIN, 0.75f + 0.25f * kept);
				EXTEfx.alFilterf(FILTERS[step], EXTEfx.AL_LOWPASS_GAINHF, Math.max(0.02f, kept * kept));
			}
			filter = FILTERS[step];
		}
		AL10.alSourcei(source, EXTEfx.AL_DIRECT_FILTER, filter);
		AL10.alGetError();
	}
}
