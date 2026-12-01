package dev.golfgti.client.render;

import dev.golfgti.client.config.GolfGtiConfig;
import net.fabricmc.fabric.api.client.particle.v1.FabricSpriteProvider;
import net.minecraft.client.MinecraftClient;
import net.minecraft.client.particle.Particle;
import net.minecraft.client.particle.ParticleFactory;
import net.minecraft.client.particle.ParticleTextureSheet;
import net.minecraft.client.particle.SpriteBillboardParticle;
import net.minecraft.client.particle.SpriteProvider;
import net.minecraft.client.world.ClientWorld;
import net.minecraft.particle.SimpleParticleType;

/** A piece of crash debris: a tumbling shard of painted metal or glass, or a glowing spark. */
public class ShardParticle extends SpriteBillboardParticle {
	public static final int METAL = 0;
	public static final int GLASS = 1;
	public static final int SPARK = 2;

	private static SpriteProvider sprites;

	private final int kind;
	private float spin;

	private ShardParticle(ClientWorld world, double x, double y, double z, double vx, double vy, double vz,
			int kind, float r, float g, float b, float size, int life) {
		super(world, x, y, z);
		this.kind = kind;
		this.velocityX = vx;
		this.velocityY = vy;
		this.velocityZ = vz;
		this.scale = size;
		this.maxAge = life;
		this.gravityStrength = kind == SPARK ? 0.6f : 1.0f;
		this.velocityMultiplier = 0.98f;
		this.collidesWithWorld = true;
		this.alpha = kind == GLASS ? 0.75f : 1f;
		this.angle = this.random.nextFloat() * 6.2832f;
		this.prevAngle = this.angle;
		this.spin = kind == SPARK ? 0f : (this.random.nextFloat() - 0.5f) * 1.2f;
		setColor(r, g, b);
		setSprite(sprites);
	}

	/** Throws one shard. Does nothing until the particle textures have been loaded. */
	public static void spawn(ClientWorld world, double x, double y, double z, double vx, double vy, double vz,
			int kind, float r, float g, float b, float size, int life) {
		if (sprites != null && GolfGtiConfig.get().debris.keep(world.random)) {
			MinecraftClient.getInstance().particleManager.addParticle(new ShardParticle(world, x, y, z, vx, vy, vz, kind, r, g, b, size, life));
		}
	}

	@Override
	public void tick() {
		double falling = this.velocityY;
		this.prevAngle = this.angle;
		super.tick();
		if (this.onGround) {
			if (falling < -0.15) {
				// Bounces once or twice before it lies still
				this.velocityY = -falling * 0.35;
				this.onGround = false;
				this.spin *= 0.6f;
			} else {
				this.spin = 0f;
			}
		}
		this.angle += this.spin;
		if (this.kind == SPARK) {
			this.alpha = 1f - (float) this.age / this.maxAge;
		}
	}

	@Override
	protected int getBrightness(float tint) {
		return this.kind == SPARK ? 0xF000F0 : super.getBrightness(tint);
	}

	@Override
	public ParticleTextureSheet getType() {
		return this.kind == METAL ? ParticleTextureSheet.PARTICLE_SHEET_OPAQUE : ParticleTextureSheet.PARTICLE_SHEET_TRANSLUCENT;
	}

	public record Factory(FabricSpriteProvider provider) implements ParticleFactory<SimpleParticleType> {
		public Factory {
			sprites = provider;
		}

		@Override
		public Particle createParticle(SimpleParticleType type, ClientWorld world, double x, double y, double z, double vx, double vy, double vz) {
			return new ShardParticle(world, x, y, z, vx, vy, vz, METAL, 0.5f, 0.5f, 0.52f, 0.08f, 60);
		}
	}
}
