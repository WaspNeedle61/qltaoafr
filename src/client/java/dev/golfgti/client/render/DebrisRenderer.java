package dev.golfgti.client.render;

import dev.golfgti.entity.DebrisEntity;
import dev.golfgti.entity.GolfEntity;
import net.minecraft.client.render.OverlayTexture;
import net.minecraft.client.render.RenderLayer;
import net.minecraft.client.render.VertexConsumer;
import net.minecraft.client.render.VertexConsumerProvider;
import net.minecraft.client.render.entity.EntityRenderer;
import net.minecraft.client.render.entity.EntityRendererFactory;
import net.minecraft.client.util.math.MatrixStack;
import net.minecraft.util.Identifier;
import net.minecraft.util.math.MathHelper;
import net.minecraft.util.math.RotationAxis;

/** Draws a panel or wheel that was torn off a car, tumbling while it moves and lying flat once it has stopped. */
public class DebrisRenderer extends EntityRenderer<DebrisEntity> {
	private static final int NO_OVERLAY = OverlayTexture.DEFAULT_UV;

	// How each kind comes to rest: roll and pitch in degrees, and the height of its centre above the ground
	private static final float[] REST_ROLL = {90f, 0f, 0f, 0f, 90f, -90f, 0f, 90f, -90f, 0f, 0f, 0f, 0f};
	private static final float[] REST_PITCH = {0f, 0f, 0f, 0f, 0f, 0f, -65f, 0f, 0f, 0f, 0f, 0f, 0f};
	private static final float[] REST_HEIGHT = {0.14f, 0.1f, 0.2f, 0.2f, 0.1f, 0.1f, 0.15f, 0.08f, 0.08f, 0.12f, 0.5f, 0.5f, 0.3f};

	public DebrisRenderer(EntityRendererFactory.Context context) {
		super(context);
		this.shadowRadius = 0.4f;
	}

	@Override
	public Identifier getTexture(DebrisEntity entity) {
		CarMesh.select(entity.getModel());
		return CarMesh.texture();
	}

	@Override
	public void render(DebrisEntity debris, float yaw, float tickDelta, MatrixStack matrices, VertexConsumerProvider vertexConsumers, int light) {
		CarMesh.select(debris.getModel());
		Identifier texture = CarMesh.texture();
		Identifier paint = CarMesh.paint();
		int kind = debris.getKind();
		String name = debris.getPartName();
		float lay = MathHelper.lerp(tickDelta, debris.prevLay, debris.lay);
		float tumble = MathHelper.lerp(tickDelta, debris.prevTumble, debris.tumble) % 360f;
		float charred = debris.getCharred();
		float dull = 1f - 0.82f * charred;

		matrices.push();
		int section = kind == DebrisEntity.FRONT_CLIP ? CarMesh.SECTION_FRONT : kind == DebrisEntity.REAR_CLIP ? CarMesh.SECTION_REAR : CarMesh.SECTION_ROOF;
		if (debris.isShell()) {
			// A section stands on its wheels if it has any left, and otherwise lies on its lowest edge
			float[] centre = CarMesh.sectionCentre(section);
			int wheels = kind == DebrisEntity.FRONT_CLIP ? GolfEntity.P_WHEEL * 3 : kind == DebrisEntity.REAR_CLIP ? GolfEntity.P_WHEEL * 12 : -1;
			boolean onWheels = wheels != -1 && (debris.getShellParts() & wheels) != wheels;
			matrices.translate(0, centre[1] - (onWheels ? 0f : centre[3]) + 0.25f * (1f - lay), 0);
		} else {
			matrices.translate(0, MathHelper.lerp(lay, 0.4f, REST_HEIGHT[kind]), 0);
		}
		matrices.multiply(RotationAxis.POSITIVE_Y.rotationDegrees(-debris.getYaw()));
		matrices.multiply(RotationAxis.POSITIVE_Z.rotationDegrees(REST_ROLL[kind] * lay));
		matrices.multiply(RotationAxis.POSITIVE_X.rotationDegrees(tumble * (1f - lay) + REST_PITCH[kind] * lay));
		if (debris.isShell()) {
			drawShell(debris, section, matrices, vertexConsumers, light, charred, dull);
		} else if (kind == DebrisEntity.WHEEL) {
			String wheel = charred > 0.6f && CarMesh.has("wheel_bare") ? "wheel_bare" : "wheel";
			CarMesh.draw(wheel, matrices.peek(), vertexConsumers.getBuffer(RenderLayer.getEntityCutoutNoCull(texture)), light, NO_OVERLAY, dull, dull, dull, 1f);
		} else {
			float[] centre = CarMesh.anchor(name + "_center");
			matrices.translate(-centre[0], -centre[1], -centre[2]);
			MatrixStack.Entry entry = matrices.peek();
			int color = debris.getColor();
			float red = MathHelper.lerp(charred, (color >> 16 & 255) / 255f, GolfRenderer.SOOT);
			float green = MathHelper.lerp(charred, (color >> 8 & 255) / 255f, GolfRenderer.SOOT);
			float blue = MathHelper.lerp(charred, (color & 255) / 255f, GolfRenderer.SOOT);
			// No culling here: a panel on the ground is seen from behind as often as from the front
			CarMesh.draw(name + "_paint", entry, vertexConsumers.getBuffer(RenderLayer.getEntityCutoutNoCull(paint)), light, NO_OVERLAY, red, green, blue, 1f);
			CarMesh.draw(name + "_paint", entry, vertexConsumers.getBuffer(RenderLayer.getEntityCutoutNoCull(texture)), light, NO_OVERLAY, dull, dull, dull, 1f);
			CarMesh.draw(name, entry, vertexConsumers.getBuffer(RenderLayer.getEntityCutoutNoCull(texture)), light, NO_OVERLAY, dull, dull, dull, 1f);
			if (kind == DebrisEntity.DOOR_L || kind == DebrisEntity.DOOR_R) {
				// A door takes its mirror with it
				CarMesh.draw(kind == DebrisEntity.DOOR_L ? "mirror_l" : "mirror_r", entry, vertexConsumers.getBuffer(RenderLayer.getEntityCutoutNoCull(texture)), light, NO_OVERLAY, dull, dull, dull, 1f);
			}
			if (charred < 0.5f) {
				CarMesh.draw(name + "_glass", entry, vertexConsumers.getBuffer(RenderLayer.getEntityTranslucent(texture)), light, NO_OVERLAY, 1f, 1f, 1f, 1f);
			}
		}
		matrices.pop();
		super.render(debris, yaw, tickDelta, matrices, vertexConsumers, light);
	}

	private final CrashDeform deform = new CrashDeform();

	/** A torn-off section of the shell, crushed as the car was, with whatever was still bolted to it. */
	private void drawShell(DebrisEntity debris, int section, MatrixStack matrices, VertexConsumerProvider vertexConsumers, int light, float charred, float dull) {
		float[] centre = CarMesh.sectionCentre(section);
		matrices.translate(-centre[0], -centre[1], -centre[2]);
		MatrixStack.Entry entry = matrices.peek();
		int color = debris.getColor();
		float red = MathHelper.lerp(charred, (color >> 16 & 255) / 255f, GolfRenderer.SOOT);
		float green = MathHelper.lerp(charred, (color >> 8 & 255) / 255f, GolfRenderer.SOOT);
		float blue = MathHelper.lerp(charred, (color & 255) / 255f, GolfRenderer.SOOT);
		int gone = debris.getShellParts();
		// The roof over the rear clip went with whichever of the two was torn off first
		boolean overRear = section == CarMesh.SECTION_REAR ? (gone & GolfEntity.P_ROOF) == 0 : section == CarMesh.SECTION_ROOF && (gone & GolfEntity.P_REAR_CLIP) == 0;
		int shown = section | (overRear ? CarMesh.SECTION_ROOF_REAR : 0);
		String[] panels = section == CarMesh.SECTION_FRONT ? new String[] {"bonnet", "bumper_front"} : section == CarMesh.SECTION_REAR ? new String[] {"hatch", "bumper_rear"} : new String[0];
		int[] bits = section == CarMesh.SECTION_FRONT ? new int[] {GolfEntity.P_BONNET, GolfEntity.P_BUMPER_F} : new int[] {GolfEntity.P_HATCH, GolfEntity.P_BUMPER_R};
		Identifier texture = CarMesh.texture();
		CarMesh.setDeform(this.deform.set(debris.getCrush(), section) ? this.deform : null);
		CarMesh.setOnly(shown);
		VertexConsumer paint = vertexConsumers.getBuffer(RenderLayer.getEntityCutoutNoCull(CarMesh.paint()));
		CarMesh.draw("body_paint", entry, paint, light, NO_OVERLAY, red, green, blue, 1f);
		for (int i = 0; i < panels.length; i++) {
			if ((gone & bits[i]) == 0) {
				CarMesh.draw(panels[i] + "_paint", entry, paint, light, NO_OVERLAY, red, green, blue, 1f);
			}
		}
		VertexConsumer solid = vertexConsumers.getBuffer(RenderLayer.getEntityCutoutNoCull(texture));
		CarMesh.draw("body_paint", entry, solid, light, NO_OVERLAY, dull, dull, dull, 1f);
		CarMesh.draw("body", entry, solid, light, NO_OVERLAY, dull, dull, dull, 1f);
		for (int i = 0; i < panels.length; i++) {
			if ((gone & bits[i]) == 0) {
				CarMesh.draw(panels[i] + "_paint", entry, solid, light, NO_OVERLAY, dull, dull, dull, 1f);
				CarMesh.draw(panels[i], entry, solid, light, NO_OVERLAY, dull, dull, dull, 1f);
			}
		}
		if (section == CarMesh.SECTION_REAR && (gone & DebrisEntity.NO_EXHAUST) == 0) {
			CarMesh.draw("exhaust", entry, solid, light, NO_OVERLAY, dull, dull, dull, 1f);
		}
		CarMesh.setOnly(0);
		CarMesh.setDeform(null);
		// The wheels that went with it
		String wheel = charred > 0.6f && CarMesh.has("wheel_bare") ? "wheel_bare" : "wheel";
		for (int i = section == CarMesh.SECTION_FRONT ? 0 : 2; section != CarMesh.SECTION_ROOF && i < (section == CarMesh.SECTION_FRONT ? 2 : 4); i++) {
			if ((gone & GolfEntity.P_WHEEL << i) != 0) {
				continue;
			}
			float[] at = CarMesh.anchor("wheels." + i);
			matrices.push();
			matrices.translate(at[0], at[1], at[2]);
			if (at[0] < 0) {
				matrices.multiply(RotationAxis.POSITIVE_Y.rotationDegrees(180f));
			}
			CarMesh.draw(wheel, matrices.peek(), solid, light, NO_OVERLAY, dull, dull, dull, 1f);
			matrices.pop();
		}
		// The ragged edge it was torn along
		CarMesh.setDeform(this.deform.set(debris.getCrush(), section) ? this.deform : null);
		VertexConsumer ragged = vertexConsumers.getBuffer(RenderLayer.getEntityCutoutNoCull(GolfRenderer.TORN));
		float bare = 0.9f * dull;
		CarMesh.draw("tear_s" + section, entry, ragged, light, NO_OVERLAY, bare, bare, bare, 1f);
		if (section == CarMesh.SECTION_ROOF && overRear) {
			CarMesh.draw("tear_s8", entry, ragged, light, NO_OVERLAY, bare, bare, bare, 1f);
		}
		if (section == CarMesh.SECTION_REAR && !overRear) {
			CarMesh.draw("tear_r4", entry, ragged, light, NO_OVERLAY, bare, bare, bare, 1f);
		}
		CarMesh.setDeform(null);
		if (charred < 0.5f) {
			// What glass it had: the windscreen in the roof, the back window and the hatch's in the tail
			VertexConsumer glass = vertexConsumers.getBuffer(RenderLayer.getEntityTranslucent(texture));
			CarMesh.setDeform(this.deform.set(debris.getCrush(), section) ? this.deform : null);
			CarMesh.setOnly(shown);
			if ((gone & (section == CarMesh.SECTION_ROOF ? GolfEntity.P_WINDSCREEN : GolfEntity.P_REAR_GLASS)) == 0) {
				CarMesh.draw("glass", entry, glass, light, NO_OVERLAY, 1f, 1f, 1f, 1f);
				if (section == CarMesh.SECTION_REAR && (gone & GolfEntity.P_HATCH) == 0) {
					CarMesh.draw("hatch_glass", entry, glass, light, NO_OVERLAY, 1f, 1f, 1f, 1f);
				}
			}
			CarMesh.setOnly(0);
			CarMesh.setDeform(null);
		}
	}
}
