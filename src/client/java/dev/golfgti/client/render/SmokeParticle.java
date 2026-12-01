package dev.golfgti.client.render;

import dev.golfgti.client.config.GolfGtiConfig;
import net.fabricmc.fabric.api.client.particle.v1.FabricSpriteProvider;
import net.minecraft.client.particle.Particle;
import net.minecraft.client.particle.ParticleFactory;
import net.minecraft.client.particle.ParticleTextureSheet;
import net.minecraft.client.particle.SpriteBillboardParticle;
import net.minecraft.client.particle.SpriteProvider;
import net.minecraft.client.world.ClientWorld;
import net.minecraft.particle.SimpleParticleType;

/** Soft puff used for exhaust fumes (small, grey-blue) and tyre smoke (large, white). */
public class SmokeParticle extends SpriteBillboardParticle {
	private final SpriteProvider sprites;
	private final float startAlpha;
	private final float growth;

	protected SmokeParticle(ClientWorld world, double x, double y, double z, double vx, double vy, double vz,
			SpriteProvider sprites, float size, int life, float shade, float alpha, float growth) {
		super(world, x, y, z);
		this.sprites = sprites;
		this.velocityX = vx;
		this.velocityY = vy;
		this.velocityZ = vz;
		this.scale = size * (0.8f + this.random.nextFloat() * 0.4f);
		this.maxAge = life + this.random.nextInt(Math.max(1, life / 3));
		this.startAlpha = alpha;
		this.alpha = alpha;
		this.growth = growth;
		this.gravityStrength = -0.015f;
		this.velocityMultiplier = 0.92f;
		this.collidesWithWorld = false;
		float tone = shade * (0.9f + this.random.nextFloat() * 0.1f);
		setColor(tone, tone, tone * 1.03f);
		setSpriteForAge(sprites);
	}

	@Override
	public void tick() {
		super.tick();
		if (!this.dead) {
			setSpriteForAge(this.sprites);
			this.scale *= this.growth;
			this.alpha = this.startAlpha * (1f - (float) this.age / this.maxAge);
		}
	}

	@Override
	public ParticleTextureSheet getType() {
		return ParticleTextureSheet.PARTICLE_SHEET_TRANSLUCENT;
	}

	public record Exhaust(FabricSpriteProvider sprites) implements ParticleFactory<SimpleParticleType> {
		@Override
		public Particle createParticle(SimpleParticleType type, ClientWorld world, double x, double y, double z, double vx, double vy, double vz) {
			if (!GolfGtiConfig.get().particles.keep(world.random)) {
				return null;
			}
			return new SmokeParticle(world, x, y, z, vx, vy, vz, this.sprites, 0.11f, 14, 0.62f, 0.5f, 1.07f);
		}
	}

	public record TireSmoke(FabricSpriteProvider sprites) implements ParticleFactory<SimpleParticleType> {
		@Override
		public Particle createParticle(SimpleParticleType type, ClientWorld world, double x, double y, double z, double vx, double vy, double vz) {
			if (!GolfGtiConfig.get().particles.keep(world.random)) {
				return null;
			}
			return new SmokeParticle(world, x, y, z, vx, vy, vz, this.sprites, 0.32f, 26, 0.95f, 0.6f, 1.05f);
		}
	}
}
