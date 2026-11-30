package dev.golfgti.tuning;

import dev.golfgti.entity.VehicleSpec;

/**
 * What the customs workshop can fit to a car it takes in. Every slot holds the number of the option fitted, 0 being the car as
 * it left the factory; all of them pack into one long, three bits a slot, which is what the car carries and saves.
 */
public final class Tuning {
	private Tuning() {
	}

	/** How the workshop goes about fitting a part, which decides what it sounds like. */
	public enum Work {
		SPRAY, WELD, WRENCH, RATCHET, DYNO, NEON
	}

	public enum Group {
		BODY, PERFORMANCE
	}

	/** The workshop takes in the cars it has parts for: the Golf, the Porsche 944 and the Mercedes-Benz 190 E. */
	public static boolean fits(VehicleSpec spec) {
		return spec == VehicleSpec.GOLF || spec.id.equals("coupe") || spec.id.equals("saloon");
	}

	public enum Slot {
		FINISH("finish", Group.BODY, Work.SPRAY, 0, 4, 6, 4, 12),
		LIVERY("livery", Group.BODY, Work.SPRAY, 0, 3, 3, 3, 4, 3),
		FRONT_BUMPER("front_bumper", Group.BODY, Work.WELD, 0, 4, 6, 8),
		REAR_BUMPER("rear_bumper", Group.BODY, Work.WELD, 0, 5, 7),
		SKIRTS("skirts", Group.BODY, Work.WELD, 0, 4, 9),
		SPOILER("spoiler", Group.BODY, Work.WELD, 0, 4, 5, 10),
		BONNET("bonnet", Group.BODY, Work.WELD, 0, 4, 6),
		WHEELS("wheels", Group.BODY, Work.WRENCH, 0, 6, 8, 8, 10, 7),
		RIM_COLOR("rim_color", Group.BODY, Work.SPRAY, 0, 2, 2, 2, 2, 2, 2, 2),
		TINT("tint", Group.BODY, Work.SPRAY, 0, 2, 3, 4),
		NEON("neon", Group.BODY, Work.NEON, 0, 6, 6, 6, 6, 6, 6, 6),
		HEADLIGHTS("headlights", Group.BODY, Work.RATCHET, 0, 4, 3),
		ENGINE("engine", Group.PERFORMANCE, Work.DYNO, 0, 8, 16, 28, 45),
		TURBO("turbo", Group.PERFORMANCE, Work.DYNO, 0, 24, 40),
		EXHAUST("exhaust", Group.PERFORMANCE, Work.RATCHET, 0, 5, 8, 12),
		TRANSMISSION("transmission", Group.PERFORMANCE, Work.RATCHET, 0, 6, 14, 24),
		BRAKES("brakes", Group.PERFORMANCE, Work.WRENCH, 0, 5, 10, 18),
		SUSPENSION("suspension", Group.PERFORMANCE, Work.WRENCH, 0, 4, 8, 13, 20),
		TYRES("tyres", Group.PERFORMANCE, Work.WRENCH, 0, 6, 12, 8),
		ARMOUR("armour", Group.PERFORMANCE, Work.WELD, 0, 10, 20, 32),
		HORN("horn", Group.PERFORMANCE, Work.RATCHET, 0, 2, 2, 2);

		public static final Slot[] ALL = values();

		public final String key;
		public final Group group;
		public final Work work;
		private final int[] prices;

		Slot(String key, Group group, Work work, int... prices) {
			this.key = key;
			this.group = group;
			this.work = work;
			this.prices = prices;
		}

		public int options() {
			return this.prices.length;
		}

		/** In emeralds. */
		public int price(int option) {
			return option >= 0 && option < this.prices.length ? this.prices[option] : 0;
		}

		public int of(long mods) {
			int value = (int) (mods >>> ordinal() * 3 & 7);
			return value < this.prices.length ? value : 0;
		}

		public long with(long mods, int option) {
			int shift = ordinal() * 3;
			return mods & ~(7L << shift) | (long) (option & 7) << shift;
		}

		public String nameKey() {
			return "golfgti.customs.slot." + this.key;
		}

		public String optionKey(int option) {
			return "golfgti.customs." + this.key + "." + option;
		}
	}

	/** The paint shop's colour chart: what a respray costs, and the colours on it. */
	public static final int PAINT_PRICE = 2;
	public static final int[] PAINTS = {
			0xC4161C, 0xE8E8E4, 0x16181B, 0x8A8F96, 0x3D4248, 0x1C3F94, 0x2E7BC4, 0x0E5B3A,
			0x6FA23A, 0xF2C511, 0xE8721C, 0x7A1420, 0x5B2A86, 0xE35FA0, 0x18A7A0, 0x8B5A2B,
			0xD9C9A3, 0x243447, 0xA8D8EA, 0xB5F23C,
	};
	public static final String[] PAINT_KEYS = {
			"mars_red", "alpine_white", "black", "diamond_silver", "graphite", "royal_blue", "miami_blue", "racing_green",
			"lime", "jazz_yellow", "tornado_orange", "burgundy", "violet", "hot_pink", "teal", "bronze",
			"sand", "midnight", "ice_blue", "acid_green",
	};

	/** Multipliers for the rim colours; the rims themselves are bright alloy. */
	public static final int[] RIM_COLORS = {0xFFFFFF, 0x2A2B2E, 0x6E7278, 0xF4F4F0, 0xE0B040, 0xA8703C, 0xD0282C, 0x2C5BD0};
	/** Underglow colours, from option 1. */
	public static final int[] NEON_COLORS = {0, 0xFFFFFF, 0x2A6BFF, 0x30FF58, 0xFF2A2A, 0xB040FF, 0xFF8A1E, 0x20E8F0};
	/** Headlamp bulb tints. */
	public static final int[] LAMP_COLORS = {0xFFFFFF, 0xC8DCFF, 0xFFE070};

	private static final double[] ENGINE = {1.0, 1.10, 1.22, 1.36, 1.55};
	private static final double[] BOOST = {0.0, 0.28, 0.45};
	private static final double[] BOOST_FROM = {0, 2200, 3000};
	private static final double[] BOOST_LAG = {0, 0.16, 0.09};
	private static final double[] EXHAUST = {1.0, 1.02, 1.04, 1.07};
	private static final double[] FINAL_DRIVE = {1.0, 1.0, 1.04, 1.08};
	private static final double[] SHIFT_TIME = {1.0, 0.6, 0.45, 0.25};
	private static final double[] BRAKES = {1.0, 1.10, 1.20, 1.32};
	private static final float[] BRAKE_HEAT = {1.0f, 0.85f, 0.7f, 0.5f};
	private static final float[] RIDE_DROP = {0f, 0.03f, 0.05f, 0.07f, 0.09f};
	private static final double[] CORNERING = {1.0, 1.03, 1.06, 1.10, 1.14};
	private static final float[] BODY_ROLL = {1f, 0.85f, 0.7f, 0.55f, 0.4f};
	private static final double[] TYRE_GRIP = {1.0, 1.07, 1.15, 0.97};
	private static final double[] TYRE_OFFROAD = {0, 0, 0, 0.45};
	private static final float[] ARMOUR = {1f, 1.25f, 1.6f, 2f};
	private static final double[] WING_GRIP = {0, 0.02, 0.03, 0.07};
	private static final double[] WING_DRAG = {0, 0.0, 0.01, 0.04};
	private static final float[] TINT = {0f, 0.25f, 0.42f, 0.6f};
	private static final float[] EXHAUST_LOUDNESS = {1f, 1.12f, 1.22f, 1.45f};

	public static double enginePower(long mods) {
		return ENGINE[Slot.ENGINE.of(mods)] * EXHAUST[Slot.EXHAUST.of(mods)];
	}

	/** Extra torque, as a share, at full boost. */
	public static double boost(long mods) {
		return BOOST[Slot.TURBO.of(mods)];
	}

	/** Boost the turbo is heading for at these revs and this much throttle, 0 to 1. */
	public static double boostTarget(long mods, double rpm, double throttle) {
		int turbo = Slot.TURBO.of(mods);
		if (turbo == 0) {
			return 0;
		}
		return throttle * Math.max(0, Math.min(1, (rpm - BOOST_FROM[turbo]) / 2000.0));
	}

	/** How much of the way to its target the boost gets in one tick: a big turbo takes its time. */
	public static double boostLag(long mods) {
		return BOOST_LAG[Slot.TURBO.of(mods)];
	}

	public static double finalDrive(long mods) {
		return FINAL_DRIVE[Slot.TRANSMISSION.of(mods)];
	}

	public static double shiftTime(long mods) {
		return SHIFT_TIME[Slot.TRANSMISSION.of(mods)];
	}

	public static double brakes(long mods) {
		return BRAKES[Slot.BRAKES.of(mods)];
	}

	public static float brakeHeat(long mods) {
		return BRAKE_HEAT[Slot.BRAKES.of(mods)];
	}

	/** How far the body sits below its standard ride height, in metres. */
	public static float rideDrop(long mods) {
		return RIDE_DROP[Slot.SUSPENSION.of(mods)];
	}

	public static double cornering(long mods) {
		return CORNERING[Slot.SUSPENSION.of(mods)];
	}

	public static float bodyRoll(long mods) {
		return BODY_ROLL[Slot.SUSPENSION.of(mods)];
	}

	/** Tyre grip, with what a wing presses out of the air at this speed in m/s. */
	public static double grip(long mods, double speed) {
		return TYRE_GRIP[Slot.TYRES.of(mods)] * (1 + WING_GRIP[Slot.SPOILER.of(mods)] * Math.min(1, speed * speed / 1600));
	}

	public static double offroad(long mods) {
		return TYRE_OFFROAD[Slot.TYRES.of(mods)];
	}

	public static double drag(long mods) {
		return 1 + WING_DRAG[Slot.SPOILER.of(mods)];
	}

	public static float armour(long mods) {
		return ARMOUR[Slot.ARMOUR.of(mods)];
	}

	/** Opacity of the film on the windows. */
	public static float tint(long mods) {
		return TINT[Slot.TINT.of(mods)];
	}

	public static float exhaustLoudness(long mods) {
		return EXHAUST_LOUDNESS[Slot.EXHAUST.of(mods)];
	}

	// The four bars of the workshop's sheet, 0 to 1

	/** Speed, acceleration, braking and handling of a car with these fittings; a standard Golf is the yardstick. */
	public static float[] stats(VehicleSpec spec, long mods) {
		float[] start = switch (spec.id) {
			case "coupe" -> new float[] {0.16f, 0.14f, 0.08f, 0.10f};
			case "saloon" -> new float[] {0.03f, -0.03f, 0.03f, 0.02f};
			default -> new float[4];
		};
		return new float[] {clamp(statSpeed(mods) + start[0]), clamp(statAcceleration(mods) + start[1]),
				clamp(statBraking(mods) + start[2]), clamp(statHandling(mods) + start[3])};
	}

	public static float statSpeed(long mods) {
		double power = enginePower(mods) * (1 + boost(mods));
		return clamp(0.52 + 0.95 * (Math.cbrt(power / drag(mods)) - 1) - 1.2 * (finalDrive(mods) - 1));
	}

	public static float statAcceleration(long mods) {
		double power = enginePower(mods) * (1 + 0.8 * boost(mods));
		return clamp(0.40 + 0.34 * (power - 1) + 1.4 * (finalDrive(mods) - 1) + 0.07 * (1 - shiftTime(mods)) + 0.5 * (TYRE_GRIP[Slot.TYRES.of(mods)] - 1));
	}

	public static float statBraking(long mods) {
		return clamp(0.45 + 1.3 * (brakes(mods) - 1) + 0.8 * (TYRE_GRIP[Slot.TYRES.of(mods)] - 1) + 0.1 * (1 - brakeHeat(mods)));
	}

	public static float statHandling(long mods) {
		return clamp(0.45 + 2.2 * (cornering(mods) - 1) + 1.2 * (TYRE_GRIP[Slot.TYRES.of(mods)] - 1) + 2.0 * WING_GRIP[Slot.SPOILER.of(mods)]);
	}

	private static float clamp(double value) {
		return (float) Math.max(0.04, Math.min(1.0, value));
	}
}
