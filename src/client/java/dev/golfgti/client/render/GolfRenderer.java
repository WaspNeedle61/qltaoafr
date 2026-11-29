package dev.golfgti.client.render;

import dev.golfgti.GolfGti;
import dev.golfgti.entity.GolfEntity;
import net.minecraft.client.render.LightmapTextureManager;
import net.minecraft.client.render.OverlayTexture;
import net.minecraft.client.render.RenderLayer;
import net.minecraft.client.render.VertexConsumer;
import net.minecraft.client.render.VertexConsumerProvider;
import net.minecraft.client.render.entity.EntityRenderer;
import net.minecraft.client.render.entity.EntityRendererFactory;
import net.minecraft.client.util.math.MatrixStack;
import net.minecraft.client.world.ClientWorld;
import net.minecraft.util.Identifier;
import net.minecraft.util.math.MathHelper;
import net.minecraft.util.math.RotationAxis;

public class GolfRenderer extends EntityRenderer<GolfEntity> {
	private static final Identifier TEXTURE = GolfGti.id("textures/entity/golf_gti.png");
	/** Greyscale shading for the bodywork; multiplied by the paint colour. */
	private static final Identifier PAINT = GolfGti.id("textures/entity/golf_gti_paint.png");
	private static final int FULL_BRIGHT = LightmapTextureManager.MAX_LIGHT_COORDINATE;
	private static final int NO_OVERLAY = OverlayTexture.DEFAULT_UV;

	public GolfRenderer(EntityRendererFactory.Context context) {
		super(context);
		this.shadowRadius = 1.5f;
	}

	@Override
	public Identifier getTexture(GolfEntity entity) {
		return TEXTURE;
	}

	@Override
	public void render(GolfEntity car, float yaw, float tickDelta, MatrixStack matrices, VertexConsumerProvider vertexConsumers, int light) {
		matrices.push();
		double lift = Double.isNaN(car.visualY) ? 0 : MathHelper.lerp(tickDelta, car.prevVisualY, car.visualY) - MathHelper.lerp(tickDelta, car.prevY, car.getY());
		matrices.translate(0, lift, 0);
		matrices.multiply(RotationAxis.POSITIVE_Y.rotationDegrees(-MathHelper.lerpAngleDegrees(tickDelta, car.prevYaw, car.getYaw())));
		float pitch = MathHelper.lerp(tickDelta, car.prevTerrainPitch, car.terrainPitch) + MathHelper.lerp(tickDelta, car.prevBodyPitch, car.bodyPitch);
		matrices.multiply(RotationAxis.POSITIVE_X.rotationDegrees(-pitch));
		matrices.multiply(RotationAxis.POSITIVE_Z.rotationDegrees(MathHelper.lerp(tickDelta, car.prevBodyRoll, car.bodyRoll)));
		MatrixStack.Entry body = matrices.peek();

		// Bodywork: tinted paint first, then the trim drawn over the very same faces
		int color = car.getColor();
		VertexConsumer paint = vertexConsumers.getBuffer(RenderLayer.getEntityCutout(PAINT));
		CarMesh.draw("body_paint", body, paint, light, NO_OVERLAY, (color >> 16 & 255) / 255f, (color >> 8 & 255) / 255f, (color & 255) / 255f, 1f);
		VertexConsumer trim = vertexConsumers.getBuffer(RenderLayer.getEntityCutout(TEXTURE));
		CarMesh.draw("body_paint", body, trim, light, NO_OVERLAY, 1f, 1f, 1f, 1f);

		VertexConsumer solid = vertexConsumers.getBuffer(RenderLayer.getEntityCutoutNoCull(TEXTURE));
		CarMesh.draw("body", body, solid, light, NO_OVERLAY, 1f, 1f, 1f, 1f);
		drawWheels(car, tickDelta, matrices, solid, light);
		drawCabinParts(car, tickDelta, matrices, solid, light);

		VertexConsumer glass = vertexConsumers.getBuffer(RenderLayer.getEntityTranslucent(TEXTURE));
		CarMesh.draw("glass", body, glass, light, NO_OVERLAY, 1f, 1f, 1f, 1f);

		drawLamps(car, body, vertexConsumers.getBuffer(RenderLayer.getEyes(TEXTURE)), light);
		matrices.pop();
		super.render(car, yaw, tickDelta, matrices, vertexConsumers, light);
	}

	private void drawWheels(GolfEntity car, float tickDelta, MatrixStack matrices, VertexConsumer consumer, int light) {
		float spin = (float) Math.toDegrees(MathHelper.lerp(tickDelta, car.prevWheelRot, car.wheelRot));
		float steer = car.getWheelAngle(tickDelta);
		for (int i = 0; i < 4; i++) {
			float[] at = CarMesh.anchor("wheels." + i);
			boolean left = at[0] > 0;
			matrices.push();
			matrices.translate(at[0], at[1], at[2]);
			if (i < 2) {
				matrices.multiply(RotationAxis.POSITIVE_Y.rotationDegrees(steer));
			}
			if (!left) {
				// The mesh has its outer face on +X; turn it round for the right-hand side
				matrices.multiply(RotationAxis.POSITIVE_Y.rotationDegrees(180f));
			}
			matrices.multiply(RotationAxis.POSITIVE_X.rotationDegrees(left ? spin : -spin));
			CarMesh.draw("wheel", matrices.peek(), consumer, light, NO_OVERLAY, 1f, 1f, 1f, 1f);
			matrices.pop();
		}
	}

	private void drawCabinParts(GolfEntity car, float tickDelta, MatrixStack matrices, VertexConsumer consumer, int light) {
		float[] column = CarMesh.anchor("steering");
		matrices.push();
		matrices.translate(column[0], column[1], column[2]);
		matrices.multiply(RotationAxis.POSITIVE_X.rotationDegrees(CarMesh.anchor("steering_tilt")[0]));
		matrices.multiply(RotationAxis.POSITIVE_Z.rotationDegrees(-MathHelper.lerp(tickDelta, car.prevSteer, car.getSteer()) * 130f));
		CarMesh.draw("steering", matrices.peek(), consumer, light, NO_OVERLAY, 1f, 1f, 1f, 1f);
		matrices.pop();

		// Parked flat along the scuttle; one sweep goes up and back
		float phase = MathHelper.lerp(tickDelta, car.prevWiperPhase, car.wiperPhase);
		float sweep = MathHelper.sin(phase * MathHelper.PI);
		float angle = 86f - 96f * sweep * sweep;
		for (int i = 0; i < 2; i++) {
			float[] pivot = CarMesh.anchor("wipers." + i);
			matrices.push();
			matrices.translate(pivot[0], pivot[1], pivot[2]);
			matrices.multiply(RotationAxis.POSITIVE_X.rotationDegrees(CarMesh.anchor("wiper_tilt")[0]));
			matrices.multiply(RotationAxis.POSITIVE_Z.rotationDegrees(angle));
			CarMesh.draw("wiper", matrices.peek(), consumer, light, NO_OVERLAY, 1f, 1f, 1f, 1f);
			matrices.pop();
		}
	}

	/** Additive overlays for every lamp that is lit, plus the headlight beams. */
	private void drawLamps(GolfEntity car, MatrixStack.Entry body, VertexConsumer glow, int light) {
		int lights = car.getLights();
		boolean blink = car.isBlinkLit();
		if (lights >= GolfEntity.LIGHTS_PARKING) {
			lamp("lt_park", body, glow, 0.75f);
			lamp("lt_dash", body, glow, 0.55f);
		}
		if (lights == GolfEntity.LIGHTS_LOW) {
			lamp("lt_low", body, glow, 1f);
		}
		if (car.isHighBeamOn()) {
			lamp("lt_high", body, glow, 1f);
		}
		if (car.hasDriveFlag(GolfEntity.D_BRAKE)) {
			lamp("lt_brake", body, glow, 1f);
		}
		if (car.isReverseLightOn()) {
			lamp("lt_rev", body, glow, 1f);
		}
		if (blink && car.isSignalling(true)) {
			lamp("lt_left", body, glow, 1f);
		}
		if (blink && car.isSignalling(false)) {
			lamp("lt_right", body, glow, 1f);
		}
		if (lights == GolfEntity.LIGHTS_LOW) {
			// Beams are faint in daylight and strong in the dark
			float sky = LightmapTextureManager.getSkyLightCoordinates(light) / 15f;
			float day = car.getWorld() instanceof ClientWorld world ? world.getSkyBrightness(1f) : 1f;
			float strength = 0.10f + 0.34f * (1f - sky * day);
			lamp("beam_low", body, glow, strength);
			if (car.isHighBeamOn()) {
				lamp("beam_high", body, glow, strength);
			}
		}
	}

	private static void lamp(String part, MatrixStack.Entry body, VertexConsumer glow, float strength) {
		CarMesh.draw(part, body, glow, FULL_BRIGHT, NO_OVERLAY, strength, strength, strength, 1f);
	}
}
