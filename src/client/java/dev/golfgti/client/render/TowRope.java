package dev.golfgti.client.render;

import dev.golfgti.entity.GolfEntity;
import dev.golfgti.entity.Machinery;
import net.minecraft.client.render.RenderLayer;
import net.minecraft.client.render.VertexConsumer;
import net.minecraft.client.render.VertexConsumerProvider;
import net.minecraft.client.util.math.MatrixStack;
import net.minecraft.entity.Entity;
import net.minecraft.util.math.MathHelper;
import net.minecraft.util.math.Vec3d;
import org.joml.Matrix4f;

/** The tow rope from the leader's tail hitch to the towed vehicle's front hitch, sagging while it is slack. */
final class TowRope {
	private static final int SEGMENTS = 14;

	private TowRope() {
	}

	/** Drawn from the towed vehicle, with the matrix at its position and not yet turned. */
	static void draw(GolfEntity car, float tickDelta, MatrixStack matrices, VertexConsumerProvider consumers, int light) {
		int id = car.towLeaderId();
		if (id == 0) {
			return;
		}
		Entity found = car.getWorld().getEntityById(id);
		if (!(found instanceof GolfEntity leader)) {
			return;
		}
		Vec3d mine = new Vec3d(MathHelper.lerp(tickDelta, car.prevX, car.getX()), MathHelper.lerp(tickDelta, car.prevY, car.getY()), MathHelper.lerp(tickDelta, car.prevZ, car.getZ()));
		Vec3d theirs = new Vec3d(MathHelper.lerp(tickDelta, leader.prevX, leader.getX()), MathHelper.lerp(tickDelta, leader.prevY, leader.getY()), MathHelper.lerp(tickDelta, leader.prevZ, leader.getZ()));
		Vec3d from = local(mine, car, tickDelta, car.spec.nose - 0.1).subtract(mine);
		Vec3d to = local(theirs, leader, tickDelta, leader.spec.tail + 0.1).subtract(mine);
		double length = to.subtract(from).length();
		double sag = Math.max(0, Machinery.ROPE_LENGTH - length) * 0.45;
		float shade = 0.25f;
		VertexConsumer out = consumers.getBuffer(RenderLayer.getLeash());
		Matrix4f m = matrices.peek().getPositionMatrix();
		Vec3d across = new Vec3d(-(to.z - from.z), 0, to.x - from.x);
		across = across.lengthSquared() < 1.0e-6 ? new Vec3d(1, 0, 0) : across.normalize().multiply(0.03);
		for (int i = 0; i < SEGMENTS; i++) {
			Vec3d a = point(from, to, sag, i / (double) SEGMENTS);
			Vec3d b = point(from, to, sag, (i + 1) / (double) SEGMENTS);
			float tone = shade + 0.12f * (i % 2);
			ribbon(out, m, a, b, across, tone, light);
			ribbon(out, m, a, b, new Vec3d(0, 0.03, 0), tone * 0.9f, light);
		}
	}

	/** A point on the rope body: straight when taut, hanging in a parabola when slack. */
	private static Vec3d point(Vec3d from, Vec3d to, double sag, double t) {
		return from.lerp(to, t).add(0, -sag * 4 * t * (1 - t), 0);
	}

	private static Vec3d local(Vec3d at, GolfEntity car, float tickDelta, double z) {
		float yaw = MathHelper.lerpAngleDegrees(tickDelta, car.prevYaw, car.getYaw());
		return new Vec3d(0, 0.55, z).rotateY((float) -Math.toRadians(yaw)).add(at);
	}

	private static void ribbon(VertexConsumer out, Matrix4f m, Vec3d a, Vec3d b, Vec3d w, float tone, int light) {
		vertex(out, m, a.subtract(w), tone, light);
		vertex(out, m, a.add(w), tone, light);
		vertex(out, m, b.add(w), tone, light);
		vertex(out, m, b.subtract(w), tone, light);
	}

	private static void vertex(VertexConsumer out, Matrix4f m, Vec3d p, float tone, int light) {
		out.vertex(m, (float) p.x, (float) p.y, (float) p.z).color(tone * 1.2f, tone, tone * 0.7f, 1f).light(light);
	}
}
