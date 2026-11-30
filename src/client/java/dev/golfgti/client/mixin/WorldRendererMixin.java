package dev.golfgti.client.mixin;

import dev.golfgti.entity.GolfEntity;
import java.util.ArrayList;
import java.util.List;
import net.minecraft.client.MinecraftClient;
import net.minecraft.client.render.Camera;
import net.minecraft.client.render.LightmapTextureManager;
import net.minecraft.client.world.ClientWorld;
import net.minecraft.particle.ParticleEffect;
import net.minecraft.client.render.WorldRenderer;
import net.minecraft.entity.Entity;
import net.minecraft.util.math.MathHelper;
import net.minecraft.world.Heightmap;
import net.minecraft.world.World;
import org.spongepowered.asm.mixin.Final;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.Unique;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.Redirect;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * Keeps the rain, and its splashes, out of the cars. The game draws rain in columns, one per block, each from the highest block there
 * down; a car is not a block, so its roof is made to count as one for the columns it stands in.
 */
@Mixin(WorldRenderer.class)
public abstract class WorldRendererMixin {
	/** Half the car's length and width, and enough over to take in every column that reaches into it. */
	private static final double REACH = 0.75;
	private static final double HALF_LENGTH = 2.4 + REACH;
	private static final double HALF_WIDTH = 1.0 + REACH;
	private static final double ROOF = 1.7;

	@Shadow
	@Final
	private MinecraftClient client;

	/** Position, heading and roof height of each car near the camera, for the frame being drawn. */
	@Unique
	private final List<double[]> golfgti$cars = new ArrayList<>();

	@Inject(method = "renderWeather", at = @At("HEAD"))
	private void golfgti$findCars(LightmapTextureManager manager, float tickDelta, double cameraX, double cameraY, double cameraZ, CallbackInfo ci) {
		golfgti$find(tickDelta, cameraX, cameraY, cameraZ);
	}

	@Inject(method = "tickRainSplashing", at = @At("HEAD"))
	private void golfgti$findCarsForSplashes(Camera camera, CallbackInfo ci) {
		golfgti$find(1f, camera.getPos().x, camera.getPos().y, camera.getPos().z);
	}

	/** No splashes on the ground under a car, where they would show inside it. */
	@Redirect(method = "tickRainSplashing", at = @At(value = "INVOKE",
			target = "Lnet/minecraft/client/world/ClientWorld;addParticle(Lnet/minecraft/particle/ParticleEffect;DDDDDD)V"))
	private void golfgti$noSplashUnderCar(ClientWorld world, ParticleEffect particle, double x, double y, double z, double vx, double vy, double vz) {
		for (double[] car : this.golfgti$cars) {
			double dx = x - car[0];
			double dz = z - car[1];
			if (Math.abs(dx * car[2] + dz * car[3]) < HALF_LENGTH - REACH && Math.abs(dx * car[3] - dz * car[2]) < HALF_WIDTH - REACH && y < car[4]) {
				return;
			}
		}
		world.addParticle(particle, x, y, z, vx, vy, vz);
	}

	@Unique
	private void golfgti$find(float tickDelta, double cameraX, double cameraY, double cameraZ) {
		this.golfgti$cars.clear();
		if (this.client.world == null) {
			return;
		}
		for (Entity entity : this.client.world.getEntities()) {
			if (entity instanceof GolfEntity car && car.squaredDistanceTo(cameraX, cameraY, cameraZ) < 24 * 24) {
				double yaw = Math.toRadians(MathHelper.lerpAngleDegrees(tickDelta, car.prevYaw, car.getYaw()));
				this.golfgti$cars.add(new double[] {MathHelper.lerp(tickDelta, car.lastRenderX, car.getX()), MathHelper.lerp(tickDelta, car.lastRenderZ, car.getZ()),
						-Math.sin(yaw), Math.cos(yaw), MathHelper.lerp(tickDelta, car.lastRenderY, car.getY()) + ROOF});
			}
		}
	}

	@Redirect(method = "renderWeather", at = @At(value = "INVOKE", target = "Lnet/minecraft/world/World;getTopY(Lnet/minecraft/world/Heightmap$Type;II)I"))
	private int golfgti$roofOverCar(World world, Heightmap.Type type, int x, int z) {
		int top = world.getTopY(type, x, z);
		for (double[] car : this.golfgti$cars) {
			double dx = x + 0.5 - car[0];
			double dz = z + 0.5 - car[1];
			if (Math.abs(dx * car[2] + dz * car[3]) < HALF_LENGTH && Math.abs(dx * car[3] - dz * car[2]) < HALF_WIDTH) {
				top = Math.max(top, MathHelper.ceil(car[4]));
			}
		}
		return top;
	}
}
