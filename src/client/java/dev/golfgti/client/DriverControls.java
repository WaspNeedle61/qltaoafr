package dev.golfgti.client;

import dev.golfgti.GolfGti;
import dev.golfgti.entity.GolfEntity;
import dev.golfgti.net.CarActionPayload;
import net.fabricmc.fabric.api.client.keybinding.v1.KeyBindingHelper;
import net.fabricmc.fabric.api.client.networking.v1.ClientPlayNetworking;
import net.minecraft.client.MinecraftClient;
import net.minecraft.client.option.GameOptions;
import net.minecraft.client.option.KeyBinding;
import net.minecraft.client.util.InputUtil;
import net.minecraft.sound.SoundCategory;
import net.minecraft.text.Text;
import org.lwjgl.glfw.GLFW;

/** Reads the driver's keys: pedals and steering feed the local simulation, switches go to the server. */
public final class DriverControls {
	private static final String CATEGORY = "key.categories.golfgti";

	private static KeyBinding ignition;
	private static KeyBinding shiftUp;
	private static KeyBinding shiftDown;
	private static KeyBinding autoShift;
	private static KeyBinding lights;
	private static KeyBinding highBeam;
	private static KeyBinding signalLeft;
	private static KeyBinding signalRight;
	private static KeyBinding hazard;
	private static KeyBinding horn;
	private static KeyBinding wipers;
	private static KeyBinding clutch;
	private static KeyBinding manualClutch;
	private static KeyBinding seatBelt;

	private static boolean hornHeld;
	private static boolean wasDriving;
	private static boolean signalArmed;
	private static boolean lastBlinkLit;

	private DriverControls() {
	}

	private static KeyBinding key(String name, int code) {
		return KeyBindingHelper.registerKeyBinding(new KeyBinding("key.golfgti." + name, InputUtil.Type.KEYSYM, code, CATEGORY));
	}

	public static void register() {
		ignition = key("ignition", GLFW.GLFW_KEY_I);
		shiftUp = key("shift_up", GLFW.GLFW_KEY_R);
		shiftDown = key("shift_down", GLFW.GLFW_KEY_V);
		autoShift = key("auto_shift", GLFW.GLFW_KEY_M);
		lights = key("lights", GLFW.GLFW_KEY_H);
		highBeam = key("high_beam", GLFW.GLFW_KEY_J);
		signalLeft = key("signal_left", GLFW.GLFW_KEY_COMMA);
		signalRight = key("signal_right", GLFW.GLFW_KEY_PERIOD);
		hazard = key("hazard", GLFW.GLFW_KEY_N);
		horn = key("horn", GLFW.GLFW_KEY_B);
		wipers = key("wipers", GLFW.GLFW_KEY_Y);
		clutch = key("clutch", GLFW.GLFW_KEY_G);
		manualClutch = key("manual_clutch", GLFW.GLFW_KEY_K);
		seatBelt = key("seat_belt", GLFW.GLFW_KEY_O);
	}

	private static void send(int action) {
		ClientPlayNetworking.send(new CarActionPayload(action));
	}

	public static void tick(MinecraftClient client) {
		// The belt is each occupant's own business
		boolean seated = client.player != null && client.player.getVehicle() instanceof GolfEntity;
		while (seatBelt.wasPressed()) {
			if (seated) {
				send(CarActionPayload.SEATBELT);
			}
		}
		GolfEntity car = seated && client.player.getVehicle() instanceof GolfEntity c && c.getControllingPassenger() == client.player ? c : null;
		if (car == null) {
			// Drop presses made on foot so they do not fire on the next drive
			for (KeyBinding binding : new KeyBinding[] {ignition, shiftUp, shiftDown, autoShift, lights, highBeam, signalLeft, signalRight, hazard, wipers, manualClutch}) {
				while (binding.wasPressed()) {
				}
			}
			hornHeld = false;
			wasDriving = false;
			return;
		}

		GameOptions options = client.options;
		boolean free = client.currentScreen == null;
		car.inThrottle = free && options.forwardKey.isPressed() ? 1f : 0f;
		car.inBrake = free && options.backKey.isPressed() ? 1f : 0f;
		car.inSteer = free ? (options.leftKey.isPressed() ? 1f : 0f) - (options.rightKey.isPressed() ? 1f : 0f) : 0f;
		car.inClutch = free && clutch.isPressed() ? 1f : 0f;

		if (!wasDriving) {
			wasDriving = true;
			while (options.jumpKey.wasPressed()) {
			}
			client.inGameHud.setOverlayMessage(Text.translatable("golfgti.msg.hint",
					ignition.getBoundKeyLocalizedText(), shiftUp.getBoundKeyLocalizedText(), shiftDown.getBoundKeyLocalizedText(),
					lights.getBoundKeyLocalizedText(), options.jumpKey.getBoundKeyLocalizedText()), false);
		}

		while (ignition.wasPressed()) {
			send(CarActionPayload.IGNITION);
		}
		while (lights.wasPressed()) {
			send(CarActionPayload.LIGHTS);
		}
		while (highBeam.wasPressed()) {
			send(CarActionPayload.HIGH_BEAM);
		}
		while (hazard.wasPressed()) {
			send(CarActionPayload.HAZARD);
		}
		while (wipers.wasPressed()) {
			send(CarActionPayload.WIPERS);
		}
		while (autoShift.wasPressed()) {
			send(CarActionPayload.AUTO_SHIFT);
		}
		while (manualClutch.wasPressed()) {
			send(CarActionPayload.MANUAL_CLUTCH);
		}
		while (signalLeft.wasPressed()) {
			send(CarActionPayload.SIGNAL_LEFT);
			signalArmed = false;
		}
		while (signalRight.wasPressed()) {
			send(CarActionPayload.SIGNAL_RIGHT);
			signalArmed = false;
		}
		while (shiftUp.wasPressed()) {
			shift(client, car, 1);
		}
		while (shiftDown.wasPressed()) {
			shift(client, car, -1);
		}

		// The handbrake lever shares the jump key (nothing else uses its press count while seated)
		while (options.jumpKey.wasPressed()) {
			send(CarActionPayload.HANDBRAKE);
		}

		boolean hornNow = free && horn.isPressed();
		if (hornNow != hornHeld) {
			send(hornNow ? CarActionPayload.HORN_ON : CarActionPayload.HORN_OFF);
			hornHeld = hornNow;
		}

		selfCancelIndicator(car);
		relayTick(client, car);
	}

	private static void shift(MinecraftClient client, GolfEntity car, int direction) {
		if (car.shift(direction)) {
			client.world.playSound(car.getX(), car.getY(), car.getZ(), GolfGti.SHIFT, SoundCategory.NEUTRAL, 0.5f, 1.0f, false);
		}
	}

	/** Like the real stalk: once the wheel has been turned into the corner, straightening it cancels the indicator. */
	private static void selfCancelIndicator(GolfEntity car) {
		boolean left = car.hasSwitch(GolfEntity.F_LEFT);
		boolean right = car.hasSwitch(GolfEntity.F_RIGHT);
		if (!left && !right) {
			signalArmed = false;
			return;
		}
		float into = left ? car.getSteer() : -car.getSteer();
		if (into > 0.5f) {
			signalArmed = true;
		} else if (signalArmed && into < 0.1f) {
			signalArmed = false;
			send(CarActionPayload.SIGNAL_OFF);
		}
	}

	private static void relayTick(MinecraftClient client, GolfEntity car) {
		boolean signalling = car.isSignalling(true) || car.isSignalling(false);
		boolean lit = signalling && car.isBlinkLit();
		if (signalling && lit != lastBlinkLit) {
			client.world.playSound(car.getX(), car.getY(), car.getZ(), lit ? GolfGti.BLINKER_ON : GolfGti.BLINKER_OFF, SoundCategory.NEUTRAL, 0.35f, 1.0f, false);
		}
		lastBlinkLit = lit;
	}
}
