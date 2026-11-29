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
		return car.isEngineRunning() ? 0.34f + 0.5f * car.getThrottle() + 0.16f * car.getRpm() / GolfEntity.LIMIT_RPM : 0f;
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
					new Loop(car, GolfGti.SKID, c -> c.hasDriveFlag(GolfEntity.D_SKID) || c.hasDriveFlag(GolfEntity.D_WHEELSPIN) ? 0.7f : 0f,
							c -> 0.9f + Math.min(0.3f, Math.abs(c.getSpeed()) / 100f)),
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
			this.x = this.car.getX();
			this.y = this.car.getY() + 0.8;
			this.z = this.car.getZ();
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
