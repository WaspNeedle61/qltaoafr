package dev.golfgti.client;

import dev.golfgti.GolfGti;
import dev.golfgti.client.config.GolfGtiConfig;
import dev.golfgti.entity.GolfEntity;
import net.minecraft.client.MinecraftClient;
import net.minecraft.client.font.TextRenderer;
import net.minecraft.client.gui.DrawContext;
import net.minecraft.client.render.RenderTickCounter;
import net.minecraft.client.util.math.MatrixStack;
import net.minecraft.text.Text;
import net.minecraft.util.Identifier;
import net.minecraft.util.math.MathHelper;
import net.minecraft.util.math.RotationAxis;

/** Instrument cluster shown to the driver: rev counter, speedometer, fuel, gear and warning lamps. */
public final class DashHud {
	private static final Identifier TEXTURE = GolfGti.id("textures/gui/cluster.png");
	private static final float SCALE = 0.62f;
	private static final int WIDTH = 256;
	private static final int HEIGHT = 112;

	private DashHud() {
	}

	public static void render(DrawContext context, RenderTickCounter tickCounter) {
		MinecraftClient client = MinecraftClient.getInstance();
		GolfGtiConfig config = GolfGtiConfig.get();
		if (client.player == null || client.options.hudHidden || !config.hud || !(client.player.getVehicle() instanceof GolfEntity car)
				|| car.getControllingPassenger() != client.player) {
			return;
		}
		float delta = tickCounter.getTickDelta(false);
		TextRenderer text = client.textRenderer;
		MatrixStack matrices = context.getMatrices();
		matrices.push();
		float scale = SCALE * config.hudScale / 100f;
		boolean right = config.hudCorner == GolfGtiConfig.Corner.BOTTOM_RIGHT || config.hudCorner == GolfGtiConfig.Corner.TOP_RIGHT;
		boolean bottom = config.hudCorner == GolfGtiConfig.Corner.BOTTOM_RIGHT || config.hudCorner == GolfGtiConfig.Corner.BOTTOM_LEFT;
		// The lamp row and radio line sit above the cluster, so a top corner leaves room for them
		matrices.translate(right ? context.getScaledWindowWidth() - WIDTH * scale - 4 : 4, bottom ? context.getScaledWindowHeight() - HEIGHT * scale - 4 : 20, 0);
		matrices.scale(scale, scale, 1f);
		context.drawTexture(TEXTURE, 0, 0, 0f, 0f, WIDTH, HEIGHT, 256, 256);

		boolean ignitionOn = car.getEngineState() != GolfEntity.ENGINE_OFF;
		float rpm = MathHelper.lerp(delta, car.prevRpm, car.getRpm());
		float kmh = Math.abs(car.getSpeed()) * 3.6f;
		needle(context, 58, 56, 40, -135f + 270f * MathHelper.clamp(rpm / 7000f, 0f, 1f));
		needle(context, 198, 56, 40, -135f + 270f * MathHelper.clamp(kmh / 220f, 0f, 1f));
		needle(context, 128, 84, 17, -60f + 120f * MathHelper.clamp(car.getFuel() / car.spec.tank, 0f, 1f));
		needle(context, 128, 105, 12, -50f + 100f * car.getTemp());

		// Warning lamps for the things that wear out or get forgotten, in a row above the cluster
		boolean slow = car.age % 16 < 8;
		int lampX = WIDTH - 14;
		if (!car.spec.bike && !car.isBelted(client.player) && (Math.abs(car.getSpeed()) < 3f || slow)) {
			lamp(context, 3, lampX, -15, 1);
		}
		if (car.getTyreWear() > 0.8f || (car.getParts() & (GolfEntity.P_TYRE * 15 | GolfEntity.P_WHEEL * 15)) != 0) {
			lamp(context, 4, lampX - 14, -15, 1);
		}
		if (car.brakeHeat > 0.6f) {
			lamp(context, 2, lampX - 28, -15, 1);
		}
		if (car.getTemp() > 0.85f && slow) {
			lamp(context, 1, lampX - 42, -15, 1);
		}
		if (car.getEngineState() == GolfEntity.ENGINE_CRANKING || car.isEngineRunning() && (car.getEngineHealth() < 0.3f || car.getRpm() < car.spec.idleRpm * 0.67f)) {
			lamp(context, 0, lampX - 56, -15, 1);
		}

		boolean blink = car.isBlinkLit();
		if (car.isSignalling(true) && blink) {
			lamp(context, 0, 109, 5, 0);
		}
		if (car.isSignalling(false) && blink) {
			lamp(context, 1, 135, 5, 0);
		}
		if (car.isHighBeamOn()) {
			lamp(context, 2, 122, 5, 0);
		} else if (car.getLights() != GolfEntity.LIGHTS_OFF) {
			lamp(context, 3, 122, 5, 0);
		}
		if (car.hasSwitch(GolfEntity.F_HANDBRAKE)) {
			lamp(context, 4, 109, 19, 0);
		}
		if (car.getFuel() < 7f) {
			lamp(context, 5, 135, 19, 0);
		}
		// The engine lamp flickers once the engine is hurt or losing coolant
		boolean engineFault = car.getEngineHealth() < 0.6f || car.isBroken(GolfEntity.P_RADIATOR);
		if (!car.isEngineRunning() || engineFault && car.age % 12 < 6) {
			lamp(context, 6, 122, 19, 0);
		}
		if (car.hasSwitch(GolfEntity.F_HAZARD) && blink) {
			lamp(context, 7, 109, 34, 0);
		}
		if (car.hasSwitch(GolfEntity.F_WIPERS)) {
			lamp(context, 8, 135, 34, 0);
		}

		int gear = car.getGear();
		String gearName = gear < 0 ? "R" : gear == 0 ? "N" : Integer.toString(gear);
		matrices.push();
		matrices.translate(128, 35, 0);
		matrices.scale(1.6f, 1.6f, 1f);
		context.drawCenteredTextWithShadow(text, gearName, 0, 0, gear < 0 ? 0xFFFF5040 : ignitionOn ? 0xFFFFFFFF : 0xFF909090);
		matrices.pop();
		if (car.isManualClutch()) {
			context.drawCenteredTextWithShadow(text, Text.translatable("golfgti.hud.manual"), 128, 50, 0xFFFFB84A);
		}
		if (car.hasSwitch(GolfEntity.F_AUTO_SHIFT)) {
			context.drawCenteredTextWithShadow(text, Text.translatable("golfgti.hud.auto"), 128, 50, 0xFF60DC5A);
		}
		boolean mph = config.units == GolfGtiConfig.Units.MPH;
		context.drawCenteredTextWithShadow(text, Integer.toString(Math.round(mph ? kmh * 0.621371f : kmh)), 198, 84, 0xFFE8E8E0);
		context.drawCenteredTextWithShadow(text, mph ? String.format("%06.1f mi", car.getOdometer() * 0.621371f) : String.format("%06.1f km", car.getOdometer()), 58, 84, 0xFFA8A8B0);
		if (!car.getRadioTrack().isEmpty()) {
			String playing = text.trimToWidth(dev.golfgti.client.radio.TrackLibrary.displayName(car.getRadioTrack()), 160);
			context.drawTextWithShadow(text, Text.translatable("golfgti.radio.now_playing", playing), 4, -11, 0xFFFFB84A);
		}
		matrices.pop();
	}

	private static void needle(DrawContext context, int cx, int cy, int length, float degrees) {
		MatrixStack matrices = context.getMatrices();
		matrices.push();
		matrices.translate(cx, cy, 0);
		matrices.multiply(RotationAxis.POSITIVE_Z.rotationDegrees(degrees));
		context.fill(-1, -length, 1, 5, 0xFFE8402C);
		context.fill(-3, -3, 3, 3, 0xFF2A2A2E);
		matrices.pop();
	}

	/** Lamp sprites are 24px cells in two rows of the sheet, at y=128 and y=152. */
	private static void lamp(DrawContext context, int index, int x, int y, int row) {
		context.drawTexture(TEXTURE, x, y, 12, 12, index * 24f, 128f + row * 24f, 24, 24, 256, 256);
	}
}
