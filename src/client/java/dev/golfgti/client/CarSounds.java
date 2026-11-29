package dev.golfgti.client;

import dev.golfgti.GolfGti;
import dev.golfgti.entity.GolfEntity;
import java.util.Map;
import java.util.WeakHashMap;
import net.minecraft.client.MinecraftClient;
import net.minecraft.client.sound.MovingSoundInstance;
import net.minecraft.client.sound.SoundInstance;
import net.minecraft.entity.Entity;
import net.minecraft.sound.SoundCategory;
import net.minecraft.sound.SoundEvent;
import net.minecraft.util.math.MathHelper;

/** Looping sounds that follow each car: two crossfaded engine layers, the horn and tyre squeal. */
public final class CarSounds {
	private static final Map<GolfEntity, Loop[]> ACTIVE = new WeakHashMap<>();

	private CarSounds() {
	}

	@FunctionalInterface
	private interface Level {
		float of(GolfEntity car);
	}

	private static float engineLoad(GolfEntity car) {
		if (!car.isEngineRunning()) {
			return 0f;
		}
		// With the silencer hanging off or gone the engine is a good deal louder
		float exhaust = car.isLoose(GolfEntity.L_EXHAUST_LOST) ? 1.7f : car.isLoose(GolfEntity.L_EXHAUST_HANGING) ? 1.3f : 1f;
		return (0.34f + 0.5f * car.getThrottle() + 0.16f * car.getRpm() / GolfEntity.LIMIT_RPM) * exhaust;
	}

	private static float highMix(GolfEntity car) {
		float x = MathHelper.clamp((car.getRpm() - 2000f) / 1200f, 0f, 1f);
		return x * x * (3 - 2 * x);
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
					new Loop(car, GolfGti.ENGINE_LOW, c -> engineLoad(c) * (1 - highMix(c)), c -> c.getRpm() / 1500f),
					new Loop(car, GolfGti.ENGINE_HIGH, c -> engineLoad(c) * highMix(c), c -> c.getRpm() / 4000f),
					new Loop(car, GolfGti.HORN, c -> c.hasSwitch(GolfEntity.F_HORN) ? 1f : 0f, c -> 1f),
					// Tyres only squeal on a hard surface
					new Loop(car, GolfGti.SKID, c -> !c.surface.loose && c.isOnGround() && (c.hasDriveFlag(GolfEntity.D_SKID) || c.hasDriveFlag(GolfEntity.D_WHEELSPIN)) ? 0.7f : 0f,
							c -> 0.9f + Math.min(0.3f, Math.abs(c.getSpeed()) / 100f)),
					new Loop(car, GolfGti.WIND, c -> MathHelper.clamp((Math.abs(c.getSpeed()) - 12f) / 45f, 0f, 0.6f),
							c -> 0.8f + Math.min(0.5f, Math.abs(c.getSpeed()) / 90f)),
					new Loop(car, GolfGti.GRAVEL, c -> c.surface.loose && c.isOnGround() ? MathHelper.clamp(Math.abs(c.getSpeed()) / 25f, 0f, 0.7f) : 0f,
							c -> 0.8f + Math.min(0.5f, Math.abs(c.getSpeed()) / 60f)),
			};
			ACTIVE.put(car, loops);
			for (Loop loop : loops) {
				client.getSoundManager().play(loop);
			}
		}
	}

	private static final class Loop extends MovingSoundInstance {
		private final GolfEntity car;
		private final Level level;
		private final Level tone;

		Loop(GolfEntity car, SoundEvent event, Level level, Level tone) {
			super(event, SoundCategory.NEUTRAL, SoundInstance.createRandom());
			this.car = car;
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
				// For somebody inside, the car is all around: keep its sounds ahead of the listener rather than in one ear
				double yaw = Math.toRadians(this.car.getYaw());
				this.x = listener.getX() - Math.sin(yaw) * 1.5;
				this.y = listener.getEyeY() - 0.3;
				this.z = listener.getZ() + Math.cos(yaw) * 1.5;
			} else {
				this.x = this.car.getX();
				this.y = this.car.getY() + 0.8;
				this.z = this.car.getZ();
			}
			float target = this.level.of(this.car);
			this.volume += (target - this.volume) * 0.5f;
			this.pitch = MathHelper.clamp(this.tone.of(this.car), 0.5f, 2.0f);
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
