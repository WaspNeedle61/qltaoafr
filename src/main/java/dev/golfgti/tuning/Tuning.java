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

	/** The workshop takes in what it has parts for: the Golf and every vehicle of the fleet. */
	public static boolean fits(VehicleSpec spec) {
		return spec == VehicleSpec.GOLF || switch (spec.id) {
			case "coupe", "saloon", "estate" -> true;
			default -> offroader(spec) || truck(spec) || dozer(spec);
		};
	}

	/**
	 * An off-road truck is tuned another way: bull bars and winches for bumpers, steps for skirts, gear in the bed
	 * for a spoiler, lift kits where a car is lowered, and tyres for mud rather than for the track.
	 */
	public static boolean offroader(VehicleSpec spec) {
		return spec.id.equals("pickup") || spec.id.equals("crew_pickup");
	}

	/** A lorry: bull bar, sun visor and lamps over the cab, stacks, trims on its wheels, a livery on its body. */
	public static boolean truck(VehicleSpec spec) {
		return spec.id.equals("box_truck") || spec.id.equals("dump_truck");
	}

	/** The crawler has blades, a ripper and guards of its own, and no wheels to dress. */
	public static boolean dozer(VehicleSpec spec) {
		return spec.tracked;
	}

	/** Whether the workshop offers this slot for the vehicle at all: a crawler has no wheels, tyres, springs or sills. */
	public static boolean applies(VehicleSpec spec, Slot slot) {
		if (dozer(spec)) {
			return switch (slot) {
				case WHEELS, RIM_COLOR, TYRES, SUSPENSION, SKIRTS -> false;
				default -> true;
			};
		}
		if (truck(spec)) {
			return slot != Slot.RIM_COLOR;
		}
		return true;
	}

	/** The slots offered for this vehicle, in the order of the sheet. */
	public static Slot[] slots(VehicleSpec spec) {
		return java.util.Arrays.stream(Slot.ALL).filter(slot -> applies(spec, slot)).toArray(Slot[]::new);
	}

	/** How many options, the standard one included, a slot has on this vehicle. */
	public static int options(VehicleSpec spec, Slot slot) {
		if (!applies(spec, slot)) {
			return 1;
		}
		if (truck(spec)) {
			return switch (slot) {
				case SKIRTS, BONNET -> 2;
				case WHEELS, LIVERY -> 4;
				case SUSPENSION, TYRES -> 3;
				default -> slot.options();
			};
		}
		if (dozer(spec)) {
			return switch (slot) {
				case REAR_BUMPER, BONNET, EXHAUST -> 2;
				case SPOILER -> 3;
				case LIVERY -> 4;
				default -> slot.options();
			};
		}
		return slot.options();
	}

	/** Which set of names a slot's options go by on this vehicle: "" for the Golf's. */
	private static String variant(VehicleSpec spec, Slot slot) {
		if (slot == Slot.ENGINE) {
			return spec == VehicleSpec.GOLF ? "" : spec.id;
		}
		if (spec.id.equals("crew_pickup") && (slot == Slot.SPOILER || slot == Slot.BONNET)) {
			// The Defender carries a rack on its cab roof, and breathes through a snorkel
			return "defender";
		}
		if (offroader(spec)) {
			return switch (slot) {
				case FRONT_BUMPER, REAR_BUMPER, SKIRTS, SPOILER, WHEELS, EXHAUST, SUSPENSION, TYRES, ARMOUR -> "offroad";
				default -> "";
			};
		}
		if (truck(spec)) {
			return switch (slot) {
				case FRONT_BUMPER, REAR_BUMPER, SKIRTS, SPOILER, BONNET, WHEELS, EXHAUST, LIVERY, SUSPENSION, TYRES -> "truck";
				default -> "";
			};
		}
		if (dozer(spec)) {
			return switch (slot) {
				case FRONT_BUMPER, REAR_BUMPER, SPOILER, BONNET, EXHAUST, LIVERY -> "dozer";
				default -> "";
			};
		}
		return spec.id.equals("estate") && slot == Slot.SPOILER ? "estate" : "";
	}

	/** The slot's own name, where a vehicle's set of parts changes what the slot holds. */
	public static String nameKey(VehicleSpec spec, Slot slot) {
		String variant = variant(spec, slot);
		boolean renamed = switch (variant) {
			case "offroad" -> slot == Slot.SKIRTS || slot == Slot.SPOILER;
			case "estate" -> slot == Slot.SPOILER;
			case "defender" -> slot == Slot.SPOILER;
			case "truck" -> slot == Slot.SKIRTS || slot == Slot.SPOILER || slot == Slot.BONNET || slot == Slot.LIVERY;
			case "dozer" -> slot == Slot.FRONT_BUMPER || slot == Slot.REAR_BUMPER || slot == Slot.SPOILER || slot == Slot.BONNET;
			default -> false;
		};
		return renamed ? slot.nameKey() + "_" + variant : slot.nameKey();
	}

	public static String optionKey(VehicleSpec spec, Slot slot, int option) {
		String variant = variant(spec, slot);
		return variant.isEmpty() ? slot.optionKey(option) : "golfgti.customs." + slot.key + "_" + variant + "." + option;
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
	// The off-road truck's suspension slot holds lift kits, and its tyres are standard, all-terrain, mud-terrain and street
	private static final float[] LIFT = {0f, 0.04f, 0.08f, 0.12f, 0.16f};
	private static final double[] LIFT_OFFROAD = {0, 0.05, 0.10, 0.15, 0.20};
	private static final double[] LIFT_CORNERING = {1.0, 0.99, 0.97, 0.95, 0.96};
	private static final float[] LIFT_ROLL = {1f, 1.05f, 1.15f, 1.25f, 1.1f};
	private static final double[] MUD_GRIP = {1.0, 1.0, 0.95, 1.10};
	private static final double[] MUD_OFFROAD = {0, 0.20, 0.40, -0.10};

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
	/** Negative for a truck on a lift kit. */
	public static float rideDrop(VehicleSpec spec, long mods) {
		return lifted(spec) ? -LIFT[Slot.SUSPENSION.of(mods)] : RIDE_DROP[Slot.SUSPENSION.of(mods)];
	}

	public static double cornering(VehicleSpec spec, long mods) {
		return lifted(spec) ? LIFT_CORNERING[Slot.SUSPENSION.of(mods)] : CORNERING[Slot.SUSPENSION.of(mods)];
	}

	public static float bodyRoll(VehicleSpec spec, long mods) {
		return lifted(spec) ? LIFT_ROLL[Slot.SUSPENSION.of(mods)] : BODY_ROLL[Slot.SUSPENSION.of(mods)];
	}

	private static double tyreGrip(VehicleSpec spec, long mods) {
		return lifted(spec) ? MUD_GRIP[Slot.TYRES.of(mods)] : TYRE_GRIP[Slot.TYRES.of(mods)];
	}

	/** What a wing presses out of the air; a truck carries gear in its bed instead. */
	private static double wing(VehicleSpec spec, long mods) {
		if (lifted(spec) || dozer(spec)) {
			return 0;
		}
		// An estate's rack and roof box press nothing down; only its roof spoiler does
		return spec.id.equals("estate") ? (Slot.SPOILER.of(mods) == 1 ? WING_GRIP[1] : 0) : WING_GRIP[Slot.SPOILER.of(mods)];
	}

	/** Vehicles whose suspension slot holds lift kits and whose tyres are chosen for mud: off-road trucks and lorries. */
	private static boolean lifted(VehicleSpec spec) {
		return offroader(spec) || truck(spec);
	}

	/** Tyre grip, with what a wing presses out of the air at this speed in m/s. */
	public static double grip(VehicleSpec spec, long mods, double speed) {
		return tyreGrip(spec, mods) * (1 + wing(spec, mods) * Math.min(1, speed * speed / 1600));
	}

	/** What the fittings add to the vehicle's own way with soft ground. */
	public static double offroad(VehicleSpec spec, long mods) {
		if (dozer(spec)) {
			return 0;
		}
		return lifted(spec) ? MUD_OFFROAD[Slot.TYRES.of(mods)] + LIFT_OFFROAD[Slot.SUSPENSION.of(mods)] : TYRE_OFFROAD[Slot.TYRES.of(mods)];
	}

	public static double drag(VehicleSpec spec, long mods) {
		if (lifted(spec)) {
			return 1 + 0.25 * LIFT[Slot.SUSPENSION.of(mods)];
		}
		if (spec.id.equals("estate")) {
			// A rack or a box on the roof stands in the wind
			return 1 + new double[] {0, 0, 0.03, 0.05}[Slot.SPOILER.of(mods)];
		}
		return dozer(spec) ? 1 : 1 + WING_DRAG[Slot.SPOILER.of(mods)];
	}

	/** How much harder than standard the vehicle is to crush. */
	public static float armour(VehicleSpec spec, long mods) {
		return ARMOUR[Slot.ARMOUR.of(mods)] * (killdozer(spec, mods) ? 3f : 1f);
	}

	/** A crawler plated over in steel and concrete: the third choice of its cab guard. */
	public static boolean killdozer(VehicleSpec spec, long mods) {
		return dozer(spec) && Slot.SPOILER.of(mods) == 2;
	}

	/** In emeralds. Plating a crawler costs far more than the wing that has its place on a car's list. */
	public static int price(VehicleSpec spec, Slot slot, int option) {
		return dozer(spec) && slot == Slot.SPOILER && option == 2 ? 40 : slot.price(option);
	}

	/** Which of the workshop's four sets of parts a vehicle is dressed from. */
	public enum Style {
		ROAD, OFFROAD, TRUCK, DOZER;

		public static Style of(VehicleSpec spec) {
			return dozer(spec) ? DOZER : truck(spec) ? TRUCK : offroader(spec) ? OFFROAD : ROAD;
		}
	}

	/**
	 * A ready-made bundle of options, one list per {@link Style} since the same option number is a different part on a
	 * lorry or a pickup. A slot the vehicle lacks, or an option past its list, is left out; a bundle with nothing left is
	 * not offered. Prices are those of the parts changed, as for a single order.
	 */
	public record Preset(String key, java.util.Map<Style, java.util.Map<Slot, Integer>> styles) {
		public String nameKey() {
			return "golfgti.customs.preset." + this.key;
		}

		public String descKey() {
			return "golfgti.customs.preset." + this.key + ".desc";
		}

		/** What the bundle sets on this vehicle, in the order of the sheet. */
		public java.util.Map<Slot, Integer> parts(VehicleSpec spec) {
			java.util.Map<Slot, Integer> out = new java.util.EnumMap<>(Slot.class);
			java.util.Map<Slot, Integer> wanted = this.styles.getOrDefault(Style.of(spec), java.util.Map.of());
			for (Slot slot : slots(spec)) {
				Integer option = wanted.get(slot);
				if (option != null && option > 0 && option < options(spec, slot)) {
					// An estate's roof options are a rack and a box: only the first is a wing
					out.put(slot, spec.id.equals("estate") && slot == Slot.SPOILER ? Math.min(option, 1) : option);
				}
			}
			return out;
		}

		public boolean offered(VehicleSpec spec) {
			return !parts(spec).isEmpty();
		}

		/** What the vehicle would be fitted with once the bundle is on. */
		public long apply(VehicleSpec spec, long mods) {
			for (java.util.Map.Entry<Slot, Integer> part : parts(spec).entrySet()) {
				mods = part.getKey().with(mods, part.getValue());
			}
			return mods;
		}

		/** In emeralds: only the parts not already fitted are charged. */
		public int price(VehicleSpec spec, long mods) {
			int total = 0;
			for (java.util.Map.Entry<Slot, Integer> part : parts(spec).entrySet()) {
				if (part.getKey().of(mods) != part.getValue()) {
					total += Tuning.price(spec, part.getKey(), part.getValue());
				}
			}
			return total;
		}
	}

	private static java.util.Map<Slot, Integer> parts(Object... pairs) {
		java.util.Map<Slot, Integer> out = new java.util.EnumMap<>(Slot.class);
		for (int i = 0; i < pairs.length; i += 2) {
			out.put((Slot) pairs[i], (Integer) pairs[i + 1]);
		}
		return out;
	}

	private static Preset preset(String key, java.util.Map<Slot, Integer> road, java.util.Map<Slot, Integer> offroad,
			java.util.Map<Slot, Integer> truck, java.util.Map<Slot, Integer> dozer) {
		return new Preset(key, java.util.Map.of(Style.ROAD, road, Style.OFFROAD, offroad, Style.TRUCK, truck, Style.DOZER, dozer));
	}

	/** The workshop's bundles, in the order of the sheet; the order is what an order refers to. */
	public static final java.util.List<Preset> PRESETS = java.util.List.of(
			preset("street",
					parts(Slot.ENGINE, 1, Slot.EXHAUST, 1, Slot.BRAKES, 1, Slot.SUSPENSION, 1, Slot.TYRES, 1, Slot.WHEELS, 1, Slot.HORN, 1),
					parts(Slot.ENGINE, 1, Slot.EXHAUST, 1, Slot.BRAKES, 1, Slot.SUSPENSION, 1, Slot.TYRES, 1, Slot.HORN, 1),
					parts(Slot.ENGINE, 1, Slot.BRAKES, 1, Slot.SUSPENSION, 1, Slot.TYRES, 1, Slot.HORN, 2),
					parts(Slot.ENGINE, 1, Slot.BRAKES, 1, Slot.HORN, 2)),
			preset("rally",
					parts(Slot.ENGINE, 2, Slot.TURBO, 1, Slot.TRANSMISSION, 2, Slot.BRAKES, 2, Slot.SUSPENSION, 3, Slot.TYRES, 1, Slot.ARMOUR, 2,
							Slot.FRONT_BUMPER, 3, Slot.BONNET, 1, Slot.WHEELS, 5, Slot.RIM_COLOR, 3, Slot.HEADLIGHTS, 2, Slot.LIVERY, 3),
					parts(Slot.ENGINE, 2, Slot.TRANSMISSION, 2, Slot.BRAKES, 2, Slot.SUSPENSION, 4, Slot.TYRES, 2, Slot.ARMOUR, 2,
							Slot.FRONT_BUMPER, 3, Slot.SKIRTS, 2, Slot.BONNET, 2, Slot.WHEELS, 5, Slot.HEADLIGHTS, 2),
					parts(Slot.ENGINE, 2, Slot.TRANSMISSION, 2, Slot.BRAKES, 2, Slot.SUSPENSION, 2, Slot.TYRES, 2, Slot.ARMOUR, 2,
							Slot.FRONT_BUMPER, 2, Slot.SPOILER, 3, Slot.HEADLIGHTS, 2),
					parts(Slot.ENGINE, 2, Slot.TRANSMISSION, 2, Slot.BRAKES, 2, Slot.ARMOUR, 2, Slot.FRONT_BUMPER, 3, Slot.BONNET, 1, Slot.HEADLIGHTS, 2)),
			preset("track",
					parts(Slot.ENGINE, 3, Slot.TURBO, 1, Slot.EXHAUST, 2, Slot.TRANSMISSION, 3, Slot.BRAKES, 3, Slot.SUSPENSION, 4, Slot.TYRES, 2,
							Slot.ARMOUR, 2, Slot.FRONT_BUMPER, 2, Slot.REAR_BUMPER, 2, Slot.SPOILER, 3, Slot.SKIRTS, 1, Slot.WHEELS, 2, Slot.RIM_COLOR, 1),
					parts(Slot.ENGINE, 3, Slot.TRANSMISSION, 3, Slot.BRAKES, 3, Slot.SUSPENSION, 1, Slot.TYRES, 3, Slot.ARMOUR, 2, Slot.EXHAUST, 2),
					parts(Slot.ENGINE, 3, Slot.TRANSMISSION, 3, Slot.BRAKES, 3, Slot.EXHAUST, 3, Slot.ARMOUR, 2, Slot.SUSPENSION, 1),
					parts(Slot.ENGINE, 3, Slot.TRANSMISSION, 3, Slot.BRAKES, 3, Slot.ARMOUR, 2, Slot.EXHAUST, 1)),
			preset("show",
					parts(Slot.FINISH, 2, Slot.WHEELS, 3, Slot.RIM_COLOR, 4, Slot.TINT, 2, Slot.NEON, 2, Slot.HEADLIGHTS, 1, Slot.FRONT_BUMPER, 1,
							Slot.SKIRTS, 1, Slot.SPOILER, 2, Slot.LIVERY, 1),
					parts(Slot.FINISH, 2, Slot.WHEELS, 3, Slot.TINT, 2, Slot.NEON, 2, Slot.HEADLIGHTS, 1, Slot.FRONT_BUMPER, 1, Slot.SKIRTS, 1,
							Slot.SPOILER, 2),
					parts(Slot.FINISH, 2, Slot.WHEELS, 2, Slot.TINT, 2, Slot.NEON, 2, Slot.HEADLIGHTS, 1, Slot.FRONT_BUMPER, 1, Slot.SPOILER, 1,
							Slot.BONNET, 1, Slot.EXHAUST, 1, Slot.LIVERY, 1),
					parts(Slot.FINISH, 2, Slot.NEON, 2, Slot.HEADLIGHTS, 1, Slot.FRONT_BUMPER, 1, Slot.BONNET, 1, Slot.EXHAUST, 1, Slot.LIVERY, 3)),
			preset("sleeper",
					parts(Slot.ENGINE, 3, Slot.TURBO, 2, Slot.TRANSMISSION, 2, Slot.BRAKES, 2, Slot.SUSPENSION, 2, Slot.TYRES, 2, Slot.TINT, 1),
					parts(Slot.ENGINE, 3, Slot.TRANSMISSION, 2, Slot.BRAKES, 2, Slot.SUSPENSION, 1, Slot.TYRES, 1),
					parts(Slot.ENGINE, 3, Slot.TRANSMISSION, 2, Slot.BRAKES, 2, Slot.SUSPENSION, 1),
					parts(Slot.ENGINE, 3, Slot.TRANSMISSION, 2, Slot.BRAKES, 2)));

	/** Opacity of the film on the windows. */
	public static float tint(long mods) {
		return TINT[Slot.TINT.of(mods)];
	}

	public static float exhaustLoudness(long mods) {
		return EXHAUST_LOUDNESS[Slot.EXHAUST.of(mods)];
	}

	// The four bars of the workshop's sheet, 0 to 1

	/**
	 * Speed, acceleration, braking and handling of a vehicle with these fittings, and for an off-road truck its way
	 * with soft ground as a fifth; a standard Golf is the yardstick.
	 */
	public static float[] stats(VehicleSpec spec, long mods) {
		float[] start = switch (spec.id) {
			case "coupe" -> new float[] {0.16f, 0.14f, 0.08f, 0.10f};
			case "saloon" -> new float[] {0.03f, -0.03f, 0.03f, 0.02f};
			case "pickup" -> new float[] {-0.02f, -0.02f, -0.06f, -0.14f};
			case "estate" -> new float[] {-0.04f, -0.07f, 0.0f, -0.03f};
			case "crew_pickup" -> new float[] {-0.16f, -0.14f, -0.08f, -0.18f};
			case "box_truck" -> new float[] {-0.24f, -0.22f, -0.14f, -0.24f};
			case "dump_truck" -> new float[] {-0.30f, -0.26f, -0.20f, -0.30f};
			case "bulldozer" -> new float[] {-0.46f, -0.30f, 0.10f, -0.20f};
			default -> new float[4];
		};
		double tyres = tyreGrip(spec, mods);
		double power = enginePower(mods) * (1 + boost(mods));
		double pull = enginePower(mods) * (1 + 0.8 * boost(mods));
		float speed = clamp(start[0] + 0.52 + 0.95 * (Math.cbrt(power / drag(spec, mods)) - 1) - 1.2 * (finalDrive(mods) - 1));
		float acceleration = clamp(start[1] + 0.40 + 0.34 * (pull - 1) + 1.4 * (finalDrive(mods) - 1) + 0.07 * (1 - shiftTime(mods)) + 0.5 * (tyres - 1));
		float braking = clamp(start[2] + 0.45 + 1.3 * (brakes(mods) - 1) + 0.8 * (tyres - 1) + 0.1 * (1 - brakeHeat(mods)));
		float handling = clamp(start[3] + 0.45 + 2.2 * (cornering(spec, mods) - 1) + 1.2 * (tyres - 1) + 2.0 * wing(spec, mods));
		if (!lifted(spec) && !dozer(spec)) {
			return new float[] {speed, acceleration, braking, handling};
		}
		return new float[] {speed, acceleration, braking, handling, clamp(0.2 + 0.8 * Math.min(1, spec.offroad + offroad(spec, mods)))};
	}

	private static float clamp(double value) {
		return (float) Math.max(0.04, Math.min(1.0, value));
	}
}
