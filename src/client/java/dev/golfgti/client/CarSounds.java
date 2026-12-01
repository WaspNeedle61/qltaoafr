package dev.golfgti.client;

import dev.golfgti.client.config.GolfGtiConfig;
import dev.golfgti.GolfGti;
import dev.golfgti.entity.GolfEntity;
import dev.golfgti.tuning.Tuning;
import java.util.Map;
import java.util.WeakHashMap;
import net.minecraft.client.MinecraftClient;
import net.minecraft.client.sound.MovingSoundInstance;
import net.minecraft.client.sound.SoundInstance;
import net.minecraft.entity.Entity;
import net.minecraft.sound.SoundCategory;
import net.minecraft.sound.SoundEvent;
import net.minecraft.util.math.MathHelper;

/** Looping sounds that follow each car: two crossfaded engine layers, the horn, tyre squeal, wind, loose ground and the drone inside the cabin. */
public final class CarSounds {
	private static final Map<GolfEntity, Loop[]> ACTIVE = new WeakHashMap<>();

	private CarSounds() {
	}

	@FunctionalInterface
	private interface Level {
		float of(GolfEntity car);
	}

	/** What a loop is the sound of; the cabin filters each kind differently. */
	enum Kind {
		ENGINE, HORN, SKID, WIND, GRAVEL, CABIN
	}

	private static float engineLoad(GolfEntity car) {
		if (!car.isEngineRunning()) {
			return 0f;
		}
		// With the silencer hanging off or gone the engine is a good deal louder
		float exhaust = car.isLoose(GolfEntity.L_EXHAUST_LOST) ? 1.7f : car.isLoose(GolfEntity.L_EXHAUST_HANGING) ? 1.3f : 1f;
		return (0.34f + 0.5f * car.getThrottle() + 0.16f * car.getRpm() / car.spec.limitRpm) * exhaust * Tuning.exhaustLoudness(car.getMods());
	}

	private static float horn(GolfEntity car, int fitted) {
		int slot = Tuning.Slot.HORN.of(car.getMods());
		// A stock horn is the one that make of vehicle left the factory with: air horns on the heavy ones
		int sounding = slot != 0 ? slot : car.spec.mass > 3500 || car.spec.tool != dev.golfgti.entity.VehicleSpec.TOOL_NONE ? 2 : "coupe".equals(car.spec.id) ? 1 : 0;
		return car.hasSwitch(GolfEntity.F_HORN) && sounding == fitted ? 1f : 0f;
	}

	private static float blownExhaust(GolfEntity car) {
		return !car.isEngineRunning() ? 0f : car.isLoose(GolfEntity.L_EXHAUST_LOST) ? 1.5f : car.isLoose(GolfEntity.L_EXHAUST_HANGING) ? 0.8f : 0f;
	}

	private static float highMix(GolfEntity car) {
		float x = MathHelper.clamp((car.getRpm() - 2000f) / 1200f, 0f, 1f);
		return x * x * (3 - 2 * x);
	}

	/** How much of the engine reaches the listener as it sounds in the open air: all of it, unless they sit in a closed cabin. */
	private static float outsideShare(GolfEntity car) {
		return CabinAcoustics.listenerCar() == car ? MathHelper.lerp(CabinAcoustics.openness(car), 0.22f, 1f) : 1f;
	}

	private static float cabinDrone(GolfEntity car) {
		if (CabinAcoustics.listenerCar() != car || !car.isOnGround() || car.spec.bike) {
			return 0f;
		}
		float roll = MathHelper.clamp(Math.abs(car.getSpeed()) / 32f, 0f, 1f);
		// Idling, the engine shakes the shell a little too
		float idle = car.isEngineRunning() ? 0.08f + 0.1f * car.getThrottle() : 0f;
		return Math.min(0.85f, (car.surface.loose ? 0.9f : 0.7f) * roll + idle);
	}

	public static void tick(MinecraftClient client) {
		if (client.world == null || client.isPaused() || client.world.getTime() % 10 != 0) {
			return;
		}
		for (Entity entity : client.world.getEntities()) {
			if (!(entity instanceof GolfEntity car)) {
				continue;
			}
			Loop[] loops = ACTIVE.get(car);
			if (loops != null && client.getSoundManager().isPlaying(loops[0])) {
				continue;
			}
			loops = new Loop[] {
					new Loop(car, Kind.ENGINE, GolfGti.ENGINE_LOW, c -> engineLoad(c) * (1 - highMix(c)) * outsideShare(c), c -> c.getRpm() / 1500f),
					new Loop(car, Kind.ENGINE, GolfGti.ENGINE_HIGH, c -> engineLoad(c) * highMix(c) * outsideShare(c), c -> c.getRpm() / 4000f),
					// Inside, the same two layers as they come through the bulkhead
					new Loop(car, Kind.CABIN, GolfGti.ENGINE_LOW_IN, c -> engineLoad(c) * (1 - highMix(c)) * (1f - outsideShare(c)), c -> c.getRpm() / 1500f, 1.5),
					new Loop(car, Kind.CABIN, GolfGti.ENGINE_HIGH_IN, c -> engineLoad(c) * highMix(c) * (1f - outsideShare(c)), c -> c.getRpm() / 4000f, 1.5),
					// With the silencer hanging off or gone the engine barks straight out of the downpipe, unevenly
					new Loop(car, Kind.ENGINE, GolfGti.ENGINE_LOW, c -> blownExhaust(c) * engineLoad(c) * outsideShare(c),
							c -> c.getRpm() / 3000f * (1f + 0.07f * MathHelper.sin(c.age * 2.3f) + 0.05f * MathHelper.sin(c.age * 0.71f))),
					new Loop(car, Kind.HORN, GolfGti.HORN, c -> horn(c, 0), c -> 1f),
					new Loop(car, Kind.HORN, GolfGti.HORN_SPORT, c -> horn(c, 1), c -> 1f),
					new Loop(car, Kind.HORN, GolfGti.HORN_TRUCK, c -> horn(c, 2), c -> 1f),
					new Loop(car, Kind.HORN, GolfGti.HORN_CLASSIC, c -> horn(c, 3), c -> 1f),
					// A turbocharger whistles as it spools up
					new Loop(car, Kind.ENGINE, GolfGti.TURBO_SPOOL, c -> c.isEngineRunning() && Tuning.Slot.TURBO.of(c.getMods()) != 0 ? 0.42f * c.getBoost() * outsideShare(c) + 0.12f * c.getBoost() : 0f,
							c -> (Tuning.Slot.TURBO.of(c.getMods()) == 2 ? 0.6f : 0.75f) + 0.55f * c.getBoost() + 0.2f * c.getRpm() / c.spec.limitRpm),
					// Tyres only squeal on a hard surface
					new Loop(car, Kind.SKID, GolfGti.SKID, c -> !c.surface.loose && c.isOnGround() && (c.hasDriveFlag(GolfEntity.D_SKID) || c.hasDriveFlag(GolfEntity.D_WHEELSPIN)) ? 0.7f : 0f,
							c -> 0.9f + Math.min(0.3f, Math.abs(c.getSpeed()) / 100f)),
					new Loop(car, Kind.WIND, GolfGti.WIND, c -> MathHelper.clamp((Math.abs(c.getSpeed()) - 12f) / 45f, 0f, 0.6f),
							c -> 0.8f + Math.min(0.5f, Math.abs(c.getSpeed()) / 90f)),
					new Loop(car, Kind.GRAVEL, GolfGti.GRAVEL, c -> c.surface.loose && c.isOnGround() ? MathHelper.clamp(Math.abs(c.getSpeed()) / 25f, 0f, 0.7f) : 0f,
							c -> 0.8f + Math.min(0.5f, Math.abs(c.getSpeed()) / 60f)),
					// Tyre roar and body boom, which only those sitting inside hear
					new Loop(car, Kind.CABIN, GolfGti.CABIN, CarSounds::cabinDrone, c -> 0.75f + Math.min(0.6f, Math.abs(c.getSpeed()) / 70f)),
			};
			ACTIVE.put(car, loops);
			for (Loop loop : loops) {
				client.getSoundManager().play(loop);
			}
		}
	}

	static final class Loop extends MovingSoundInstance {
		final GolfEntity car;
		final Kind kind;
		private final double ahead;
		private final Level level;
		private final Level tone;

		Loop(GolfEntity car, Kind kind, SoundEvent event, Level level, Level tone) {
			this(car, kind, event, level, tone, kind == Kind.CABIN || kind == Kind.WIND ? 0.0 : 1.5);
		}

		/** @param ahead how far in front of somebody sitting inside the sound seems to come from */
		Loop(GolfEntity car, Kind kind, SoundEvent event, Level level, Level tone, double ahead) {
			super(event, SoundCategory.NEUTRAL, SoundInstance.createRandom());
			this.car = car;
			this.kind = kind;
			this.ahead = ahead;
			this.level = level;
			this.tone = tone;
			this.repeat = true;
			this.repeatDelay = 0;
			this.volume = 0.0f;
			this.x = car.getX();
			this.y = car.getY();
			this.z = car.getZ();
		}

		@Override
		public void tick() {
			if (this.car.isRemoved()) {
				setDone();
				return;
			}
			Entity listener = MinecraftClient.getInstance().getCameraEntity();
			if (listener != null && listener.getVehicle() == this.car) {
				// For somebody inside, the car is all around: the engine and tyres are ahead, the drone and the wind everywhere
				double yaw = Math.toRadians(this.car.getYaw());
				this.x = listener.getX() - Math.sin(yaw) * this.ahead;
				this.y = listener.getEyeY() - 0.3;
				this.z = listener.getZ() + Math.cos(yaw) * this.ahead;
			} else {
				this.x = this.car.getX();
				this.y = this.car.getY() + 0.8;
				this.z = this.car.getZ();
			}
			float target = this.level.of(this.car);
			this.volume += (target * userVolume() - this.volume) * 0.5f;
			this.pitch = MathHelper.clamp(this.tone.of(this.car), 0.5f, 2.0f);
		}

		/** The player's volume setting: cabin ambience and wind have their own, everything else follows the vehicle slider. */
		private float userVolume() {
			GolfGtiConfig config = GolfGtiConfig.get();
			return (this.kind == Kind.CABIN || this.kind == Kind.WIND ? config.cabinVolume : config.vehicleVolume) / 100f;
		}

		@Override
		public boolean shouldAlwaysPlay() {
			return true;
		}

		@Override
		public boolean canPlay() {
			return !this.car.isRemoved();
		}
	}
}
