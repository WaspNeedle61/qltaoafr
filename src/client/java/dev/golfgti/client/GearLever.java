package dev.golfgti.client;

import dev.golfgti.GolfGti;
import dev.golfgti.client.render.CarMesh;
import dev.golfgti.client.render.MirrorRenderer;
import dev.golfgti.entity.GolfEntity;
import net.minecraft.client.MinecraftClient;
import net.minecraft.client.render.Camera;
import net.minecraft.client.util.math.MatrixStack;
import net.minecraft.sound.SoundCategory;
import net.minecraft.text.Text;
import net.minecraft.util.hit.EntityHitResult;
import net.minecraft.util.math.MathHelper;
import org.joml.Vector3f;

/**
 * The gear lever in the driver's hand: looking at the knob from the driver's seat and holding the attack button
 * takes hold of it, and the mouse then moves it through the H-shaped gate instead of turning the head.
 *
 * <p>The gate is measured in slots: columns -1 (fifth), 0 (third and fourth), 1 (first and second) and 2 (reverse)
 * across the car, rows +1 (forward) and -1 (back) along it, with neutral along the row between them.
 */
public final class GearLever {
	/** How close to the knob the driver has to look, in metres. */
	private static final float REACH = 0.13f;
	/** Slots of lever travel per metre the hand would move at the knob's distance. */
	private static final float GAIN = 0.6f;
	/** Row travel at which a gear starts to engage; short of it the lever is still in neutral. */
	private static final float BITE = 0.5f;
	private static final float ENGAGED = 0.8f;
	private static final float REVERSE_SPRING = 0.25f;

	private static GolfEntity held;
	private static float x;
	private static float z;
	private static boolean aimed;
	private static boolean wasAimed;
	private static int grindCooldown;

	// Where the knob was drawn in the last frame, relative to the eye, and the way the gate lies
	private static GolfEntity seen;
	private static long seenAt;
	private static float distance = 0.8f;
	private static final Vector3f ACROSS = new Vector3f();
	private static final Vector3f ALONG = new Vector3f();
	private static final Vector3f KNOB = new Vector3f();
	private static final Vector3f SCRATCH = new Vector3f();

	private GearLever() {
	}

	public static boolean isHeld(GolfEntity car) {
		return held == car;
	}

	public static boolean isHeld() {
		return held != null;
	}

	public static float x() {
		return x;
	}

	public static float z() {
		return z;
	}

	/** True while the attack button belongs to the lever rather than to whatever is outside the windscreen. */
	public static boolean claimsAttack() {
		if (held != null || aimed) {
			return true;
		}
		// A hand that misses the knob does not punch the car it is sitting in
		MinecraftClient client = MinecraftClient.getInstance();
		return client.player != null && client.player.getVehicle() instanceof GolfEntity car
				&& client.crosshairTarget instanceof EntityHitResult hit && hit.getEntity() == car;
	}

	private static GolfEntity drivenCar(MinecraftClient client) {
		if (client.player == null || client.currentScreen != null || !client.options.getPerspective().isFirstPerson()) {
			return null;
		}
		return client.player.getVehicle() instanceof GolfEntity car && car.getControllingPassenger() == client.player ? car : null;
	}

	/**
	 * Called by the renderer with the matrix at the foot of the lever and the knob's offset from it. Notes where the
	 * knob is on screen and returns whether it should be lit up as the thing the driver is looking at or holding.
	 */
	public static boolean look(GolfEntity car, MatrixStack.Entry pivot, float knobX, float knobY, float knobZ) {
		MinecraftClient client = MinecraftClient.getInstance();
		if (MirrorRenderer.isRendering() || drivenCar(client) != car) {
			return false;
		}
		Camera camera = client.gameRenderer.getCamera();
		pivot.getPositionMatrix().transformPosition(knobX, knobY, knobZ, KNOB);
		pivot.getPositionMatrix().transformDirection(1f, 0f, 0f, ACROSS).normalize();
		pivot.getPositionMatrix().transformDirection(0f, 0f, 1f, ALONG).normalize();
		Vector3f forward = camera.getHorizontalPlane();
		float depth = KNOB.dot(forward);
		float miss = SCRATCH.set(forward).mul(depth).sub(KNOB).length();
		distance = Math.max(0.2f, KNOB.length());
		seen = car;
		seenAt = System.nanoTime();
		aimed = depth > 0f && miss < REACH;
		return aimed || held == car;
	}

	public static void tick(MinecraftClient client) {
		GolfEntity car = drivenCar(client);
		if (car == null || seen != car || System.nanoTime() - seenAt > 500_000_000L) {
			aimed = false;
		}
		if (grindCooldown > 0) {
			grindCooldown--;
		}
		boolean button = car != null && client.options.attackKey.isPressed();
		if (held != null && (held != car || !button)) {
			held = null;
		}
		if (held == null && button && aimed) {
			held = car;
			int[] cell = cell(car.getGear());
			x = cell[0];
			z = cell[1];
		}
		if (aimed && !wasAimed && held == null) {
			client.inGameHud.setOverlayMessage(Text.translatable("golfgti.msg.lever", client.options.attackKey.getBoundKeyLocalizedText()), false);
		}
		wasAimed = aimed;
	}

	private static int[] cell(int gear) {
		return switch (gear) {
			case -1 -> new int[] {2, 1};
			case 1 -> new int[] {1, 1};
			case 2 -> new int[] {1, -1};
			case 3 -> new int[] {0, 1};
			case 4 -> new int[] {0, -1};
			case 5 -> new int[] {-1, 1};
			default -> new int[] {0, 0};
		};
	}

	/** The gear at the end of a column, or 0 where the gate has no slot. */
	private static int gearAt(int column, boolean forward) {
		return switch (column) {
			case 2 -> forward ? -1 : 0;
			case 1 -> forward ? 1 : 2;
			case 0 -> forward ? 3 : 4;
			case -1 -> forward ? 5 : 0;
			default -> 0;
		};
	}

	/**
	 * Takes a movement of the mouse, in the units the game turns the head by. Returns false if the lever is not
	 * in the driver's hand and the head should turn as usual.
	 */
	public static boolean drag(double dx, double dy) {
		GolfEntity car = held;
		MinecraftClient client = MinecraftClient.getInstance();
		if (car == null || drivenCar(client) != car) {
			return false;
		}
		// The hand moves with the mouse across the view; the lever follows as far as that lies along the gate
		Camera camera = client.gameRenderer.getCamera();
		Vector3f up = camera.getVerticalPlane();
		Vector3f left = camera.getDiagonalPlane();
		float sx = distance * (float) Math.toRadians(dx * 0.15);
		float sy = -distance * (float) Math.toRadians(dy * 0.15);
		float ax = -ACROSS.dot(left);
		float ay = ACROSS.dot(up);
		float bx = -ALONG.dot(left);
		float by = ALONG.dot(up);
		float det = ax * by - bx * ay;
		float across;
		float along;
		if (Math.abs(det) > 0.2f) {
			across = (sx * by - bx * sy) / det;
			along = (ax * sy - sx * ay) / det;
		} else {
			// Seen nearly edge on, the gate has no depth to speak of
			across = sx * ax + sy * ay;
			along = sx * bx + sy * by;
		}
		CarMesh.select(car);
		float[] pattern = CarMesh.anchor("gear_pattern");
		move(client, car, across / Math.max(pattern[0], 0.01f) * GAIN, along / Math.max(pattern[1], 0.01f) * GAIN);
		return true;
	}

	private static void move(MinecraftClient client, GolfEntity car, float dx, float dz) {
		int column = MathHelper.clamp(Math.round(x), -1, 2);
		if (Math.abs(z) > 0.12f) {
			// In a slot the lever only slides along it
			x = column;
		} else if (Math.abs(dx) >= Math.abs(dz)) {
			// Along the neutral row; a hand that is not square to the gate does not drop it into a slot on the way
			if (dx > 0f && x + dx > 1f) {
				// Reverse lies beyond first, against a spring: it takes a deliberate push to get there
				dx = Math.max(0f, 1f - x) + (dx - Math.max(0f, 1f - x)) * REVERSE_SPRING;
			}
			x = MathHelper.clamp(x + dx, -1f, 2f);
			column = MathHelper.clamp(Math.round(x), -1, 2);
			dz = -z;
		}
		float target = z + dz;
		// Pushed out of the neutral row, the lever finds the nearest slot
		float front = gearAt(column, true) != 0 ? 1f : 0f;
		float back = gearAt(column, false) != 0 ? -1f : 0f;
		target = MathHelper.clamp(target, back, front);
		int gear = gearAt(column, target > 0f);
		if (Math.abs(target) > BITE && gear != car.getGear()) {
			int gate = car.gearGate(gear);
			if (gate != GolfEntity.GATE_OPEN) {
				// The box will not take it: the lever stops against the gear
				target = Math.signum(target) * BITE;
				if (gate == GolfEntity.GATE_NEEDS_CLUTCH && grindCooldown == 0 && Math.abs(dz) > 0.01f) {
					grindCooldown = 12;
					client.world.playSound(car.getX(), car.getY(), car.getZ(), GolfGti.GRIND, SoundCategory.NEUTRAL, 0.7f, 0.9f + car.getRandom().nextFloat() * 0.2f, false);
					client.inGameHud.setOverlayMessage(Text.translatable("golfgti.msg.lever_clutch", DriverControls.clutch.getBoundKeyLocalizedText()), false);
				}
			}
		}
		if (Math.abs(target) > 0.12f) {
			x = column;
		}
		z = target;

		int wanted = car.getGear();
		if (Math.abs(z) >= ENGAGED) {
			wanted = gearAt(column, z > 0f);
		} else if (Math.abs(z) < BITE) {
			wanted = 0;
		}
		if (wanted != car.getGear() && car.selectGear(wanted) && wanted != 0) {
			client.world.playSound(car.getX(), car.getY(), car.getZ(), GolfGti.SHIFT, SoundCategory.NEUTRAL, 0.5f, 1.0f, false);
		}
	}
}
