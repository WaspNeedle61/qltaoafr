package dev.golfgti.client.render;

import dev.golfgti.GolfGti;
import dev.golfgti.entity.DebrisEntity;
import net.minecraft.client.render.OverlayTexture;
import net.minecraft.client.render.RenderLayer;
import net.minecraft.client.render.VertexConsumerProvider;
import net.minecraft.client.render.entity.EntityRenderer;
import net.minecraft.client.render.entity.EntityRendererFactory;
import net.minecraft.client.util.math.MatrixStack;
import net.minecraft.util.Identifier;
import net.minecraft.util.math.MathHelper;
import net.minecraft.util.math.RotationAxis;

/** Draws a panel or wheel that was torn off a car, tumbling while it moves and lying flat once it has stopped. */
public class DebrisRenderer extends EntityRenderer<DebrisEntity> {
	private static final Identifier TEXTURE = GolfGti.id("textures/entity/golf_gti.png");
	private static final Identifier PAINT = GolfGti.id("textures/entity/golf_gti_paint.png");
	private static final int NO_OVERLAY = OverlayTexture.DEFAULT_UV;

	// How each kind comes to rest: roll and pitch in degrees, and the height of its centre above the ground
	private static final float[] REST_ROLL = {90f, 0f, 0f, 0f, 90f, -90f, 0f, 90f, -90f, 0f};
	private static final float[] REST_PITCH = {0f, 0f, 0f, 0f, 0f, 0f, -65f, 0f, 0f, 0f};
	private static final float[] REST_HEIGHT = {0.14f, 0.1f, 0.2f, 0.2f, 0.1f, 0.1f, 0.15f, 0.08f, 0.08f, 0.12f};

	public DebrisRenderer(EntityRendererFactory.Context context) {
		super(context);
		this.shadowRadius = 0.4f;
	}

	@Override
	public Identifier getTexture(DebrisEntity entity) {
		return TEXTURE;
	}

	@Override
	public void render(DebrisEntity debris, float yaw, float tickDelta, MatrixStack matrices, VertexConsumerProvider vertexConsumers, int light) {
		int kind = debris.getKind();
		String name = debris.getPartName();
		float lay = MathHelper.lerp(tickDelta, debris.prevLay, debris.lay);
		float tumble = MathHelper.lerp(tickDelta, debris.prevTumble, debris.tumble) % 360f;
		float charred = debris.getCharred();
		float dull = 1f - 0.82f * charred;

		matrices.push();
		matrices.translate(0, MathHelper.lerp(lay, 0.4f, REST_HEIGHT[kind]), 0);
		matrices.multiply(RotationAxis.POSITIVE_Y.rotationDegrees(-debris.getYaw()));
		matrices.multiply(RotationAxis.POSITIVE_Z.rotationDegrees(REST_ROLL[kind] * lay));
		matrices.multiply(RotationAxis.POSITIVE_X.rotationDegrees(tumble * (1f - lay) + REST_PITCH[kind] * lay));
		if (kind == DebrisEntity.WHEEL) {
			String wheel = charred > 0.6f && CarMesh.has("wheel_bare") ? "wheel_bare" : "wheel";
			CarMesh.draw(wheel, matrices.peek(), vertexConsumers.getBuffer(RenderLayer.getEntityCutoutNoCull(TEXTURE)), light, NO_OVERLAY, dull, dull, dull, 1f);
		} else {
			float[] centre = CarMesh.anchor(name + "_center");
			matrices.translate(-centre[0], -centre[1], -centre[2]);
			MatrixStack.Entry entry = matrices.peek();
			int color = debris.getColor();
			float red = MathHelper.lerp(charred, (color >> 16 & 255) / 255f, GolfRenderer.SOOT);
			float green = MathHelper.lerp(charred, (color >> 8 & 255) / 255f, GolfRenderer.SOOT);
			float blue = MathHelper.lerp(charred, (color & 255) / 255f, GolfRenderer.SOOT);
			// No culling here: a panel on the ground is seen from behind as often as from the front
			CarMesh.draw(name + "_paint", entry, vertexConsumers.getBuffer(RenderLayer.getEntityCutoutNoCull(PAINT)), light, NO_OVERLAY, red, green, blue, 1f);
			CarMesh.draw(name + "_paint", entry, vertexConsumers.getBuffer(RenderLayer.getEntityCutoutNoCull(TEXTURE)), light, NO_OVERLAY, dull, dull, dull, 1f);
			CarMesh.draw(name, entry, vertexConsumers.getBuffer(RenderLayer.getEntityCutoutNoCull(TEXTURE)), light, NO_OVERLAY, dull, dull, dull, 1f);
			if (kind == DebrisEntity.DOOR_L || kind == DebrisEntity.DOOR_R) {
				// A door takes its mirror with it
				CarMesh.draw(kind == DebrisEntity.DOOR_L ? "mirror_l" : "mirror_r", entry, vertexConsumers.getBuffer(RenderLayer.getEntityCutoutNoCull(TEXTURE)), light, NO_OVERLAY, dull, dull, dull, 1f);
			}
			if (charred < 0.5f) {
				CarMesh.draw(name + "_glass", entry, vertexConsumers.getBuffer(RenderLayer.getEntityTranslucent(TEXTURE)), light, NO_OVERLAY, 1f, 1f, 1f, 1f);
			}
		}
		matrices.pop();
		super.render(debris, yaw, tickDelta, matrices, vertexConsumers, light);
	}
}
