package dev.golfgti.client;

import dev.golfgti.entity.GolfEntity;
import net.minecraft.client.MinecraftClient;
import net.minecraft.entity.Entity;
import net.minecraft.util.hit.EntityHitResult;
import net.minecraft.util.hit.HitResult;
import net.minecraft.util.math.Box;
import net.minecraft.util.math.Vec3d;

/**
 * The game only lets a player point at an entity's hitbox, which on a vehicle is a square round the cabin. This looks
 * along the same line of sight for the vehicle's whole outline, so that its bonnet, boot or the far end of a lorry
 * can be used, struck and repaired like the rest of it.
 */
public final class OutlinePick {
	private OutlinePick() {
	}

	/** Called once the game has settled what is under the crosshair. */
	public static void update(float tickDelta) {
		MinecraftClient client = MinecraftClient.getInstance();
		Entity camera = client.getCameraEntity();
		if (camera == null || client.world == null || client.player == null) {
			return;
		}
		double reach = client.player.getEntityInteractionRange();
		Vec3d eye = camera.getCameraPosVec(tickDelta);
		Vec3d end = eye.add(camera.getRotationVec(tickDelta).multiply(reach));
		HitResult found = client.crosshairTarget;
		// As far along the line as what the game found; nothing behind that can be pointed at
		double best = found != null && found.getType() != HitResult.Type.MISS ? Math.min(1.0, found.getPos().distanceTo(eye) / reach) : 1.0;
		GolfEntity target = null;
		for (GolfEntity car : client.world.getEntitiesByClass(GolfEntity.class, new Box(eye, end).expand(10.0),
				candidate -> candidate.isAlive() && candidate.getRootVehicle() != camera.getRootVehicle())) {
			double hit = car.outlineHit(eye, end);
			if (hit >= 0 && hit < best) {
				best = hit;
				target = car;
			}
		}
		if (target != null) {
			client.crosshairTarget = new EntityHitResult(target, eye.lerp(end, best));
			client.targetedEntity = target;
		}
	}
}
