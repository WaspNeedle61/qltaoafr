package dev.golfgti.entity;

import java.util.ArrayList;
import java.util.List;

/**
 * What is left of a vehicle once sections of its shell have been torn away: the outline that still collides and can
 * be hit, the mass that still has to be moved, and the size and mass of each section lying in the road.
 */
public final class TornBody {
	private TornBody() {
	}

	/** The bits in {@link GolfEntity} that say which sections are gone. */
	public static int sections(int parts) {
		return parts & GolfEntity.P_SHELL;
	}

	/** The outline slices (tail, nose, half width, top, optional deck) of the vehicle with these sections missing. */
	public static List<double[]> outline(VehicleSpec spec, int torn) {
		if (!spec.tears || torn == 0) {
			return List.of(spec.outline);
		}
		boolean front = (torn & GolfEntity.P_FRONT_CLIP) != 0;
		boolean rear = (torn & GolfEntity.P_REAR_CLIP) != 0;
		boolean roof = (torn & GolfEntity.P_ROOF) != 0;
		List<double[]> out = new ArrayList<>();
		for (double[] slice : spec.outline) {
			double from = slice[0];
			double to = slice[1];
			if (front) {
				to = Math.min(to, spec.cutFront);
			}
			if (rear) {
				from = Math.max(from, spec.cutRear);
			}
			if (to - from < 0.05) {
				continue;
			}
			double[] kept = slice.clone();
			kept[0] = from;
			kept[1] = to;
			if (roof && to > spec.cutRear && from < spec.cutFront) {
				kept[3] = Math.min(kept[3], spec.cutRoof);
				if (kept.length > 4) {
					kept[4] = Math.min(kept[4], kept[3]);
				}
			}
			out.add(kept);
		}
		return out.isEmpty() ? List.of(spec.outline[spec.outline.length / 2]) : out;
	}

	/** The share of the whole vehicle's mass that rides in one section: the engine is in front, the tank behind. */
	public static double share(VehicleSpec spec, int section) {
		if (!spec.tears) {
			return 0;
		}
		double length = Math.max(1.0, spec.outlineNose - spec.outlineTail);
		if (section == GolfEntity.P_FRONT_CLIP) {
			return 0.12 + 0.5 * Math.max(0, spec.nose - spec.cutFront) / length;
		}
		if (section == GolfEntity.P_REAR_CLIP) {
			return 0.08 + 0.35 * Math.max(0, spec.cutRear - spec.tail) / length;
		}
		return 0.04;
	}

	/** Mass of what is still on the road as the driveable vehicle. */
	public static double mass(VehicleSpec spec, int torn) {
		double left = 1.0;
		for (int section : new int[] {GolfEntity.P_FRONT_CLIP, GolfEntity.P_REAR_CLIP, GolfEntity.P_ROOF}) {
			if ((torn & section) != 0) {
				left -= share(spec, section);
			}
		}
		return spec.mass * Math.max(0.35, left);
	}

	/** Width, height of a section lying on the ground, as an axis-aligned box. */
	public static float[] lying(VehicleSpec spec, int kind) {
		double length;
		double top = 0;
		double width = spec.outline[0][2];
		double from;
		double to;
		if (kind == DebrisEntity.FRONT_CLIP) {
			from = spec.cutFront;
			to = spec.outlineNose;
		} else if (kind == DebrisEntity.REAR_CLIP) {
			from = spec.outlineTail;
			to = spec.cutRear;
		} else {
			from = spec.cutRear;
			to = spec.cutFront;
		}
		length = Math.max(0.5, to - from);
		for (double[] slice : spec.outline) {
			if (slice[1] > from && slice[0] < to) {
				width = Math.max(width, slice[2]);
				top = Math.max(top, slice[3]);
			}
		}
		double height = kind == DebrisEntity.ROOF ? Math.max(0.3, top - spec.cutRoof + 0.2) : Math.max(0.3, top);
		return new float[] {(float) Math.max(0.9, Math.max(length, width * 2)), (float) height};
	}
}
