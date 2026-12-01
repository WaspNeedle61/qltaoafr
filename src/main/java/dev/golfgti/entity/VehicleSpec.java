package dev.golfgti.entity;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.Reader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.IdentityHashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import net.minecraft.entity.EntityType;
import net.minecraft.item.Item;

/**
 * What tells one vehicle of the fleet from another: its size, weight, drivetrain and where things are on it, in
 * world units. The Golf is written out here; the rest are read from data/golfgti/fleet.json, which
 * tools/gen_fleet.py writes together with their meshes so that the two cannot drift apart.
 */
public final class VehicleSpec {
	public static final int DRIVE_FRONT = 0;
	public static final int DRIVE_REAR = 1;
	public static final int DRIVE_ALL = 2;

	public static final int TOOL_NONE = 0;
	/** A dozer blade: lowered, it cuts through earth in the vehicle's path. */
	public static final int TOOL_BLADE = 1;
	/** A tipping body: raised, the load slides out behind. */
	public static final int TOOL_TIPPER = 2;

	private static final Map<String, VehicleSpec> BY_ID = new LinkedHashMap<>();
	private static final Map<EntityType<?>, VehicleSpec> BY_TYPE = new IdentityHashMap<>();

	public static final VehicleSpec GOLF = register(golf());

	static {
		loadFleet();
	}

	/** Registry name of the entity and item, and file name of the mesh. */
	public final String id;
	/** Hitbox around the cabin; the rest of the vehicle collides by its {@link #outline}. */
	public final float width;
	public final float height;

	public final double mass;
	/** Peak engine torque relative to the Golf's 155 N·m, and the rev range relative to the Golf's 6800 rpm. */
	public final double torque;
	public final double rev;
	public final float idleRpm;
	public final float limitRpm;
	/** The engine's own full-throttle torque curve as (rpm, N·m) points, or null to use the Golf's, scaled. */
	public final double[][] curve;
	/** Fuel used at idle and per unit of power, relative to the Golf's petrol engine. */
	public final double fuelIdle;
	public final double fuelPower;
	/** Highest forward gear. */
	public final int topGear;
	/** Gear ratios, first to fifth, from index 1. */
	public final double[] ratios;
	public final double reverse;
	public final double finalDrive;
	/** Rolling radius of the driven tyres, or of a crawler's sprockets, in metres. */
	public final double tire;
	public final double drag;
	public final double maxSteer;
	public final int drive;
	/** Share of the weight on the driven wheels. */
	public final double drivenShare;
	public final float tank;
	public final int color;
	public final int trunkRows;
	/** How much harder than a car it is to bend. */
	public final float tough;
	/** How little soft ground bothers it, 0 to 1. */
	public final double offroad;
	public final int tool;
	/** Runs on tracks: steers by slewing, has no tyres to burst. */
	public final boolean tracked;

	public final double frontAxle;
	public final double rearAxle;
	public final double wheelbase;
	public final double track;
	public final float wheelRadius;
	/** Per seat: across, up and along. */
	public final double[][] seats;
	public final double[] exhaust;
	public final double nose;
	public final double tail;
	public final double halfWidth;
	/** Height of the point the vehicle turns about when it rolls over. */
	public final float rollPivot;
	/** Height of the headlining over the seats. */
	public final float headroom;
	/** How far out from the centre line an occupant steps down. */
	public final double doorX;
	/** Where along the vehicle its back doors are; not a number on one that has none. */
	public final double rearDoor;
	/**
	 * The bodywork from tail to nose as tools/gen_collision.py measured it from the mesh: per slice where it starts
	 * and ends along the vehicle, its half width and its height. Walls, whoever walks into the vehicle and whoever
	 * points at it meet this, not the square hitbox.
	 */
	public final double[][] outline;
	public final double outlineTail;
	public final double outlineNose;
	public final double outlineTop;

	/** Whether the shell can be torn into sections, and where it parts. */
	public final boolean tears;
	/** Ahead of this the front clip: wings, engine bay and nose. */
	public final double cutFront;
	/** Behind this the rear clip: back seat, boot and tail. */
	public final double cutRear;
	/** Above this the roof with its pillars and glass, and above the second height the trim inside it. */
	public final double cutRoof;
	public final double cutLining;

	/** A bus: its front doors stand open while it is at rest. */
	public final boolean passengerDoors;
	/** The share of the grip lost on loose ground that this vehicle's tyres and suspension win back, 0 to 1 (a rally car). */
	public final double looseGrip;
	/** Anti-lag: the exhaust crackles and the turbo flutters when the throttle is lifted at high revs. */
	public final boolean antiLag;
	/** Two wheels: it leans into corners, has no doors, belts or glass, and falls over when it crashes. */
	public final boolean bike;

	private EntityType<GolfEntity> type;
	private Item item;

	private VehicleSpec(JsonObject json) {
		this.id = json.get("id").getAsString();
		this.width = json.get("width").getAsFloat();
		this.height = json.get("height").getAsFloat();
		this.mass = json.get("mass").getAsDouble();
		if (json.has("curve")) {
			JsonArray points = json.getAsJsonArray("curve");
			this.curve = new double[points.size()][];
			for (int i = 0; i < this.curve.length; i++) {
				this.curve[i] = doubles(points.get(i).getAsJsonArray());
			}
			this.idleRpm = json.get("idle").getAsFloat();
			this.limitRpm = json.get("redline").getAsFloat();
			this.rev = this.limitRpm / 6800.0;
		} else {
			this.curve = null;
			this.rev = json.get("rev").getAsDouble();
			this.idleRpm = (float) (900 * this.rev);
			this.limitRpm = (float) (6800 * this.rev);
		}
		double peak = 0;
		if (this.curve != null) {
			for (double[] point : this.curve) {
				peak = Math.max(peak, point[1]);
			}
		}
		this.torque = this.curve != null ? peak / 155.0 : json.get("torque").getAsDouble();
		this.fuelIdle = json.has("fuel_idle") ? json.get("fuel_idle").getAsDouble() : 1.0;
		this.fuelPower = json.has("fuel_power") ? json.get("fuel_power").getAsDouble() : 1.0;
		double[] gears = doubles(json.getAsJsonArray("ratios"));
		this.ratios = new double[gears.length + 1];
		System.arraycopy(gears, 0, this.ratios, 1, gears.length);
		this.topGear = gears.length;
		this.reverse = json.get("reverse").getAsDouble();
		this.finalDrive = json.get("final_drive").getAsDouble();
		this.tire = json.get("tire").getAsDouble();
		this.drag = json.get("drag").getAsDouble();
		this.maxSteer = Math.toRadians(json.get("steer").getAsDouble());
		String driven = json.get("drive").getAsString();
		this.drive = driven.equals("rear") ? DRIVE_REAR : driven.equals("all") ? DRIVE_ALL : DRIVE_FRONT;
		this.drivenShare = json.get("share").getAsDouble();
		this.tank = json.get("tank").getAsFloat();
		this.color = json.get("color").getAsInt();
		this.trunkRows = Math.max(1, Math.min(6, json.get("trunk_rows").getAsInt()));
		this.tough = json.get("tough").getAsFloat();
		this.offroad = json.get("offroad").getAsDouble();
		String fitted = json.get("tool").getAsString();
		this.tool = fitted.equals("blade") ? TOOL_BLADE : fitted.equals("tipper") ? TOOL_TIPPER : TOOL_NONE;
		this.tracked = json.get("tracked").getAsBoolean();
		this.frontAxle = json.get("front_axle").getAsDouble();
		this.rearAxle = json.get("rear_axle").getAsDouble();
		this.wheelbase = this.frontAxle - this.rearAxle;
		this.track = json.get("track").getAsDouble();
		this.wheelRadius = json.get("wheel_radius").getAsFloat();
		JsonArray places = json.getAsJsonArray("seats");
		this.seats = new double[places.size()][];
		for (int i = 0; i < this.seats.length; i++) {
			this.seats[i] = doubles(places.get(i).getAsJsonArray());
		}
		this.exhaust = doubles(json.getAsJsonArray("exhaust"));
		this.nose = json.get("nose").getAsDouble();
		this.tail = json.get("tail").getAsDouble();
		this.halfWidth = json.get("half_width").getAsDouble();
		this.rollPivot = json.get("roll_pivot").getAsFloat();
		this.headroom = json.get("headroom").getAsFloat();
		this.doorX = json.get("door_x").getAsDouble();
		this.rearDoor = json.has("rear_door") ? json.get("rear_door").getAsDouble() : Double.NaN;
		double[] cuts = json.has("cuts") ? doubles(json.getAsJsonArray("cuts")) : null;
		this.tears = cuts != null;
		this.cutFront = cuts != null ? cuts[0] : Double.NaN;
		this.cutRear = cuts != null ? cuts[1] : Double.NaN;
		this.cutRoof = cuts != null ? cuts[2] : Double.NaN;
		this.cutLining = cuts != null ? cuts[3] : Double.NaN;
		this.passengerDoors = json.has("passenger_doors") && json.get("passenger_doors").getAsBoolean();
		this.looseGrip = json.has("loose_grip") ? json.get("loose_grip").getAsDouble() : 0.0;
		this.antiLag = json.has("anti_lag") && json.get("anti_lag").getAsBoolean();
		this.bike = json.has("bike") && json.get("bike").getAsBoolean();
		double[][] measured = outlines().get(this.id);
		// Without a measured outline, a plain box as long and wide as the vehicle
		this.outline = measured != null && measured.length > 0 ? measured : new double[][] {{this.tail, this.nose, this.halfWidth, this.height}};
		this.outlineTail = this.outline[0][0];
		this.outlineNose = this.outline[this.outline.length - 1][1];
		double top = 0;
		for (double[] slice : this.outline) {
			top = Math.max(top, slice[3]);
		}
		this.outlineTop = top;
	}

	/** The slice of the outline at this distance along the vehicle; beyond its ends, the last one. */
	public double[] sliceAt(double along) {
		double length = this.outlineNose - this.outlineTail;
		int index = (int) Math.floor((along - this.outlineTail) / length * this.outline.length);
		return this.outline[Math.max(0, Math.min(this.outline.length - 1, index))];
	}

	private static Map<String, double[][]> outlines;

	private static Map<String, double[][]> outlines() {
		if (outlines == null) {
			Map<String, double[][]> read = new LinkedHashMap<>();
			try (InputStream in = VehicleSpec.class.getResourceAsStream("/data/golfgti/collision.json")) {
				if (in != null) {
					try (Reader reader = new InputStreamReader(in, StandardCharsets.UTF_8)) {
						for (Map.Entry<String, JsonElement> vehicle : JsonParser.parseReader(reader).getAsJsonObject().entrySet()) {
							JsonArray slices = vehicle.getValue().getAsJsonArray();
							double[][] outline = new double[slices.size()][];
							for (int i = 0; i < outline.length; i++) {
								outline[i] = doubles(slices.get(i).getAsJsonArray());
							}
							read.put(vehicle.getKey(), outline);
						}
					}
				}
			} catch (java.io.IOException | RuntimeException e) {
				read.clear();
			}
			outlines = read;
		}
		return outlines;
	}

	private static double[] doubles(JsonArray array) {
		double[] out = new double[array.size()];
		for (int i = 0; i < out.length; i++) {
			out[i] = array.get(i).getAsDouble();
		}
		return out;
	}

	/** The Volkswagen Golf Mk2 GTI 8V: 1.8 l, 112 PS, five-speed, front-wheel drive. */
	private static VehicleSpec golf() {
		return new VehicleSpec(JsonParser.parseString("""
				{"id": "golf_gti", "width": 1.9, "height": 1.6,
				 "mass": 1000, "torque": 1.0, "rev": 1.0, "ratios": [3.45, 2.12, 1.44, 1.13, 0.89], "reverse": 3.17, "final_drive": 3.67,
				 "tire": 0.29, "drag": 0.40, "steer": 36, "drive": "front", "share": 0.58,
				 "tank": 55, "color": 12850716, "trunk_rows": 3, "tough": 1.0, "offroad": 0.0, "tool": "none", "tracked": false,
				 "front_axle": 1.428, "rear_axle": -1.542, "track": 0.858, "wheel_radius": 0.348,
				 "seats": [[0.456, 0.33, -0.18], [-0.456, 0.33, -0.18], [0.432, 0.36, -1.26], [-0.432, 0.36, -1.26]],
				 "exhaust": [-0.54, 0.29, -2.46], "nose": 2.36, "tail": -2.37, "half_width": 1.0,
				 "roll_pivot": 0.85, "headroom": 1.59, "door_x": 1.75,
				 "cuts": [1.10, -0.75, 1.13, 1.50]}
				""").getAsJsonObject());
	}

	private static void loadFleet() {
		try (InputStream in = VehicleSpec.class.getResourceAsStream("/data/golfgti/fleet.json")) {
			if (in == null) {
				throw new IllegalStateException("data/golfgti/fleet.json is missing from the mod");
			}
			try (Reader reader = new InputStreamReader(in, StandardCharsets.UTF_8)) {
				for (JsonElement vehicle : JsonParser.parseReader(reader).getAsJsonObject().getAsJsonArray("vehicles")) {
					register(new VehicleSpec(vehicle.getAsJsonObject()));
				}
			}
		} catch (java.io.IOException e) {
			throw new IllegalStateException("Could not read data/golfgti/fleet.json", e);
		}
	}

	private static VehicleSpec register(VehicleSpec spec) {
		BY_ID.put(spec.id, spec);
		return spec;
	}

	/** Every vehicle, the Golf first. */
	public static Collection<VehicleSpec> all() {
		return Collections.unmodifiableCollection(BY_ID.values());
	}

	public static VehicleSpec byId(String id) {
		return BY_ID.getOrDefault(id, GOLF);
	}

	public static VehicleSpec of(EntityType<?> type) {
		return BY_TYPE.getOrDefault(type, GOLF);
	}

	public void bind(EntityType<GolfEntity> type, Item item) {
		this.type = type;
		this.item = item;
		BY_TYPE.put(type, this);
	}

	public EntityType<GolfEntity> type() {
		return this.type;
	}

	public Item item() {
		return this.item;
	}

	/** The engine speed that corresponds to one of the Golf's: idle maps to idle and the red line to the red line. */
	public double rpm(double golfRpm) {
		return this.idleRpm + (golfRpm - 900) / 5900 * (this.limitRpm - this.idleRpm);
	}

	/** A difference of engine speeds, scaled to this engine's rev range. */
	public double rpmSpan(double golfRpm) {
		return golfRpm * this.rev;
	}
}
