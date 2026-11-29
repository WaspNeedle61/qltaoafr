package dev.golfgti.client.mixin;

import dev.golfgti.entity.GolfEntity;
import net.minecraft.client.MinecraftClient;
import net.minecraft.client.render.Camera;
import net.minecraft.client.render.GameRenderer;
import org.joml.Matrix4f;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/** Somebody sitting in the car has their hands on the wheel, not floating in front of the dashboard. */
@Mixin(GameRenderer.class)
public abstract class GameRendererMixin {
	@Inject(method = "renderHand", at = @At("HEAD"), cancellable = true)
	private void golfgti$noFloatingHand(Camera camera, float tickDelta, Matrix4f matrix, CallbackInfo ci) {
		MinecraftClient client = MinecraftClient.getInstance();
		if (client.player != null && client.player.getVehicle() instanceof GolfEntity) {
			ci.cancel();
		}
	}
}
