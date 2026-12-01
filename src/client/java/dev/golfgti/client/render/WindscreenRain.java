package dev.golfgti.client.render;

import dev.golfgti.client.config.GolfGtiConfig;
import dev.golfgti.GolfGti;
import dev.golfgti.entity.GolfEntity;
import net.minecraft.client.render.OverlayTexture;
import net.minecraft.client.render.VertexConsumer;
import net.minecraft.client.util.math.MatrixStack;
import net.minecraft.util.Identifier;
import net.minecraft.util.math.BlockPos;
import net.minecraft.util.math.MathHelper;
import org.joml.Matrix4f;

/**
 * Rain on the windscreen. Out in the rain the glass gathers drops until there is little to be seen through it; each
 * pass of a wiper blade clears the part of the glass it sweeps, and the drops start to gather there again.
 */
public final class WindscreenRain {
	public static final Identifier TEXTURE = GolfGti.id("textures/entity/drops.png");
	/** Where the blades lie when parked, and how far they swing up, in degrees; see {@link #wiperAngle}. */
	private static final float PARKED = 86f;
	private static final float SWING = 96f;
	/** The points of the glass the generator gives ("screen" in the mesh anchors), and the cells drawn between them. */
	private static final int GRID_COLS = 9;
	private static final int GRID_ROWS = 5;
	private static final int COLS = 40;
	private static final int ROWS = 16;
	private static final int TILES = 4;
	/** Drops sit this far proud of the glass. */
	private static final float PROUD = 0.004f;

	// Geometry of the glass, worked out again whenever the mesh is loaded
	private static float[] points;
	private static final float[][] cellAngle = new float[2][COLS * ROWS];
	private static final float[][] cellRadius = new float[2][COLS * ROWS];
	private static float bladeFrom;
	private static float bladeTo;
	private static boolean ready;
	private static boolean stale = true;

	/** The wet on one car's windscreen, a value per cell from dry (0) to running with water (1). */
	public static final class State {
		private final float[] wet = new float[COLS * ROWS];
		private float angle = PARKED;
		private float time = Float.NaN;
		private int seed = 12345;
		private boolean any;
	}

	private WindscreenRain() {
	}

	public static void reload() {
		stale = true;
	}

	/** The angle of the wiper blades for a phase of their sweep from 0 to 1: parked flat along the scuttle, up and back. */
	public static float wiperAngle(float phase) {
		float sweep = MathHelper.sin(phase * MathHelper.PI);
		return PARKED - SWING * sweep * sweep;
	}

	private static boolean prepare() {
		if (!stale) {
			return ready;
		}
		stale = false;
		ready = false;
		float[] first = CarMesh.anchor("screen.0");
		float[] last = CarMesh.anchor("screen." + (GRID_COLS * GRID_ROWS - 1));
		float[] blade = CarMesh.anchor("wiper_blade");
		if (!CarMesh.has("wiper") || first[0] == 0f && first[1] == 0f || last[1] == 0f || blade[1] == 0f) {
			return false;
		}
		points = new float[(COLS + 1) * (ROWS + 1) * 3];
		for (int row = 0; row <= ROWS; row++) {
			float v = row * (GRID_ROWS - 1) / (float) ROWS;
			int v0 = Math.min(GRID_ROWS - 2, (int) v);
			for (int col = 0; col <= COLS; col++) {
				float u = col * (GRID_COLS - 1) / (float) COLS;
				int u0 = Math.min(GRID_COLS - 2, (int) u);
				float[] a = CarMesh.anchor("screen." + (v0 * GRID_COLS + u0));
				float[] b = CarMesh.anchor("screen." + (v0 * GRID_COLS + u0 + 1));
				float[] c = CarMesh.anchor("screen." + ((v0 + 1) * GRID_COLS + u0));
				float[] d = CarMesh.anchor("screen." + ((v0 + 1) * GRID_COLS + u0 + 1));
				int at = (row * (COLS + 1) + col) * 3;
				for (int k = 0; k < 3; k++) {
					points[at + k] = MathHelper.lerp(v - v0, MathHelper.lerp(u - u0, a[k], b[k]), MathHelper.lerp(u - u0, c[k], d[k]));
				}
			}
		}
		// Where each cell lies for each wiper: the angle a blade has when over it, and how far out along the blade
		float tilt = CarMesh.anchor("wiper_tilt")[0] * MathHelper.RADIANS_PER_DEGREE;
		for (int wiper = 0; wiper < 2; wiper++) {
			float[] pivot = CarMesh.anchor("wipers." + wiper);
			for (int row = 0; row < ROWS; row++) {
				for (int col = 0; col < COLS; col++) {
					int at = (row * (COLS + 1) + col) * 3;
					int far = ((row + 1) * (COLS + 1) + col + 1) * 3;
					float x = (points[at] + points[far]) / 2 - pivot[0];
					float y = (points[at + 1] + points[far + 1]) / 2 - pivot[1];
					float z = (points[at + 2] + points[far + 2]) / 2 - pivot[2];
					float along = y * MathHelper.cos(tilt) + z * MathHelper.sin(tilt);
					cellAngle[wiper][row * COLS + col] = (float) Math.toDegrees(Math.atan2(-x, along));
					cellRadius[wiper][row * COLS + col] = (float) Math.sqrt(x * x + along * along);
				}
			}
		}
		bladeFrom = blade[0];
		bladeTo = blade[1];
		ready = true;
		return true;
	}

	/** Moves the state on to the frame being drawn: rain falls on the glass, the blades clear what they pass over. */
	public static void advance(State state, GolfEntity car, float tickDelta, boolean glass) {
		glass &= GolfGtiConfig.get().windscreenRain;
		if (!prepare()) {
			return;
		}
		float now = car.age + tickDelta;
		float dt = Float.isNaN(state.time) ? 0f : MathHelper.clamp(now - state.time, 0f, 4f);
		state.time = now;
		float angle = wiperAngle(MathHelper.lerp(tickDelta, car.prevWiperPhase, car.wiperPhase));
		if (!glass) {
			java.util.Arrays.fill(state.wet, 0f);
			state.any = false;
			state.angle = angle;
			return;
		}
		float rain = 0f;
		if (car.getWorld().isRaining() && car.getWorld().hasRain(BlockPos.ofFloored(car.getX(), car.getY() + 2.2, car.getZ()))) {
			// Driving into it puts more water on the glass
			rain = car.getWorld().getRainGradient(tickDelta) * (1f + Math.min(2f, Math.abs(car.getSpeed()) / 15f));
		}
		float[] wet = state.wet;
		if (dt > 0f && (rain > 0f || state.any)) {
			boolean any = false;
			int seed = state.seed;
			for (int i = 0; i < wet.length; i++) {
				seed = seed * 1664525 + 1013904223;
				float chance = (seed >>> 8 & 0xFFFF) / 65535f;
				// Drops land here and there; once the rain stops the glass dries by itself in some ten seconds
				float change = rain > 0f ? rain * (0.006f + 0.05f * chance * chance) : -0.006f;
				wet[i] = MathHelper.clamp(wet[i] + change * dt, 0f, 1f);
				any |= wet[i] > 0f;
			}
			state.seed = seed;
			state.any = any;
		}
		if (angle != state.angle && state.any) {
			float low = Math.min(angle, state.angle);
			float high = Math.max(angle, state.angle);
			for (int wiper = 0; wiper < 2; wiper++) {
				float[] angles = cellAngle[wiper];
				float[] radii = cellRadius[wiper];
				for (int i = 0; i < wet.length; i++) {
					// The rubber has some width, which counts for more near the pivot
					float width = 2.2f * bladeTo / Math.max(radii[i], 0.05f);
					if (radii[i] >= bladeFrom && radii[i] <= bladeTo && angles[i] >= low - width && angles[i] <= high + width) {
						wet[i] = 0f;
					}
				}
			}
		}
		state.angle = angle;
	}

	private static float wetAt(float[] wet, int col, int row) {
		// A corner shared by four cells is as wet as they are between them
		float sum = 0f;
		int count = 0;
		for (int r = row - 1; r <= row; r++) {
			for (int c = col - 1; c <= col; c++) {
				if (r >= 0 && r < ROWS && c >= 0 && c < COLS) {
					sum += wet[r * COLS + c];
					count++;
				}
			}
		}
		return count == 0 ? 0f : sum / count;
	}

	public static boolean isWet(State state) {
		return state.any && ready;
	}

	public static void draw(State state, MatrixStack.Entry entry, VertexConsumer consumer, int light) {
		if (!isWet(state)) {
			return;
		}
		Matrix4f matrix = entry.getPositionMatrix();
		CrashDeform crash = CarMesh.deform();
		float[] wet = state.wet;
		float[] p = new float[12];
		for (int row = 0; row < ROWS; row++) {
			for (int col = 0; col < COLS; col++) {
				float a0 = wetAt(wet, col, row);
				float a1 = wetAt(wet, col + 1, row);
				float a2 = wetAt(wet, col + 1, row + 1);
				float a3 = wetAt(wet, col, row + 1);
				if (a0 + a1 + a2 + a3 < 0.02f) {
					continue;
				}
				// Corners in order round the cell
				for (int k = 0; k < 4; k++) {
					int at = ((row + (k >> 1)) * (COLS + 1) + col + ((k ^ k >> 1) & 1)) * 3;
					p[k * 3] = points[at];
					p[k * 3 + 1] = points[at + 1];
					p[k * 3 + 2] = points[at + 2];
				}
				// Out from the glass, towards the weather
				float ux = p[3] - p[0];
				float uy = p[4] - p[1];
				float uz = p[5] - p[2];
				float vx = p[9] - p[0];
				float vy = p[10] - p[1];
				float vz = p[11] - p[2];
				float nx = uy * vz - uz * vy;
				float ny = uz * vx - ux * vz;
				float nz = ux * vy - uy * vx;
				float length = (float) Math.sqrt(nx * nx + ny * ny + nz * nz);
				if (length < 1.0e-8f) {
					continue;
				}
				float side = nz < 0f ? -1f / length : 1f / length;
				nx *= side;
				ny *= side;
				nz *= side;
				// One tile of drops lies over two cells by two
				int patch = ((row >> 1) * COLS + (col >> 1)) * 0x9E3779B1;
				float span = 0.5f / TILES;
				float tu = (patch >>> 28 & TILES - 1) / (float) TILES + (col & 1) * span;
				float tv = (patch >>> 24 & TILES - 1) / (float) TILES + (1 - (row & 1)) * span;
				for (int k = 0; k < 4; k++) {
					float x = p[k * 3] + nx * PROUD;
					float y = p[k * 3 + 1] + ny * PROUD;
					float z = p[k * 3 + 2] + nz * PROUD;
					if (crash != null) {
						crash.apply(x, y, z);
						x = crash.x;
						y = crash.y;
						z = crash.z;
					}
					float alpha = k == 0 ? a0 : k == 1 ? a1 : k == 2 ? a2 : a3;
					boolean right = k == 1 || k == 2;
					boolean top = k >= 2;
					consumer.vertex(matrix, x, y, z).color(1f, 1f, 1f, Math.min(1f, alpha))
							.texture(tu + (right ? span : 0f), tv + (top ? 0f : span))
							.overlay(OverlayTexture.DEFAULT_UV).light(light).normal(entry, nx, ny, nz);
				}
			}
		}
	}
}
