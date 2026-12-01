package dev.golfgti.client.render;

import dev.golfgti.entity.DebrisEntity;
import dev.golfgti.entity.GolfEntity;
import dev.golfgti.entity.VehicleSpec;
import dev.golfgti.tuning.Tuning;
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
	private static final float[] REST_ROLL = {90f, 0f, 0f, 0f, 90f, -90f, 0f, 90f, -90f, 0f, 0f, 0f, 0f, 90f, -90f};
	private static final float[] REST_PITCH = {0f, 0f, 0f, 0f, 0f, 0f, -65f, 0f, 0f, 0f, 0f, 0f, 0f, 0f, 0f};
	private static final float[] REST_HEIGHT = {0.14f, 0.1f, 0.2f, 0.2f, 0.1f, 0.1f, 0.15f, 0.08f, 0.08f, 0.12f, 0.5f, 0.5f, 0.3f, 0.1f, 0.1f};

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
		CarMesh.setTear(debris.getTear());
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
			VehicleSpec from = VehicleSpec.byId(debris.getModel());
			int wheels = kind == DebrisEntity.FRONT_CLIP ? (from.frontAxle > from.cutFront ? GolfEntity.P_WHEEL * 3 : 0) : kind == DebrisEntity.REAR_CLIP ? (from.rearAxle < from.cutRear ? GolfEntity.P_WHEEL * 12 : 0) : -1;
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
			String custom = fitted(debris, name);
			if (custom == null || !replaces(name)) {
				CarMesh.draw(name + "_paint", entry, vertexConsumers.getBuffer(RenderLayer.getEntityCutoutNoCull(paint)), light, NO_OVERLAY, red, green, blue, 1f);
				CarMesh.draw(name + "_paint", entry, vertexConsumers.getBuffer(RenderLayer.getEntityCutoutNoCull(texture)), light, NO_OVERLAY, dull, dull, dull, 1f);
				CarMesh.draw(name, entry, vertexConsumers.getBuffer(RenderLayer.getEntityCutoutNoCull(texture)), light, NO_OVERLAY, dull, dull, dull, 1f);
			}
			if (custom != null) {
				drawFitted(custom, entry, vertexConsumers, light, red, green, blue, dull);
			}
			if (kind == DebrisEntity.DOOR_L || kind == DebrisEntity.DOOR_R) {
				// A door takes its mirror with it
				String mirror = kind == DebrisEntity.DOOR_L ? "mirror_l" : "mirror_r";
				CarMesh.draw(mirror + "_paint", entry, vertexConsumers.getBuffer(RenderLayer.getEntityCutoutNoCull(paint)), light, NO_OVERLAY, red, green, blue, 1f);
				CarMesh.draw(mirror + "_paint", entry, vertexConsumers.getBuffer(RenderLayer.getEntityCutoutNoCull(texture)), light, NO_OVERLAY, dull, dull, dull, 1f);
				CarMesh.draw(mirror, entry, vertexConsumers.getBuffer(RenderLayer.getEntityCutoutNoCull(texture)), light, NO_OVERLAY, dull, dull, dull, 1f);
			}
			if (charred < 0.5f) {
				CarMesh.draw(name + "_glass", entry, vertexConsumers.getBuffer(RenderLayer.getEntityTranslucent(texture)), light, NO_OVERLAY, 1f, 1f, 1f, 1f);
			}
		}
		matrices.pop();
		super.render(debris, yaw, tickDelta, matrices, vertexConsumers, light);
	}

	/**
	 * What the customs workshop had fitted to a panel of a car whose shell tears, which comes off with it: a bumper
	 * of the workshop's in place of the standard one, the spoiler on the tailgate, the vents or scoop on the bonnet.
	 */
	private static String fitted(DebrisEntity debris, String panel) {
		if (!VehicleSpec.byId(debris.getModel()).tears) {
			return null;
		}
		long mods = debris.getMods();
		String part = switch (panel) {
			case "bumper_front" -> "mod_bumper_front_" + Tuning.Slot.FRONT_BUMPER.of(mods);
			case "bumper_rear" -> "mod_bumper_rear_" + Tuning.Slot.REAR_BUMPER.of(mods);
			case "hatch" -> "mod_spoiler_" + Tuning.Slot.SPOILER.of(mods);
			case "bonnet" -> "mod_bonnet_" + Tuning.Slot.BONNET.of(mods);
			default -> null;
		};
		return part != null && (CarMesh.has(part) || CarMesh.has(part + "_paint")) ? part : null;
	}

	/** The workshop's bumpers take the place of the standard ones; the rest is fitted to the panel. */
	private static boolean replaces(String panel) {
		return panel.startsWith("bumper_");
	}

	private static void drawFitted(String part, MatrixStack.Entry entry, VertexConsumerProvider vertexConsumers, int light, float red, float green, float blue, float dull) {
		CarMesh.draw(part + "_paint", entry, vertexConsumers.getBuffer(RenderLayer.getEntityCutoutNoCull(CarMesh.CUSTOMS_PAINT)), light, NO_OVERLAY, red, green, blue, 1f);
		CarMesh.draw(part, entry, vertexConsumers.getBuffer(RenderLayer.getEntityCutoutNoCull(CarMesh.CUSTOMS)), light, NO_OVERLAY, dull, dull, dull, 1f);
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
		String[] panels = section == CarMesh.SECTION_FRONT ? new String[] {"bonnet", "bumper_front"} : section == CarMesh.SECTION_REAR ? new String[] {"hatch", "bumper_rear"} : new String[0];
		int[] bits = section == CarMesh.SECTION_FRONT ? new int[] {GolfEntity.P_BONNET, GolfEntity.P_BUMPER_F} : new int[] {GolfEntity.P_HATCH, GolfEntity.P_BUMPER_R};
		Identifier texture = CarMesh.texture();
		CarMesh.setDeform(this.deform.set(debris.getCrush()) ? this.deform : null);
		CarMesh.setOnly(section);
		// It keeps the splits its panels had
		long crush = debris.getCrush();
		float[] zones = new float[GolfEntity.ZONES];
		for (int zone = 0; zone < zones.length; zone++) {
			zones[zone] = (crush >> zone * 8 & 255) / 255f;
		}
		CarMesh.setRuptures(CarMesh.ruptures(zones));
		VertexConsumer paint = vertexConsumers.getBuffer(RenderLayer.getEntityCutoutNoCull(CarMesh.paint()));
		CarMesh.draw("body_paint", entry, paint, light, NO_OVERLAY, red, green, blue, 1f);
		String[] custom = new String[panels.length];
		boolean[] standard = new boolean[panels.length];
		for (int i = 0; i < panels.length; i++) {
			custom[i] = (gone & bits[i]) == 0 ? fitted(debris, panels[i]) : null;
			standard[i] = (gone & bits[i]) == 0 && (custom[i] == null || !replaces(panels[i]));
			if (standard[i]) {
				CarMesh.draw(panels[i] + "_paint", entry, paint, light, NO_OVERLAY, red, green, blue, 1f);
			}
		}
		VertexConsumer solid = vertexConsumers.getBuffer(RenderLayer.getEntityCutoutNoCull(texture));
		CarMesh.draw("body_paint", entry, solid, light, NO_OVERLAY, dull, dull, dull, 1f);
		CarMesh.draw("body", entry, solid, light, NO_OVERLAY, dull, dull, dull, 1f);
		for (int i = 0; i < panels.length; i++) {
			if (standard[i]) {
				CarMesh.draw(panels[i] + "_paint", entry, solid, light, NO_OVERLAY, dull, dull, dull, 1f);
				CarMesh.draw(panels[i], entry, solid, light, NO_OVERLAY, dull, dull, dull, 1f);
			}
		}
		if (section == CarMesh.SECTION_REAR && (gone & DebrisEntity.NO_EXHAUST) == 0) {
			CarMesh.draw("exhaust", entry, solid, light, NO_OVERLAY, dull, dull, dull, 1f);
		}
		if (section == CarMesh.SECTION_FRONT && CarMesh.has("pod")) {
			// Pop-up headlamps stay in the nose, shut
			CarMesh.draw("pod_paint", entry, paint, light, NO_OVERLAY, red, green, blue, 1f);
			CarMesh.draw("pod_paint", entry, solid, light, NO_OVERLAY, dull, dull, dull, 1f);
			CarMesh.draw("pod", entry, solid, light, NO_OVERLAY, dull, dull, dull, 1f);
		}
		CarMesh.setOnly(0);
		for (String part : custom) {
			if (part != null) {
				drawFitted(part, entry, vertexConsumers, light, red, green, blue, dull);
			}
		}
		CarMesh.setDeform(null);
		// The wheels that went with it
		solid = vertexConsumers.getBuffer(RenderLayer.getEntityCutoutNoCull(texture));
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
		if (charred < 0.5f) {
			// What glass it had: the windscreen in the roof, the back window and the hatch's in the tail
			VertexConsumer glass = vertexConsumers.getBuffer(RenderLayer.getEntityTranslucent(texture));
			CarMesh.setDeform(this.deform.set(debris.getCrush()) ? this.deform : null);
			CarMesh.setOnly(section);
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
