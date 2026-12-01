package dev.golfgti.client.render;

import dev.golfgti.entity.GolfEntity;
import dev.golfgti.entity.Machinery;
import net.minecraft.block.BlockState;
import net.minecraft.block.Blocks;
import net.minecraft.client.MinecraftClient;
import net.minecraft.client.render.RenderLayer;
import net.minecraft.client.render.VertexConsumer;
import net.minecraft.client.render.VertexConsumerProvider;
import net.minecraft.client.texture.Sprite;
import net.minecraft.client.texture.SpriteAtlasTexture;
import net.minecraft.client.util.math.MatrixStack;
import net.minecraft.item.BlockItem;
import net.minecraft.item.ItemStack;
import net.minecraft.client.render.OverlayTexture;
import org.joml.Matrix4f;

/** The load heaped in a tipper body, in the texture of whatever there is most of. */
final class LoadHeap {
	private LoadHeap() {
	}

	static void draw(GolfEntity car, MatrixStack.Entry at, VertexConsumerProvider consumers, int light) {
		if (!(car.machinery.isTipper() || car.machinery.isBlade()) || car.loadKg() <= 0 || at == null) {
			return;
		}
		float fill = car.machinery.fill();
		boolean blade = car.machinery.isBlade();
		float height = blade ? 0.15f + fill * 1.2f : Machinery.BED_FLOOR + 0.03f + fill * (Machinery.BED_RIM - Machinery.BED_FLOOR + 0.1f);
		ItemStack shown = car.loadShown();
		BlockState state = shown.getItem() instanceof BlockItem item ? item.getBlock().getDefaultState() : Blocks.GRAVEL.getDefaultState();
		Sprite sprite = MinecraftClient.getInstance().getBlockRenderManager().getModels().getModelParticleSprite(state);
		VertexConsumer out = consumers.getBuffer(RenderLayer.getEntityCutoutNoCull(SpriteAtlasTexture.BLOCK_ATLAS_TEXTURE));
		float h = blade ? 2.0f : Machinery.BED_HALF - 0.06f;
		float z0 = blade ? 3.7f : Machinery.BED_Z0 + 0.7f;
		float z1 = blade ? 3.8f + fill * 1.5f : Machinery.BED_Z1 + 0.05f;
		float floor = blade ? 0.02f : Machinery.BED_FLOOR + 0.02f;
		// A heap slopes in towards its crown, which sits towards the tail where it settled
		float inset = 0.55f * Math.min(1f, fill * 3f);
		float tx = h - inset;
		float tz0 = z0 + inset * 1.4f;
		float tz1 = z1 - inset * 0.7f;
		float shade = 0.85f;
		quad(out, at, sprite, light, shade, -h, floor, z0, -tx, height, tz0, -tx, height, tz1, -h, floor, z1);
		quad(out, at, sprite, light, shade, h, floor, z1, tx, height, tz1, tx, height, tz0, h, floor, z0);
		quad(out, at, sprite, light, 0.75f, h, floor, z0, tx, height, tz0, -tx, height, tz0, -h, floor, z0);
		quad(out, at, sprite, light, 0.75f, -h, floor, z1, -tx, height, tz1, tx, height, tz1, h, floor, z1);
		quad(out, at, sprite, light, 1f, -tx, height, tz0, tx, height, tz0, tx, height, tz1, -tx, height, tz1);
	}

	private static void quad(VertexConsumer out, MatrixStack.Entry at, Sprite sprite, int light, float shade,
			float x0, float y0, float z0, float x1, float y1, float z1, float x2, float y2, float z2, float x3, float y3, float z3) {
		float ax = x1 - x0;
		float ay = y1 - y0;
		float az = z1 - z0;
		float bx = x3 - x0;
		float by = y3 - y0;
		float bz = z3 - z0;
		float nx = ay * bz - az * by;
		float ny = az * bx - ax * bz;
		float nz = ax * by - ay * bx;
		float length = (float) Math.sqrt(nx * nx + ny * ny + nz * nz);
		if (length < 1.0e-6f) {
			return;
		}
		nx /= length;
		ny /= length;
		nz /= length;
		Matrix4f m = at.getPositionMatrix();
		float u0 = sprite.getMinU();
		float u1 = sprite.getMaxU();
		float v0 = sprite.getMinV();
		float v1 = sprite.getMaxV();
		vertex(out, m, at, x0, y0, z0, u0, v1, shade, light, nx, ny, nz);
		vertex(out, m, at, x1, y1, z1, u0, v0, shade, light, nx, ny, nz);
		vertex(out, m, at, x2, y2, z2, u1, v0, shade, light, nx, ny, nz);
		vertex(out, m, at, x3, y3, z3, u1, v1, shade, light, nx, ny, nz);
	}

	private static void vertex(VertexConsumer out, Matrix4f m, MatrixStack.Entry at, float x, float y, float z, float u, float v, float shade, int light,
			float nx, float ny, float nz) {
		out.vertex(m, x, y, z).color(shade, shade, shade, 1f).texture(u, v).overlay(OverlayTexture.DEFAULT_UV).light(light).normal(at, nx, ny, nz);
	}
}
