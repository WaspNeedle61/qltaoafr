package dev.golfgti.client.mixin;

import dev.golfgti.client.OutlinePick;
import dev.golfgti.client.render.MirrorRenderer;
import dev.golfgti.entity.GolfEntity;
import net.minecraft.client.render.RenderTickCounter;
import net.minecraft.client.util.math.MatrixStack;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;
import net.minecraft.client.MinecraftClient;
import net.minecraft.client.render.Camera;
import net.minecraft.client.render.GameRenderer;
import org.joml.Matrix4f;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * Somebody sitting in the car has their hands on the wheel, not floating in front of the dashboard. Also draws the
 * views in the car's mirrors, each through the glass rather than through the player's field of view.
 */
@Mixin(GameRenderer.class)
public abstract class GameRendererMixin {
	@Inject(method = "renderHand", at = @At("HEAD"), cancellable = true)
	private void golfgti$noFloatingHand(Camera camera, float tickDelta, Matrix4f matrix, CallbackInfo ci) {
		MinecraftClient client = MinecraftClient.getInstance();
		if (client.player != null && client.player.getVehicle() instanceof GolfEntity) {
			ci.cancel();
		}
	}

	@Inject(method = "updateCrosshairTarget", at = @At("RETURN"))
	private void golfgti$wholeVehicle(float tickDelta, CallbackInfo ci) {
		OutlinePick.update(tickDelta);
	}

	@Inject(method = "renderWorld", at = @At("HEAD"))
	private void golfgti$mirrorsFirst(RenderTickCounter tickCounter, CallbackInfo ci) {
		MirrorRenderer.update(tickCounter);
	}

	@Inject(method = "getBasicProjectionMatrix", at = @At("HEAD"), cancellable = true)
	private void golfgti$throughTheGlass(double fov, CallbackInfoReturnable<Matrix4f> cir) {
		if (MirrorRenderer.isRendering()) {
			cir.setReturnValue(new Matrix4f(MirrorRenderer.projection()));
		}
	}

	@Inject(method = {"bobView", "tiltViewWhenHurt"}, at = @At("HEAD"), cancellable = true)
	private void golfgti$steadyMirror(MatrixStack matrices, float tickDelta, CallbackInfo ci) {
		if (MirrorRenderer.isRendering()) {
			ci.cancel();
		}
	}
}
