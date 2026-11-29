package dev.golfgti.client.render;

import dev.golfgti.entity.GolfEntity;
import dev.golfgti.net.CrashFxPayload;
import net.minecraft.client.world.ClientWorld;
import net.minecraft.particle.ParticleTypes;
import net.minecraft.util.math.MathHelper;
import net.minecraft.util.math.Vec3d;
import net.minecraft.util.math.random.Random;

/** Throws the small debris of a crash: shards of painted metal, broken glass and sparks. */
public final class CrashFx {
	private CrashFx() {
	}

	public static void spawn(ClientWorld world, CrashFxPayload fx) {
		if (world == null) {
			return;
		}
		Random random = world.random;
		float severity = MathHelper.clamp(fx.severity(), 0f, 80f);
		boolean blast = (fx.kinds() & GolfEntity.FX_BLAST) != 0;
		// A blast throws everything outwards; a crash throws it on the way the car was going
		float scatter = blast ? 0.55f : 0.08f + severity * 0.006f;
		float pr = (fx.color() >> 16 & 255) / 255f;
		float pg = (fx.color() >> 8 & 255) / 255f;
		float pb = (fx.color() & 255) / 255f;

		if ((fx.kinds() & GolfEntity.FX_METAL) != 0) {
			int count = blast ? 140 : Math.min(90, 6 + (int) (severity * 2f));
			for (int i = 0; i < count; i++) {
				// Mostly paint, some bare steel and black plastic
				float pick = random.nextFloat();
				float tone = 0.55f + random.nextFloat() * 0.45f;
				float r = pick < 0.6f ? pr * tone : pick < 0.8f ? 0.5f * tone : 0.08f;
				float g = pick < 0.6f ? pg * tone : pick < 0.8f ? 0.5f * tone : 0.08f;
				float b = pick < 0.6f ? pb * tone : pick < 0.8f ? 0.53f * tone : 0.09f;
				if (blast) {
					r *= 0.35f;
					g *= 0.35f;
					b *= 0.35f;
				}
				shard(world, fx, random, ShardParticle.METAL, r, g, b, 0.04f + random.nextFloat() * 0.11f, 70 + random.nextInt(80), scatter);
			}
		}
		if ((fx.kinds() & GolfEntity.FX_GLASS) != 0) {
			for (int i = 0; i < 50; i++) {
				shard(world, fx, random, ShardParticle.GLASS, 0.78f, 0.9f, 0.93f, 0.025f + random.nextFloat() * 0.04f, 50 + random.nextInt(60), scatter);
			}
		}
		if ((fx.kinds() & GolfEntity.FX_SPARKS) != 0) {
			int count = blast ? 90 : Math.min(60, (int) (severity * 1.5f));
			for (int i = 0; i < count; i++) {
				shard(world, fx, random, ShardParticle.SPARK, 1f, 0.65f + random.nextFloat() * 0.3f, 0.2f, 0.02f + random.nextFloat() * 0.03f, 8 + random.nextInt(18), scatter * 1.6f);
			}
		}
		if (blast) {
			for (int i = 0; i < 40; i++) {
				world.addParticle(i % 3 == 0 ? ParticleTypes.LAVA : ParticleTypes.FLAME, true,
						fx.x() + random.nextGaussian() * 1.2, fx.y() + random.nextFloat() * 1.5, fx.z() + random.nextGaussian() * 1.2,
						random.nextGaussian() * 0.15, 0.1 + random.nextFloat() * 0.3, random.nextGaussian() * 0.15);
			}
			for (int i = 0; i < 12; i++) {
				world.addParticle(ParticleTypes.CAMPFIRE_SIGNAL_SMOKE, true,
						fx.x() + random.nextGaussian() * 0.8, fx.y() + random.nextFloat(), fx.z() + random.nextGaussian() * 0.8,
						random.nextGaussian() * 0.03, 0.08 + random.nextFloat() * 0.08, random.nextGaussian() * 0.03);
			}
		}
	}

	private static void shard(ClientWorld world, CrashFxPayload fx, Random random, int kind, float r, float g, float b, float size, int life, float scatter) {
		double carry = 0.2 + random.nextFloat() * 1.0;
		ShardParticle.spawn(world,
				fx.x() + (random.nextFloat() - 0.5) * 1.4, fx.y() + (random.nextFloat() - 0.5) * 0.8, fx.z() + (random.nextFloat() - 0.5) * 1.4,
				fx.vx() * carry + random.nextGaussian() * scatter,
				fx.vy() + 0.08 + random.nextFloat() * (0.25 + scatter),
				fx.vz() * carry + random.nextGaussian() * scatter,
				kind, r, g, b, size, life);
	}

	/** Sparks from under a car that is sliding along on its roof or side. */
	public static void scrape(GolfEntity car) {
		if (!(car.getWorld() instanceof ClientWorld world)) {
			return;
		}
		Random random = world.random;
		Vec3d velocity = new Vec3d(car.getX() - car.prevX, 0, car.getZ() - car.prevZ);
		for (int i = 0; i < 5; i++) {
			ShardParticle.spawn(world,
					car.getX() + random.nextGaussian() * 0.9, car.getY() + 0.05, car.getZ() + random.nextGaussian() * 0.9,
					velocity.x * 0.6 + random.nextGaussian() * 0.06, 0.05 + random.nextFloat() * 0.18, velocity.z * 0.6 + random.nextGaussian() * 0.06,
					ShardParticle.SPARK, 1f, 0.6f + random.nextFloat() * 0.35f, 0.2f, 0.02f + random.nextFloat() * 0.025f, 6 + random.nextInt(12));
		}
	}
}
