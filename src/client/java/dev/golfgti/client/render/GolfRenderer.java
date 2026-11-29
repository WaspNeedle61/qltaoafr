package dev.golfgti.client.render;

import dev.golfgti.GolfGti;
import dev.golfgti.entity.GolfEntity;
import java.util.Map;
import java.util.WeakHashMap;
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
	private static final Identifier CRACKS = GolfGti.id("textures/entity/cracks.png");
	private static final int FULL_BRIGHT = LightmapTextureManager.MAX_LIGHT_COORDINATE;
	private static final int NO_OVERLAY = OverlayTexture.DEFAULT_UV;

	/** Dial sweeps matching the cluster art: rev counter 0-7000 rpm, speedometer 0-220 km/h, fuel gauge E-F. */
	private static final float DIAL_START = -135f;
	private static final float DIAL_SWEEP = 270f;
	private static final float RPM_MAX = 7000f;
	private static final float KMH_MAX = 220f;
	private static final float FUEL_START = -60f;
	private static final float FUEL_SWEEP = 120f;
	/** Handbrake lever rests at 12 degrees and rises another 26 when applied. */
	private static final float HANDBRAKE_REST = 12f;
	private static final float HANDBRAKE_TRAVEL = 26f;
	private static final float THROTTLE_PEDAL_TRAVEL = 14f;
	private static final float BRAKE_PEDAL_TRAVEL = 10f;

	/**
	 * Gear lever positions in the 020 five-speed H pattern: column (+1 = driver's side, the 1-2 column) and row
	 * (+1 = forward row 1-3-5, -1 = back row 2-4-R). Neutral rests in the middle of the gate between 3 and 4.
	 */
	private static final int[][] GEAR_CELLS = {
			{-1, -1},   // reverse, behind fifth
			{0, 0},     // neutral
			{1, 1},     // first
			{1, -1},    // second
			{0, 1},     // third
			{0, -1},    // fourth
			{-1, 1},    // fifth
	};

	/** Smoothed cockpit animation state, one per car; lives only on the render thread. */
	private static final class Cabin {
		float time = Float.NaN;
		float kmh;
		float rpm;
		float fuel;
		float leverX;
		float leverZ;
		float handbrake;
		float throttle;
		float brake;
	}

	private final Map<GolfEntity, Cabin> cabins = new WeakHashMap<>();

	private final CrashDeform deform = new CrashDeform();
	private boolean frontBumperLost;

	/** Height the car turns about when it rolls over: roughly the middle of the body. */
	private static final float PIVOT = 0.85f;
	/** Panels that a crash can tear off, and the entity flags that say so. */
	static final String[] PANELS = {"bonnet", "bumper_front", "bumper_rear", "door_l", "door_r", "hatch"};
	private static final int[] PANEL_BITS = {GolfEntity.P_BONNET, GolfEntity.P_BUMPER_F, GolfEntity.P_BUMPER_R, GolfEntity.P_DOOR_L, GolfEntity.P_DOOR_R, GolfEntity.P_HATCH};
	/** Colour of burnt paint. */
	static final float SOOT = 0.09f;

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
		float roll = MathHelper.lerpAngleDegrees(tickDelta, car.prevRoll, car.getRoll());
		float tumble = MathHelper.lerpAngleDegrees(tickDelta, car.prevTumblePitch, car.getTumblePitch());
		if (roll != 0f || tumble != 0f) {
			// Rolled over, the car turns about its middle; lift it so the lowest edge stays near the ground
			float rise = 0.18f * Math.abs(MathHelper.sin(roll * MathHelper.RADIANS_PER_DEGREE)) + 1.5f * Math.abs(MathHelper.sin(tumble * MathHelper.RADIANS_PER_DEGREE));
			// A flattened roof lets an overturned car sit lower
			rise -= car.getZoneDamage(GolfEntity.Z_ROOF) * 0.42f * (1f - MathHelper.cos(roll * MathHelper.RADIANS_PER_DEGREE)) / 2f;
			matrices.translate(0, PIVOT + rise, 0);
			matrices.multiply(RotationAxis.POSITIVE_X.rotationDegrees(-tumble));
			matrices.multiply(RotationAxis.POSITIVE_Z.rotationDegrees(roll));
			matrices.translate(0, -PIVOT, 0);
		}
		// A corner that has lost its wheel sags onto the brake disc
		float sagRoll = 0f;
		float sagPitch = 0f;
		for (int i = 0; i < 4; i++) {
			if (car.isWheelLost(i)) {
				sagRoll += i % 2 == 0 ? -2.5f : 2.5f;
				sagPitch += i < 2 ? -1.5f : 1.5f;
			}
		}
		float pitch = MathHelper.lerp(tickDelta, car.prevTerrainPitch, car.terrainPitch) + MathHelper.lerp(tickDelta, car.prevBodyPitch, car.bodyPitch) + sagPitch;
		matrices.multiply(RotationAxis.POSITIVE_X.rotationDegrees(-pitch));
		matrices.multiply(RotationAxis.POSITIVE_Z.rotationDegrees(MathHelper.lerp(tickDelta, car.prevBodyRoll, car.bodyRoll) + sagRoll));
		MatrixStack.Entry body = matrices.peek();

		// Everything fixed to the shell is bent by crash damage; wheels and controls keep their shape
		CrashDeform crash = this.deform.set(car) ? this.deform : null;
		CarMesh.setDeform(crash);

		boolean[] attached = new boolean[PANELS.length];
		for (int i = 0; i < PANELS.length; i++) {
			attached[i] = !car.isBroken(PANEL_BITS[i]);
		}
		// Fire blackens the paint and dulls everything else
		float charred = car.getChar();
		float dull = 1f - 0.82f * charred;
		int color = car.getColor();
		float red = MathHelper.lerp(charred, (color >> 16 & 255) / 255f, SOOT);
		float green = MathHelper.lerp(charred, (color >> 8 & 255) / 255f, SOOT);
		float blue = MathHelper.lerp(charred, (color & 255) / 255f, SOOT);

		// Bodywork: tinted paint first, then the trim drawn over the very same faces
		VertexConsumer paint = vertexConsumers.getBuffer(RenderLayer.getEntityCutout(PAINT));
		CarMesh.draw("body_paint", body, paint, light, NO_OVERLAY, red, green, blue, 1f);
		for (int i = 0; i < PANELS.length; i++) {
			if (attached[i]) {
				CarMesh.draw(PANELS[i] + "_paint", body, paint, light, NO_OVERLAY, red, green, blue, 1f);
			}
		}
		VertexConsumer trim = vertexConsumers.getBuffer(RenderLayer.getEntityCutout(TEXTURE));
		CarMesh.draw("body_paint", body, trim, light, NO_OVERLAY, dull, dull, dull, 1f);
		for (int i = 0; i < PANELS.length; i++) {
			if (attached[i]) {
				CarMesh.draw(PANELS[i] + "_paint", body, trim, light, NO_OVERLAY, dull, dull, dull, 1f);
			}
		}

		VertexConsumer solid = vertexConsumers.getBuffer(RenderLayer.getEntityCutoutNoCull(TEXTURE));
		CarMesh.draw("body", body, solid, light, NO_OVERLAY, dull, dull, dull, 1f);
		for (int i = 0; i < PANELS.length; i++) {
			if (attached[i]) {
				CarMesh.draw(PANELS[i], body, solid, light, NO_OVERLAY, dull, dull, dull, 1f);
			}
		}
		CarMesh.setDeform(null);
		drawWheels(car, tickDelta, matrices, solid, light, dull);
		drawCabinParts(car, tickDelta, matrices, solid, light);
		CarMesh.setDeform(crash);

		// Glass cracks first; crushed far enough, or in a fire, the pane is gone altogether
		float nose = Math.max(car.getZoneDamage(GolfEntity.Z_FRONT_L), car.getZoneDamage(GolfEntity.Z_FRONT_R));
		float tail = Math.max(car.getZoneDamage(GolfEntity.Z_REAR_L), car.getZoneDamage(GolfEntity.Z_REAR_R));
		float top = car.getZoneDamage(GolfEntity.Z_ROOF);
		boolean burnt = charred > 0.5f;
		int present = (burnt || nose > 0.9f || top > 0.5f ? 0 : CarMesh.PANE_FRONT) | (burnt || tail > 0.9f || top > 0.5f ? 0 : CarMesh.PANE_REAR)
				| (burnt || car.getZoneDamage(GolfEntity.Z_SIDE_L) > 0.8f || top > 0.4f ? 0 : CarMesh.PANE_LEFT)
				| (burnt || car.getZoneDamage(GolfEntity.Z_SIDE_R) > 0.8f || top > 0.4f ? 0 : CarMesh.PANE_RIGHT);
		int cracked = present & ((car.isBroken(GolfEntity.P_WINDSCREEN) ? CarMesh.PANE_FRONT : 0) | (car.isBroken(GolfEntity.P_REAR_GLASS) ? CarMesh.PANE_REAR : 0)
				| (car.isBroken(GolfEntity.P_GLASS_L) ? CarMesh.PANE_LEFT : 0) | (car.isBroken(GolfEntity.P_GLASS_R) ? CarMesh.PANE_RIGHT : 0));
		if (present != 0) {
			drawGlass(body, vertexConsumers.getBuffer(RenderLayer.getEntityTranslucent(TEXTURE)), light, attached, present, false);
		}
		if (cracked != 0) {
			drawGlass(body, vertexConsumers.getBuffer(RenderLayer.getEntityTranslucent(CRACKS)), light, attached, cracked, true);
		}

		if (!burnt) {
			drawLamps(car, body, vertexConsumers.getBuffer(RenderLayer.getEyes(TEXTURE)), light);
		}
		CarMesh.setDeform(null);
		matrices.pop();
		super.render(car, yaw, tickDelta, matrices, vertexConsumers, light);
	}

	private static void drawGlass(MatrixStack.Entry body, VertexConsumer consumer, int light, boolean[] attached, int panes, boolean cracks) {
		CarMesh.drawGlass("glass", body, consumer, light, NO_OVERLAY, 1f, panes, cracks);
		for (int i = 0; i < PANELS.length; i++) {
			if (attached[i]) {
				CarMesh.drawGlass(PANELS[i] + "_glass", body, consumer, light, NO_OVERLAY, 1f, panes, cracks);
			}
		}
	}

	private void drawWheels(GolfEntity car, float tickDelta, MatrixStack matrices, VertexConsumer consumer, int light, float dull) {
		float spin = (float) Math.toDegrees(MathHelper.lerp(tickDelta, car.prevWheelRot, car.wheelRot));
		float steer = car.getWheelAngle(tickDelta);
		// The tyres burn away in a fire
		String wheel = car.getChar() > 0.6f && CarMesh.has("wheel_bare") ? "wheel_bare" : "wheel";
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
			if (car.isWheelLost(i)) {
				// Only the brake disc is left on the hub
				CarMesh.draw("brake", matrices.peek(), consumer, light, NO_OVERLAY, dull, dull, dull, 1f);
			} else {
				matrices.multiply(RotationAxis.POSITIVE_X.rotationDegrees(left ? spin : -spin));
				CarMesh.draw(wheel, matrices.peek(), consumer, light, NO_OVERLAY, dull, dull, dull, 1f);
			}
			matrices.pop();
		}
	}

	private void drawCabinParts(GolfEntity car, float tickDelta, MatrixStack matrices, VertexConsumer consumer, int light) {
		Cabin cabin = this.cabins.computeIfAbsent(car, key -> new Cabin());
		advance(cabin, car, tickDelta);

		float[] column = CarMesh.anchor("steering");
		matrices.push();
		matrices.translate(column[0], column[1], column[2]);
		matrices.multiply(RotationAxis.POSITIVE_X.rotationDegrees(CarMesh.anchor("steering_tilt")[0]));
		matrices.multiply(RotationAxis.POSITIVE_Z.rotationDegrees(-MathHelper.lerp(tickDelta, car.prevSteer, car.getSteer()) * 130f));
		CarMesh.draw("steering", matrices.peek(), consumer, light, NO_OVERLAY, 1f, 1f, 1f, 1f);
		matrices.pop();

		drawNeedles(cabin, matrices, consumer, light);
		drawGearLever(cabin, matrices, consumer, light);
		hinge("handbrake", "handbrake_pivot", -(HANDBRAKE_REST + HANDBRAKE_TRAVEL * cabin.handbrake), matrices, consumer, light);
		hinge("pedal_throttle", "pedal_throttle_pivot", THROTTLE_PEDAL_TRAVEL * cabin.throttle, matrices, consumer, light);
		hinge("pedal_brake", "pedal_brake_pivot", -BRAKE_PEDAL_TRAVEL * cabin.brake, matrices, consumer, light);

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

	/** Eases the cockpit state towards the car's current state and returns the elapsed ticks since the last frame. */
	private static float advance(Cabin cabin, GolfEntity car, float tickDelta) {
		float now = car.age + tickDelta;
		boolean fresh = Float.isNaN(cabin.time);
		float dt = fresh ? 0f : MathHelper.clamp(now - cabin.time, 0f, 4f);
		cabin.time = now;

		float kmh = Math.abs(car.getSpeed()) * 3.6f;
		float rpm = MathHelper.lerp(tickDelta, car.prevRpm, car.getRpm());
		float fuel = MathHelper.clamp(car.getFuel() / GolfEntity.TANK_LITRES, 0f, 1f);
		float hand = car.hasSwitch(GolfEntity.F_HANDBRAKE) ? 1f : 0f;
		float brake = car.hasDriveFlag(GolfEntity.D_BRAKE) ? 1f : 0f;
		float throttle = MathHelper.clamp(car.getThrottle(), 0f, 1f);
		if (fresh) {
			cabin.kmh = kmh;
			cabin.rpm = rpm;
			cabin.fuel = fuel;
			cabin.handbrake = hand;
			cabin.brake = brake;
			cabin.throttle = throttle;
			int[] cell = GEAR_CELLS[MathHelper.clamp(car.getGear() + 1, 0, GEAR_CELLS.length - 1)];
			cabin.leverX = cell[0] * CarMesh.anchor("gear_pattern")[0];
			cabin.leverZ = cell[1] * CarMesh.anchor("gear_pattern")[1];
			return dt;
		}
		cabin.kmh = approach(cabin.kmh, kmh, 0.45f, dt);
		cabin.rpm = approach(cabin.rpm, rpm, 0.55f, dt);
		cabin.fuel = approach(cabin.fuel, fuel, 0.06f, dt);
		cabin.handbrake = approach(cabin.handbrake, hand, 0.30f, dt);
		cabin.brake = approach(cabin.brake, brake, 0.55f, dt);
		cabin.throttle = approach(cabin.throttle, throttle, 0.45f, dt);

		// Gear lever travels through the neutral gate when it changes column
		float[] pattern = CarMesh.anchor("gear_pattern");
		int[] cell = GEAR_CELLS[MathHelper.clamp(car.getGear() + 1, 0, GEAR_CELLS.length - 1)];
		float targetX = cell[0] * pattern[0];
		float targetZ = cell[1] * pattern[1];
		if (Math.abs(cabin.leverX - targetX) > 0.0005f) {
			cabin.leverZ = approach(cabin.leverZ, 0f, 0.6f, dt);
			if (Math.abs(cabin.leverZ) < 0.12f * pattern[1]) {
				cabin.leverX = approach(cabin.leverX, targetX, 0.5f, dt);
			}
		} else {
			cabin.leverX = targetX;
			cabin.leverZ = approach(cabin.leverZ, targetZ, 0.6f, dt);
		}
		return dt;
	}

	private static float approach(float current, float target, float rate, float dt) {
		return current + (target - current) * (1f - (float) Math.exp(-rate * dt));
	}

	private void drawNeedles(Cabin cabin, MatrixStack matrices, VertexConsumer consumer, int light) {
		float tilt = CarMesh.anchor("dial_tilt")[0];
		needle("needle_rpm", "dial_rpm", tilt, DIAL_START + DIAL_SWEEP * MathHelper.clamp(cabin.rpm / RPM_MAX, 0f, 1f), matrices, consumer, light);
		needle("needle_speed", "dial_speed", tilt, DIAL_START + DIAL_SWEEP * MathHelper.clamp(cabin.kmh / KMH_MAX, 0f, 1f), matrices, consumer, light);
		needle("needle_fuel", "dial_fuel", tilt, FUEL_START + FUEL_SWEEP * cabin.fuel, matrices, consumer, light);
	}

	/** Needles are modelled in the dial plane pointing up; positive angles sweep clockwise as the driver sees it. */
	private void needle(String part, String anchor, float tilt, float angle, MatrixStack matrices, VertexConsumer consumer, int light) {
		float[] pivot = CarMesh.anchor(anchor);
		matrices.push();
		matrices.translate(pivot[0], pivot[1], pivot[2]);
		matrices.multiply(RotationAxis.POSITIVE_X.rotationDegrees(tilt));
		matrices.multiply(RotationAxis.POSITIVE_Z.rotationDegrees(angle));
		CarMesh.draw(part, matrices.peek(), consumer, light, NO_OVERLAY, 1f, 1f, 1f, 1f);
		matrices.pop();
	}

	private void drawGearLever(Cabin cabin, MatrixStack matrices, VertexConsumer consumer, int light) {
		float[] pivot = CarMesh.anchor("gear_pivot");
		float length = CarMesh.anchor("gear_len")[0];
		matrices.push();
		matrices.translate(pivot[0], pivot[1], pivot[2]);
		matrices.multiply(RotationAxis.POSITIVE_Z.rotationDegrees((float) Math.toDegrees(Math.atan2(-cabin.leverX, length))));
		matrices.multiply(RotationAxis.POSITIVE_X.rotationDegrees((float) Math.toDegrees(Math.atan2(cabin.leverZ, length))));
		CarMesh.draw("gear_lever", matrices.peek(), consumer, light, NO_OVERLAY, 1f, 1f, 1f, 1f);
		matrices.pop();
	}

	/** Parts hinged about a horizontal axis across the car: handbrake and pedals. */
	private void hinge(String part, String anchor, float degrees, MatrixStack matrices, VertexConsumer consumer, int light) {
		float[] pivot = CarMesh.anchor(anchor);
		matrices.push();
		matrices.translate(pivot[0], pivot[1], pivot[2]);
		matrices.multiply(RotationAxis.POSITIVE_X.rotationDegrees(degrees));
		CarMesh.draw(part, matrices.peek(), consumer, light, NO_OVERLAY, 1f, 1f, 1f, 1f);
		matrices.pop();
	}

	/** Additive overlays for every lamp that is lit, plus the headlight beams. */
	private void drawLamps(GolfEntity car, MatrixStack.Entry body, VertexConsumer glow, int light) {
		int lights = car.getLights();
		boolean blink = car.isBlinkLit();
		this.frontBumperLost = car.isBroken(GolfEntity.P_BUMPER_F);
		// A smashed lamp cluster stays dark
		int intact = (car.isBroken(GolfEntity.P_HEAD_L) ? 0 : CarMesh.FRONT_LEFT) | (car.isBroken(GolfEntity.P_HEAD_R) ? 0 : CarMesh.FRONT_RIGHT)
				| (car.isBroken(GolfEntity.P_TAIL_L) ? 0 : CarMesh.REAR_LEFT) | (car.isBroken(GolfEntity.P_TAIL_R) ? 0 : CarMesh.REAR_RIGHT);
		if (lights >= GolfEntity.LIGHTS_PARKING) {
			lamp("lt_park", body, glow, 0.75f, intact);
			lamp("lt_dash", body, glow, 0.55f, CarMesh.ALL);
		}
		if (lights == GolfEntity.LIGHTS_LOW) {
			lamp("lt_low", body, glow, 1f, intact);
		}
		if (car.isHighBeamOn()) {
			lamp("lt_high", body, glow, 1f, intact);
		}
		if (car.hasDriveFlag(GolfEntity.D_BRAKE)) {
			lamp("lt_brake", body, glow, 1f, intact);
		}
		if (car.isReverseLightOn()) {
			lamp("lt_rev", body, glow, 1f, intact);
		}
		if (blink && car.isSignalling(true)) {
			lamp("lt_left", body, glow, 1f, intact);
		}
		if (blink && car.isSignalling(false)) {
			lamp("lt_right", body, glow, 1f, intact);
		}
		if (lights == GolfEntity.LIGHTS_LOW) {
			// Beams are faint in daylight and strong in the dark
			float sky = LightmapTextureManager.getSkyLightCoordinates(light) / 15f;
			float day = car.getWorld() instanceof ClientWorld world ? world.getSkyBrightness(1f) : 1f;
			float strength = 0.10f + 0.34f * (1f - sky * day);
			lamp("beam_low", body, glow, strength, intact);
			if (car.isHighBeamOn()) {
				lamp("beam_high", body, glow, strength, intact);
			}
		}
	}

	private void lamp(String part, MatrixStack.Entry body, VertexConsumer glow, float strength, int quadrants) {
		CarMesh.drawLamps(part, body, glow, FULL_BRIGHT, NO_OVERLAY, strength, quadrants, this.frontBumperLost);
	}
}
