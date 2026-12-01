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
import net.minecraft.world.RaycastContext;
import net.minecraft.util.hit.HitResult;
import net.minecraft.util.hit.BlockHitResult;
import net.minecraft.util.math.Vec3d;
import org.lwjgl.openal.AL11;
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
		if (car.getChar() > 0.5f || car.spec.bike) {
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
		// A window wound down lets about as much in as one that is broken
		open += car.hasSwitch(GolfEntity.F_WINDOW_L) ? 0.25f : 0f;
		open += car.hasSwitch(GolfEntity.F_WINDOW_R) ? 0.25f : 0f;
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

	// ------------------------------------------------------------------ rooms

	/** Added to a sound's filter step when it is to echo. */
	public static final int ECHO = 64;
	private static final int RAYS = 12;
	private static float room;
	private static float roomSize;
	private static volatile int roomSent = -1;
	// Sound thread
	private static int reverbEffect;
	private static int reverbSlot;

	/** Whether a sound is one of the car's, which are the ones that echo under a roof. */
	public static boolean echoes(SoundInstance sound) {
		return room > 0.05f && (sound instanceof CarSounds.Loop || sound instanceof RadioSound || GolfGti.MOD_ID.equals(sound.getId().getNamespace()));
	}

	/**
	 * Client thread, a few times a second: feels out the space around the listener. Under a ceiling and with walls
	 * most of the way round, as in a tunnel or a garage, the car's sounds come back off them.
	 */
	public static void listen(MinecraftClient client) {
		Entity listener = client.getCameraEntity();
		if (client.world == null || listener == null || client.world.getTime() % 5 != 0) {
			return;
		}
		Vec3d ear = listener.getEyePos();
		float walls = 0f;
		float reach = 0f;
		for (int i = 0; i < RAYS; i++) {
			double angle = Math.PI * 2 * i / RAYS;
			double distance = hit(client, listener, ear, new Vec3d(Math.cos(angle) * 16, 1.5, Math.sin(angle) * 16));
			if (distance < 16) {
				walls += 1f / RAYS;
				reach += (float) distance / RAYS;
			}
		}
		double ceiling = hit(client, listener, ear, new Vec3d(0, 14, 0));
		float target = ceiling < 14 ? MathHelper.clamp((walls - 0.3f) / 0.4f, 0f, 1f) : 0f;
		// Sitting in a closed car, less of the echo gets in
		GolfEntity cabin = listenerCar();
		if (cabin != null) {
			target *= MathHelper.lerp(openness(cabin), 0.45f, 1f);
		}
		room += (target - room) * 0.35f;
		roomSize += (MathHelper.clamp((reach + (float) Math.min(ceiling, 14)) / 14f, 0.2f, 1.5f) - roomSize) * 0.35f;
	}

	private static double hit(MinecraftClient client, Entity listener, Vec3d from, Vec3d ray) {
		BlockHitResult result = client.world.raycast(new RaycastContext(from, from.add(ray), RaycastContext.ShapeType.COLLIDER, RaycastContext.FluidHandling.NONE, listener));
		return result.getType() == HitResult.Type.MISS ? Double.MAX_VALUE : result.getPos().distanceTo(from);
	}

	/** The room as a number that changes when the echo should; -1 while nothing needs telling to the sound thread. */
	public static int roomChange() {
		int now = Math.round(room * 20) << 8 | Math.round(roomSize * 10);
		if (now == roomSent) {
			return -1;
		}
		roomSent = now;
		return now;
	}

	/** Sound thread: sets up the echo for the room measured on the client thread. */
	public static void tuneRoom(int change) {
		if (!supported()) {
			return;
		}
		float level = (change >> 8) / 20f;
		float size = (change & 255) / 10f;
		if (reverbSlot == 0) {
			reverbEffect = EXTEfx.alGenEffects();
			EXTEfx.alEffecti(reverbEffect, EXTEfx.AL_EFFECT_TYPE, EXTEfx.AL_EFFECT_REVERB);
			reverbSlot = EXTEfx.alGenAuxiliaryEffectSlots();
		}
		EXTEfx.alEffectf(reverbEffect, EXTEfx.AL_REVERB_DECAY_TIME, 0.6f + 2.2f * size);
		EXTEfx.alEffectf(reverbEffect, EXTEfx.AL_REVERB_GAIN, 0.32f);
		EXTEfx.alEffectf(reverbEffect, EXTEfx.AL_REVERB_GAINHF, 0.6f);
		EXTEfx.alEffectf(reverbEffect, EXTEfx.AL_REVERB_REFLECTIONS_DELAY, Math.min(0.3f, 0.02f * size * 4f));
		EXTEfx.alEffectf(reverbEffect, EXTEfx.AL_REVERB_LATE_REVERB_GAIN, 1.6f);
		EXTEfx.alAuxiliaryEffectSloti(reverbSlot, EXTEfx.AL_EFFECTSLOT_EFFECT, reverbEffect);
		EXTEfx.alAuxiliaryEffectSlotf(reverbSlot, EXTEfx.AL_EFFECTSLOT_GAIN, MathHelper.clamp(level, 0f, 1f));
		AL10.alGetError();
	}

	private static boolean supported() {
		if (supported == null) {
			long context = ALC10.alcGetCurrentContext();
			if (context == 0L) {
				// The sound engine is not up yet
				return false;
			}
			long device = ALC10.alcGetContextsDevice(context);
			supported = device != 0L && ALC10.alcIsExtensionPresent(device, "ALC_EXT_EFX");
		}
		return supported;
	}

	/** The sound engine has been shut down, and its filters with it. */
	public static void reset() {
		epoch++;
	}

	/** Sound thread only: puts the filter for a step on an OpenAL source, or takes it off again. */
	public static void apply(int source, int step) {
		if (!supported()) {
			return;
		}
		if (filtersEpoch != epoch) {
			filtersEpoch = epoch;
			java.util.Arrays.fill(FILTERS, 0);
			reverbSlot = 0;
		}
		boolean echo = (step & ECHO) != 0;
		step &= ECHO - 1;
		if (echo && reverbSlot == 0 && roomSent >= 0) {
			// The engine has been restarted since the room was last set up
			tuneRoom(roomSent);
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
		AL11.alSource3i(source, EXTEfx.AL_AUXILIARY_SEND_FILTER, echo && reverbSlot != 0 ? reverbSlot : EXTEfx.AL_EFFECTSLOT_NULL, 0, EXTEfx.AL_FILTER_NULL);
		AL10.alGetError();
	}
}
