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
	private static KeyBinding autoShift;
	private static KeyBinding lights;
	private static KeyBinding highBeam;
	private static KeyBinding signalLeft;
	private static KeyBinding signalRight;
	private static KeyBinding hazard;
	private static KeyBinding horn;
	private static KeyBinding wipers;
	static KeyBinding clutch;
	private static KeyBinding window;
	private static KeyBinding manualClutch;
	private static KeyBinding seatBelt;
	private static KeyBinding tool;
	private static KeyBinding lock;
	private static KeyBinding bladeFloat;
	private static KeyBinding bladeTiltLeft;
	private static KeyBinding bladeTiltRight;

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
		autoShift = key("auto_shift", GLFW.GLFW_KEY_M);
		lights = key("lights", GLFW.GLFW_KEY_H);
		highBeam = key("high_beam", GLFW.GLFW_KEY_J);
		signalLeft = key("signal_left", GLFW.GLFW_KEY_COMMA);
		signalRight = key("signal_right", GLFW.GLFW_KEY_PERIOD);
		hazard = key("hazard", GLFW.GLFW_KEY_N);
		horn = key("horn", GLFW.GLFW_KEY_B);
		wipers = key("wipers", GLFW.GLFW_KEY_Y);
		clutch = key("clutch", GLFW.GLFW_KEY_G);
		window = key("window", GLFW.GLFW_KEY_V);
		manualClutch = key("manual_clutch", GLFW.GLFW_KEY_K);
		seatBelt = key("seat_belt", GLFW.GLFW_KEY_O);
		tool = key("tool", GLFW.GLFW_KEY_R);
		lock = key("lock", GLFW.GLFW_KEY_U);
		bladeFloat = key("blade_float", GLFW.GLFW_KEY_X);
		bladeTiltLeft = key("blade_tilt_left", GLFW.GLFW_KEY_LEFT_BRACKET);
		bladeTiltRight = key("blade_tilt_right", GLFW.GLFW_KEY_RIGHT_BRACKET);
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
		while (window.wasPressed()) {
			if (seated) {
				send(CarActionPayload.WINDOW);
			}
		}
		GolfEntity car = seated && client.player.getVehicle() instanceof GolfEntity c && c.getControllingPassenger() == client.player ? c : null;
		if (car == null) {
			// Drop presses made on foot so they do not fire on the next drive
			for (KeyBinding binding : new KeyBinding[] {ignition, autoShift, lights, highBeam, signalLeft, signalRight, hazard, wipers, manualClutch, tool, bladeFloat, bladeTiltLeft, bladeTiltRight, lock}) {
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
					ignition.getBoundKeyLocalizedText(), options.attackKey.getBoundKeyLocalizedText(),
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
		while (lock.wasPressed()) {
			send(CarActionPayload.LOCK);
		}
		while (tool.wasPressed()) {
			send(CarActionPayload.TOOL);
		}
		while (bladeFloat.wasPressed()) {
			send(CarActionPayload.BLADE_FLOAT);
		}
		while (bladeTiltLeft.wasPressed()) {
			send(CarActionPayload.BLADE_TILT_LEFT);
		}
		while (bladeTiltRight.wasPressed()) {
			send(CarActionPayload.BLADE_TILT_RIGHT);
		}
		while (signalLeft.wasPressed()) {
			send(CarActionPayload.SIGNAL_LEFT);
			signalArmed = false;
		}
		while (signalRight.wasPressed()) {
			send(CarActionPayload.SIGNAL_RIGHT);
			signalArmed = false;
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
