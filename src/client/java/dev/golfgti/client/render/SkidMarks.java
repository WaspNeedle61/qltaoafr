package dev.golfgti.client.render;

import dev.golfgti.client.config.GolfGtiConfig;
import dev.golfgti.entity.GolfEntity;
import java.util.ArrayDeque;
import java.util.Map;
import java.util.WeakHashMap;
import net.fabricmc.fabric.api.client.rendering.v1.WorldRenderContext;
import net.fabricmc.fabric.api.client.rendering.v1.WorldRenderEvents;
import net.minecraft.client.render.RenderLayer;
import net.minecraft.client.render.VertexConsumer;
import net.minecraft.client.render.VertexConsumerProvider;
import net.minecraft.client.util.math.MatrixStack;
import net.minecraft.client.world.ClientWorld;
import net.minecraft.util.math.Vec3d;
import org.joml.Matrix4f;

/** Rubber left on the road by sliding and spinning tyres. The marks fade and are gone after a minute. */
public final class SkidMarks {
	private static final int LIFETIME = 1200;
	private static final int LIMIT = 3000;
	private static final float HALF_WIDTH = 0.11f;

	/** One stretch of mark: the two ends of its left and right edges, and when it was laid. */
	private record Segment(float x0l, float z0l, float x0r, float z0r, float y0, float x1l, float z1l, float x1r, float z1r, float y1, long born) {
	}

	/** Where a wheel last left a mark, so that the next one joins on to it. */
	private static final class Trail {
		final double[] x = new double[4];
		final double[] y = new double[4];
		final double[] z = new double[4];
		final long[] time = new long[4];
		final float[] nx = new float[4];
		final float[] nz = new float[4];
	}

	private static final ArrayDeque<Segment> segments = new ArrayDeque<>();
	private static final Map<GolfEntity, Trail> trails = new WeakHashMap<>();
	private static ClientWorld world;

	private SkidMarks() {
	}

	/** The skid-mark setting trades how long marks last and how many are kept for drawing cost. */
	private static int lifetime() {
		return switch (GolfGtiConfig.get().skidMarks) {
			case OFF -> 1;
			case LOW -> LIFETIME / 4;
			default -> LIFETIME;
		};
	}

	private static int limit() {
		return GolfGtiConfig.get().skidMarks == GolfGtiConfig.Density.LOW ? LIMIT / 5 : LIMIT;
	}

	public static void register() {
		WorldRenderEvents.AFTER_ENTITIES.register(SkidMarks::render);
	}

	public static void mark(GolfEntity car, int wheel, double x, double y, double z) {
		GolfGtiConfig.Density density = GolfGtiConfig.get().skidMarks;
		if (density == GolfGtiConfig.Density.OFF || !(car.getWorld() instanceof ClientWorld now)) {
			return;
		}
		if (now != world) {
			world = now;
			segments.clear();
			trails.clear();
		}
		long time = now.getTime();
		Trail trail = trails.computeIfAbsent(car, key -> new Trail());
		double dx = x - trail.x[wheel];
		double dz = z - trail.z[wheel];
		double length = Math.sqrt(dx * dx + dz * dz);
		boolean joins = time - trail.time[wheel] <= 2 && length < 4 && Math.abs(y - trail.y[wheel]) < 0.6;
		if (joins && length < 0.05) {
			return;
		}
		// The edge runs across the direction of travel
		float nx = length > 1.0e-3 ? (float) (-dz / length) * HALF_WIDTH : trail.nx[wheel];
		float nz = length > 1.0e-3 ? (float) (dx / length) * HALF_WIDTH : trail.nz[wheel];
		if (joins) {
			float px = trail.nx[wheel] == 0f && trail.nz[wheel] == 0f ? nx : trail.nx[wheel];
			float pz = trail.nx[wheel] == 0f && trail.nz[wheel] == 0f ? nz : trail.nz[wheel];
			segments.addLast(new Segment(
					(float) trail.x[wheel] + px, (float) trail.z[wheel] + pz, (float) trail.x[wheel] - px, (float) trail.z[wheel] - pz, (float) trail.y[wheel],
					(float) x + nx, (float) z + nz, (float) x - nx, (float) z - nz, (float) y, time));
			if (segments.size() > limit()) {
				segments.removeFirst();
			}
		}
		trail.x[wheel] = x;
		trail.y[wheel] = y;
		trail.z[wheel] = z;
		trail.time[wheel] = time;
		trail.nx[wheel] = joins ? nx : 0f;
		trail.nz[wheel] = joins ? nz : 0f;
	}

	private static void render(WorldRenderContext context) {
		if (segments.isEmpty() || context.world() != world) {
			return;
		}
		long time = world.getTime();
		while (!segments.isEmpty() && time - segments.peekFirst().born > lifetime()) {
			segments.removeFirst();
		}
		VertexConsumerProvider consumers = context.consumers();
		if (consumers == null || segments.isEmpty()) {
			return;
		}
		Vec3d camera = context.camera().getPos();
		MatrixStack matrices = context.matrixStack() != null ? context.matrixStack() : new MatrixStack();
		matrices.push();
		matrices.translate(-camera.x, -camera.y, -camera.z);
		Matrix4f matrix = matrices.peek().getPositionMatrix();
		VertexConsumer consumer = consumers.getBuffer(RenderLayer.getDebugQuads());
		for (Segment s : segments) {
			if (camera.squaredDistanceTo(s.x1l, s.y1, s.z1l) > 96 * 96) {
				continue;
			}
			float age = (time - s.born) / (float) lifetime();
			int alpha = (int) (150 * Math.min(1f, (1f - age) * 4f));
			consumer.vertex(matrix, s.x0l, s.y0, s.z0l).color(12, 12, 14, alpha);
			consumer.vertex(matrix, s.x1l, s.y1, s.z1l).color(12, 12, 14, alpha);
			consumer.vertex(matrix, s.x1r, s.y1, s.z1r).color(12, 12, 14, alpha);
			consumer.vertex(matrix, s.x0r, s.y0, s.z0r).color(12, 12, 14, alpha);
		}
		matrices.pop();
	}
}
