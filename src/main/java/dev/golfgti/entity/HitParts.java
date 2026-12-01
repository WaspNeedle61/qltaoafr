package dev.golfgti.entity;

import java.util.ArrayList;
import java.util.List;

/**
 * Lays square hit cells along a vehicle's outline. The game only knows axis-aligned boxes, so a long vehicle is
 * covered by a row (two rows if it is wide) of small ones, each placed and sized from the outline slices under it.
 */
public final class HitParts {
	/** A cell centred this far along and across the vehicle, this wide in half-size, and this tall. */
	public record Cell(double along, double across, double half, double top) {
	}

	/** Wider than this, the vehicle is covered by two rows of cells rather than one. */
	private static final double TWO_ROWS_FROM = 2.3;
	private static final double FLOOR = 0.1;

	private HitParts() {
	}

	public static Cell[] layout(List<double[]> outline) {
		if (outline.isEmpty()) {
			return new Cell[0];
		}
		double tail = outline.get(0)[0];
		double nose = outline.get(outline.size() - 1)[1];
		double widest = 0;
		for (double[] slice : outline) {
			widest = Math.max(widest, slice[2]);
		}
		int rows = widest * 2 > TWO_ROWS_FROM ? 2 : 1;
		double size = Math.max(0.8, widest * 2 / rows);
		int columns = Math.max(1, (int) Math.ceil((nose - tail) / size));
		double step = (nose - tail) / columns;
		List<Cell> cells = new ArrayList<>();
		for (int column = 0; column < columns; column++) {
			double from = tail + step * column;
			double to = from + step;
			double centre = (from + to) / 2;
			for (int row = 0; row < rows; row++) {
				double across = -widest + size * (row + 0.5);
				double top = 0;
				for (double[] slice : outline) {
					if (slice[1] > from && slice[0] < to && slice[2] >= Math.abs(across) - size * 0.25) {
						top = Math.max(top, slice[3]);
					}
				}
				if (top > FLOOR + 0.1) {
					cells.add(new Cell(centre, rows == 1 ? 0 : across, Math.max(size, step) / 2, top));
				}
			}
		}
		return cells.toArray(new Cell[0]);
	}
}
