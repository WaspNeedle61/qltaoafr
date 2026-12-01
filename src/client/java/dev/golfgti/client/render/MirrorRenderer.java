package dev.golfgti.client.render;

import dev.golfgti.client.config.GolfGtiConfig;
import com.mojang.blaze3d.systems.RenderSystem;
import dev.golfgti.GolfGti;
import dev.golfgti.entity.GolfEntity;
import net.minecraft.client.MinecraftClient;
import net.minecraft.client.gl.Framebuffer;
import net.minecraft.client.gl.SimpleFramebuffer;
import net.minecraft.client.option.GraphicsMode;
import net.minecraft.client.render.GameRenderer;
import net.minecraft.client.render.RenderTickCounter;
import net.minecraft.client.texture.AbstractTexture;
import net.minecraft.client.util.math.MatrixStack;
import net.minecraft.entity.Entity;
import net.minecraft.resource.ResourceManager;
import net.minecraft.util.Identifier;
import net.minecraft.util.math.MathHelper;
import net.minecraft.util.math.Vec3d;
import org.joml.Matrix3f;
import org.joml.Matrix4f;
import org.joml.Quaternionf;
import org.joml.Vector3f;
import org.lwjgl.opengl.GL11;

/**
 * The three mirrors of the car the player sits in. Each shows the world as seen from the point behind its glass
 * where the eye's reflection lies, through a view cut to the glass exactly; one of them is redrawn per frame, in
 * turn, and only those the player can see.
 */
public final class MirrorRenderer {
	public static final String[] PARTS = {"mirror_l_glass", "mirror_r_glass", "mirror_in_glass"};
	private static final int[][] SIZES = {{320, 192}, {320, 192}, {512, 128}};
	private static final int COUNT = PARTS.length;

	private static final Framebuffer[] TARGETS = new Framebuffer[COUNT];
	private static final Identifier[] TEXTURES = new Identifier[COUNT];
	/** Corners of each glass in the frame of the body shell, as last drawn. */
	private static final float[][] CORNERS = new float[COUNT][12];
	private static final float[][] UVS = new float[COUNT][8];
	private static final long[] SEEN = {-1000, -1000, -1000};
	private static final long[] DRAWN = {-1000, -1000, -1000};
	private static GolfEntity car;
	private static long frame;
	private static int next;

	private static boolean rendering;
	private static Vec3d eye = Vec3d.ZERO;
	private static final Quaternionf ROTATION = new Quaternionf();
	private static final Matrix4f PROJECTION = new Matrix4f();
	private static final Matrix4f COVER = new Matrix4f();
	private static int projectionsTaken;
	private static float yaw;
	private static float pitch;

	private MirrorRenderer() {
	}

	/** True while the world is being drawn into a mirror rather than onto the screen. */
	public static boolean isRendering() {
		return rendering;
	}

	public static Vec3d eye() {
		return eye;
	}

	public static Quaternionf rotation() {
		return ROTATION;
	}

	/**
	 * The view through the glass for drawing, which the game asks for first; after that a view of the same reach
	 * that is centred on the eye, as the game's chunk culling cannot cope with one that is not.
	 */
	public static Matrix4f projection() {
		return projectionsTaken++ == 0 ? PROJECTION : COVER;
	}

	public static float yaw() {
		return yaw;
	}

	public static float pitch() {
		return pitch;
	}

	private static GolfEntity occupied(MinecraftClient client) {
		if (client.player == null || client.world == null || !client.options.getPerspective().isFirstPerson()
				|| client.options.getGraphicsMode().getValue() == GraphicsMode.FABULOUS) {
			return null;
		}
		return client.player.getVehicle() instanceof GolfEntity golf ? golf : null;
	}

	/** Whether this glass of this car currently has a picture of the world in it. */
	public static boolean isLive(GolfEntity golf, int mirror) {
		return !rendering && golf == car && TEXTURES[mirror] != null && frame - DRAWN[mirror] < 30;
	}

	public static Identifier texture(int mirror) {
		return TEXTURES[mirror];
	}

	public static float[] uvs(int mirror) {
		return UVS[mirror];
	}

	/** Called as a glass is drawn on screen: notes where it is, so that its picture is kept up to date. */
	public static void noteDrawn(GolfEntity golf, int mirror, Matrix4f body, Matrix4f glass, float[] local) {
		MinecraftClient client = MinecraftClient.getInstance();
		if (rendering || occupied(client) != golf) {
			return;
		}
		Vector3f forward = client.gameRenderer.getCamera().getHorizontalPlane();
		Matrix4f toBody = body.invert(new Matrix4f()).mul(glass);
		Vector3f point = new Vector3f();
		Vector3f centre = new Vector3f();
		for (int k = 0; k < 4; k++) {
			glass.transformPosition(local[k * 3], local[k * 3 + 1], local[k * 3 + 2], point);
			centre.add(point);
			toBody.transformPosition(local[k * 3], local[k * 3 + 1], local[k * 3 + 2], point);
			CORNERS[mirror][k * 3] = point.x;
			CORNERS[mirror][k * 3 + 1] = point.y;
			CORNERS[mirror][k * 3 + 2] = point.z;
		}
		centre.mul(0.25f);
		float distance = centre.length();
		if (distance > 0.01f && centre.dot(forward) / distance > 0.3f) {
			SEEN[mirror] = frame;
		}
	}

	/** Before the world is drawn onto the screen: brings one mirror up to date. */
	public static void update(RenderTickCounter tickCounter) {
		if (rendering) {
			return;
		}
		frame++;
		GolfGtiConfig.Mirrors quality = GolfGtiConfig.get().mirrors;
		if (quality == GolfGtiConfig.Mirrors.OFF || quality == GolfGtiConfig.Mirrors.REDUCED && (frame & 1) == 1) {
			return;
		}
		MinecraftClient client = MinecraftClient.getInstance();
		GolfEntity golf = occupied(client);
		if (golf != car) {
			car = golf;
			for (int i = 0; i < COUNT; i++) {
				SEEN[i] = DRAWN[i] = -1000;
			}
		}
		if (golf == null) {
			return;
		}
		for (int tried = 0; tried < COUNT; tried++) {
			int mirror = next;
			next = (next + 1) % COUNT;
			if (frame - SEEN[mirror] <= 2 && render(client, golf, mirror, tickCounter)) {
				DRAWN[mirror] = frame;
				return;
			}
		}
	}

	private static boolean render(MinecraftClient client, GolfEntity golf, int mirror, RenderTickCounter tickCounter) {
		float tickDelta = tickCounter.getTickDelta(true);
		Entity viewer = client.getCameraEntity() != null ? client.getCameraEntity() : client.player;
		Vec3d real = new Vec3d(MathHelper.lerp(tickDelta, viewer.prevX, viewer.getX()),
				MathHelper.lerp(tickDelta, viewer.prevY, viewer.getY()) + viewer.getStandingEyeHeight(), MathHelper.lerp(tickDelta, viewer.prevZ, viewer.getZ()));

		// The glass, relative to the real eye
		MatrixStack matrices = new MatrixStack();
		matrices.translate(MathHelper.lerp(tickDelta, golf.lastRenderX, golf.getX()) - real.x, MathHelper.lerp(tickDelta, golf.lastRenderY, golf.getY()) - real.y,
				MathHelper.lerp(tickDelta, golf.lastRenderZ, golf.getZ()) - real.z);
		GolfRenderer.applyBodyFrame(golf, tickDelta, matrices);
		Matrix4f body = matrices.peek().getPositionMatrix();
		Vector3f[] corners = new Vector3f[4];
		for (int k = 0; k < 4; k++) {
			corners[k] = body.transformPosition(CORNERS[mirror][k * 3], CORNERS[mirror][k * 3 + 1], CORNERS[mirror][k * 3 + 2], new Vector3f());
		}
		Vector3f up = new Vector3f(corners[3]).sub(corners[0]);
		Vector3f normal = new Vector3f(corners[1]).sub(corners[0]).cross(up);
		if (normal.lengthSquared() < 1.0e-10f || up.lengthSquared() < 1.0e-10f) {
			return false;
		}
		normal.normalize();
		up.normalize();
		float height = -normal.dot(corners[0]);
		if (height < 0.05f) {
			// Seen from behind, or with the eye all but in the glass
			return false;
		}
		if (!(corners[0].lengthSquared() < 64f)) {
			// The viewer has been moved away from the car, by a command say, before being taken out of its seat. A view
			// through a glass that far off has no depth to it, and the game never finishes looking for what is in it
			return false;
		}
		// The reflected eye looks out through the glass, square on to it
		Vector3f virtual = new Vector3f(normal).mul(-2f * height);
		Vector3f right = new Vector3f(normal).cross(up).normalize();
		ROTATION.setFromNormalized(new Matrix3f(right, up, new Vector3f(normal).negate()));
		Quaternionf inverse = ROTATION.conjugate(new Quaternionf());
		float left = Float.MAX_VALUE;
		float rightEdge = -Float.MAX_VALUE;
		float bottom = Float.MAX_VALUE;
		float top = -Float.MAX_VALUE;
		Vector3f[] seen = new Vector3f[4];
		for (int k = 0; k < 4; k++) {
			seen[k] = new Vector3f(corners[k]).sub(virtual).rotate(inverse);
			left = Math.min(left, seen[k].x);
			rightEdge = Math.max(rightEdge, seen[k].x);
			bottom = Math.min(bottom, seen[k].y);
			top = Math.max(top, seen[k].y);
		}
		if (rightEdge - left < 1.0e-4f || top - bottom < 1.0e-4f) {
			return false;
		}
		GameRenderer renderer = client.gameRenderer;
		float far = Math.max(renderer.getFarPlaneDistance(), height + 16f);
		float across = Math.max(Math.abs(left), Math.abs(rightEdge));
		float upward = Math.max(Math.abs(bottom), Math.abs(top));
		PROJECTION.identity().frustum(left, rightEdge, bottom, top, height, far);
		COVER.identity().frustum(-across, across, -upward, upward, height, far);
		projectionsTaken = 0;
		for (int k = 0; k < 4; k++) {
			UVS[mirror][k * 2] = (seen[k].x - left) / (rightEdge - left);
			UVS[mirror][k * 2 + 1] = (seen[k].y - bottom) / (top - bottom);
		}
		eye = real.add(virtual.x, virtual.y, virtual.z);
		yaw = (float) Math.toDegrees(Math.atan2(-normal.x, normal.z));
		pitch = (float) -Math.toDegrees(Math.asin(MathHelper.clamp(normal.y, -1f, 1f)));

		Framebuffer target = target(mirror);
		rendering = true;
		try {
			// As for the game's own panorama shots: no hand, no outlines, nothing bound to the size of the window
			renderer.setRenderingPanorama(true);
			renderer.setBlockOutlineEnabled(false);
			renderer.setRenderHand(false);
			target.beginWrite(true);
			renderer.renderWorld(tickCounter);
			// Whatever the sky and the clouds left in the alpha channel, the glass is not see-through
			target.beginWrite(true);
			RenderSystem.colorMask(false, false, false, true);
			RenderSystem.clearColor(0f, 0f, 0f, 1f);
			RenderSystem.clear(GL11.GL_COLOR_BUFFER_BIT, MinecraftClient.IS_SYSTEM_MAC);
			RenderSystem.colorMask(true, true, true, true);
		} finally {
			rendering = false;
			renderer.setRenderingPanorama(false);
			renderer.setBlockOutlineEnabled(true);
			renderer.setRenderHand(true);
			client.getFramebuffer().beginWrite(true);
		}
		return true;
	}

	private static Framebuffer target(int mirror) {
		if (TARGETS[mirror] == null) {
			Framebuffer target = new SimpleFramebuffer(SIZES[mirror][0], SIZES[mirror][1], true, MinecraftClient.IS_SYSTEM_MAC);
			TARGETS[mirror] = target;
			TEXTURES[mirror] = GolfGti.id("dynamic/mirror_" + mirror);
			MinecraftClient.getInstance().getTextureManager().registerTexture(TEXTURES[mirror], new AbstractTexture() {
				@Override
				public void load(ResourceManager manager) {
				}

				@Override
				public int getGlId() {
					return target.getColorAttachment();
				}

				@Override
				public void clearGlId() {
				}

				@Override
				public void setFilter(boolean bilinear, boolean mipmap) {
					super.setFilter(true, false);
				}
			});
		}
		return TARGETS[mirror];
	}
}
