package dev.golfgti.client.render;

import java.util.Arrays;
import java.util.Random;

/**
 * Where a body shell parts when a crash tears a section off it. A real shell does not come apart along a ruled line:
 * it rips along a ragged one that wanders round the body, slanted by the blow, with the sheet metal left curled at
 * the edge and the pillars snapped at different heights. This cuts a shell's mesh along such lines, one set of them
 * for each of a few variants so that two cars do not tear alike, and adds the curled lips of metal along every cut.
 *
 * Plain arithmetic on the mesh arrays of {@link CarMesh}, with nothing of the game in it.
 */
final class ShellTear {
	/** How many different ways a shell can tear. */
	static final int VARIANTS = 6;
	/** Marks a face that is a torn lip: with it, the section it rides on (bits 0-2) and the tear that bares it (bits 3-5). */
	static final int LIP = 0x40;
	static final int FRONT = 1;
	static final int REAR = 2;
	static final int ROOF = 4;

	private static final int QUAD = 23;
	/** Trim further out than this is the lining of a pillar, and parts with the skin over it. */
	private static final float PILLAR_X = 0.78f;

	/** A part cut up, and for each of its faces the section it belongs to, or its {@link #LIP} marking. */
	record Torn(float[] data, byte[] sections) {
	}

	private ShellTear() {
	}

	/**
	 * @param part   body_paint (the skin), body (trim and structure) or glass
	 * @param cuts   where the shell parts: front, rear, the waist under the roof, and the lining over the heads
	 */
	static Torn tear(String part, float[] source, float[] cuts, int variant) {
		Random random = new Random(7919L * variant + 13);
		Rip front = new Rip(random, 2, cuts[0], 1f);
		Rip rear = new Rip(random, 2, cuts[1], 0.7f);
		// The pillars snap some way above the waist
		Rip roof = new Rip(random, 1, cuts[2] + 0.2f, 1f);
		boolean skin = part.equals("body_paint");
		boolean glass = part.equals("glass");
		Work work = new Work(source);
		if (glass) {
			// Glass does not tear: a pane goes whole with whichever section holds most of it
			front = new Rip(cuts[0]);
			rear = new Rip(cuts[1]);
		}
		work.rip(front, 1f, FRONT, !glass, skin, Float.NaN, false);
		work.rip(rear, -1f, REAR, !glass, skin, Float.NaN, false);
		if (skin) {
			work.rip(roof, 1f, ROOF, true, true, Float.NaN, false);
		} else if (glass) {
			// Glass goes with the roof whole
			work.rip(roof, 1f, ROOF, false, false, cuts[2], false);
		} else {
			// Inside, only the pillar linings tear with the skin; the rest stays unless it is over the heads
			work.rip(roof, 1f, ROOF, true, false, cuts[3], true);
		}
		return new Torn(Arrays.copyOf(work.data, work.count * QUAD), Arrays.copyOf(work.sections, work.count));
	}

	/** One ragged line: round the body at some place along it, or level across the pillars. */
	private static final class Rip {
		final int axis;
		final float base;
		final float slopeX;
		final float slopeY;
		final float waveA;
		final float waveAt;
		final float waveAphase;
		final float waveB;
		final float waveBt;
		final float waveBphase;
		final float jitter;
		/** However the line wanders, it stays within this of where the shell is meant to part. */
		final float reach;
		final int salt;

		Rip(Random random, int axis, float base, float amount) {
			this.axis = axis;
			this.base = base;
			if (axis == 2) {
				// Slanted across the car and from sill to roof, as the blow that tore it was
				this.slopeX = (random.nextFloat() - 0.5f) * 0.36f;
				this.slopeY = (random.nextFloat() - 0.5f) * 0.40f;
				this.waveA = 0.03f + random.nextFloat() * 0.03f;
				this.waveAt = 3f + random.nextFloat() * 4f;
				this.waveB = 0.03f + random.nextFloat() * 0.03f;
				this.waveBt = 4f + random.nextFloat() * 5f;
				this.jitter = 0.045f * amount;
				this.reach = 0.26f * amount;
			} else {
				// Higher on one side than the other, and from pillar to pillar
				this.slopeX = (random.nextFloat() - 0.5f) * 0.2f;
				this.slopeY = 0f;
				this.waveA = 0.05f + random.nextFloat() * 0.05f;
				this.waveAt = 1.5f + random.nextFloat() * 2f;
				this.waveB = 0f;
				this.waveBt = 0f;
				this.jitter = 0.04f * amount;
				this.reach = 0.2f * amount;
			}
			this.waveAphase = random.nextFloat() * 6.2832f;
			this.waveBphase = random.nextFloat() * 6.2832f;
			this.salt = random.nextInt();
		}

		/** A ruled line across the car, for what does not tear raggedly. */
		Rip(float base) {
			this.axis = 2;
			this.base = base;
			this.slopeX = 0f;
			this.slopeY = 0f;
			this.waveA = 0f;
			this.waveAt = 0f;
			this.waveAphase = 0f;
			this.waveB = 0f;
			this.waveBt = 0f;
			this.waveBphase = 0f;
			this.jitter = 0f;
			this.reach = 1f;
			this.salt = 0;
		}

		/** How far a point lies beyond the line: ahead of it, or above it. */
		float beyond(float x, float y, float z) {
			float ragged = this.jitter * (hash(x, y, z, this.salt) * 2f - 1f);
			if (this.axis == 2) {
				float wander = this.slopeX * x + this.slopeY * (y - 0.9f) + this.waveA * (float) Math.sin(this.waveAt * x + this.waveAphase)
						+ this.waveB * (float) Math.sin(this.waveBt * y + this.waveBphase);
				return z - (this.base + this.reach * (float) Math.tanh(wander / this.reach) + ragged);
			}
			float wander = this.slopeX * x + this.waveA * (float) Math.sin(this.waveAt * z + this.waveAphase);
			return y - (this.base + this.reach * (float) Math.tanh(wander / this.reach) + ragged);
		}
	}

	/** The same number, 0 to 1, for the same point every time: faces that share a corner tear at the same place there. */
	private static float hash(float x, float y, float z, int salt) {
		int h = Math.round(x * 500f) * 73856093 ^ Math.round(y * 500f) * 19349663 ^ Math.round(z * 500f) * 83492791 ^ salt * 0x9E3779B9;
		h ^= h >>> 13;
		h *= 0x5bd1e995;
		h ^= h >>> 15;
		return (h & 0xFFFF) / 65535f;
	}

	private static final class Work {
		/** A torn edge is saw-toothed about this finely, however long the faces it crosses. */
		private static final float TOOTH = 0.07f;

		float[] data;
		byte[] sections;
		int count;

		private float[] out;
		private byte[] of;
		private int n;

		Work(float[] source) {
			this.data = source;
			this.count = source.length / QUAD;
			this.sections = new byte[this.count];
		}

		private void room(int quads) {
			if ((this.n + quads) * QUAD > this.out.length) {
				this.out = Arrays.copyOf(this.out, Math.max(this.out.length * 2, (this.n + quads) * QUAD));
				this.of = Arrays.copyOf(this.of, this.out.length / QUAD);
			}
		}

		private void put(float[] from, int q, int section) {
			room(1);
			System.arraycopy(from, q, this.out, this.n * QUAD, QUAD);
			this.of[this.n++] = (byte) section;
		}

		/**
		 * Parts what lies beyond a line from what is left of the cabin.
		 *
		 * @param sign      1 if beyond the line is what tears off, -1 if it is what lies short of it
		 * @param level     if a number, faces are not cut but go whole by the height of their middle
		 * @param pillars   with {@code level}: faces out at the pillars are cut along the line all the same
		 */
		void rip(Rip rip, float sign, int section, boolean lips, boolean twoSided, float level, boolean pillars) {
			this.out = new float[Math.max(1, this.count) * QUAD * 2];
			this.of = new byte[Math.max(1, this.count) * 2];
			this.n = 0;
			float[] g = new float[4];
			float[] strip = new float[QUAD];
			for (int i = 0; i < this.count; i++) {
				int q = i * QUAD;
				int was = this.sections[i];
				if ((was & LIP) != 0) {
					// A lip rides on whatever its edge belongs to
					if ((was & 7) == 0 && sign * (rip.beyond(this.data[q], this.data[q + 1], this.data[q + 2])
							+ rip.beyond(this.data[q + 5], this.data[q + 6], this.data[q + 7])) > 0f) {
						was |= section;
					}
					put(this.data, q, was);
					continue;
				}
				if (was != 0) {
					put(this.data, q, was);
					continue;
				}
				if (!Float.isNaN(level)) {
					float x = (this.data[q] + this.data[q + 5] + this.data[q + 10] + this.data[q + 15]) / 4f;
					if (!pillars || Math.abs(x) <= PILLAR_X) {
						float y = (this.data[q + 1] + this.data[q + 6] + this.data[q + 11] + this.data[q + 16]) / 4f;
						put(this.data, q, y > level ? section : 0);
						continue;
					}
				}
				int first = -1;
				int beyond = 0;
				for (int v = 0; v < 4; v++) {
					g[v] = sign * rip.beyond(this.data[q + v * 5], this.data[q + v * 5 + 1], this.data[q + v * 5 + 2]);
				}
				for (int v = 0; v < 4; v++) {
					boolean here = g[v] > 0f;
					beyond += here ? 1 : 0;
					// The corner that starts a pair lying on one side, the one before it being on the other
					if (here == g[(v + 1) % 4] > 0f && here != g[(v + 3) % 4] > 0f) {
						first = v;
					}
				}
				if (beyond != 2 || first < 0) {
					// Not crossed from edge to opposite edge: it goes whole with the side most of it is on
					put(this.data, q, g[0] + g[1] + g[2] + g[3] > 0f ? section : 0);
					continue;
				}
				// a and b lie on one side, c and d on the other; the tear runs across from the edge b-c to the edge d-a.
				// The face is taken in strips along it, each torn at its own place.
				int a = q + first * 5;
				int b = q + (first + 1) % 4 * 5;
				int c = q + (first + 2) % 4 * 5;
				int d = q + (first + 3) % 4 * 5;
				float run = (float) Math.sqrt(square(this.data[b] - this.data[a]) + square(this.data[b + 1] - this.data[a + 1]) + square(this.data[b + 2] - this.data[a + 2]));
				int strips = Math.max(1, Math.min(8, Math.round(run / TOOTH)));
				System.arraycopy(this.data, q + 20, strip, 20, 3);
				for (int s = 0; s < strips; s++) {
					between(strip, 0, a, b, s, strips);
					between(strip, 5, a, b, s + 1, strips);
					between(strip, 10, d, c, s + 1, strips);
					between(strip, 15, d, c, s, strips);
					tear(strip, rip, sign, section, lips, twoSided);
				}
			}
			this.data = this.out;
			this.sections = this.of;
			this.count = this.n;
		}

		private static float square(float value) {
			return value * value;
		}

		/** A point so many steps along from one corner to another; the corners themselves exactly, so that neighbours agree. */
		private void between(float[] into, int at, int from, int to, int step, int steps) {
			int source = step == 0 ? from : step == steps ? to : -1;
			for (int k = 0; k < 5; k++) {
				into[at + k] = source >= 0 ? this.data[source + k] : this.data[from + k] + (this.data[to + k] - this.data[from + k]) * step / steps;
			}
		}

		/** Tears one strip, whose first two corners are meant to lie on one side of the line and the other two on the other. */
		private void tear(float[] strip, Rip rip, float sign, int section, boolean lips, boolean twoSided) {
			float ga = sign * rip.beyond(strip[0], strip[1], strip[2]);
			float gb = sign * rip.beyond(strip[5], strip[6], strip[7]);
			float gc = sign * rip.beyond(strip[10], strip[11], strip[12]);
			float gd = sign * rip.beyond(strip[15], strip[16], strip[17]);
			float tb = gb / (gb - gc);
			float td = gd / (gd - ga);
			if (ga > 0f != gb > 0f || gc > 0f != gd > 0f || ga > 0f == gd > 0f || !(tb > 0.03f && tb < 0.97f && td > 0.03f && td < 0.97f)) {
				// The ragged line has stepped clear of this strip: a tooth, or the gap beside one
				put(strip, 0, ga + gb + gc + gd > 0f ? section : 0);
				return;
			}
			int near = ga > 0f ? section : 0;
			int far = section - near;
			room(6);
			int one = this.n * QUAD;
			int two = one + QUAD;
			for (int k = 0; k < 5; k++) {
				float p = strip[5 + k] + (strip[10 + k] - strip[5 + k]) * tb;
				float r = strip[15 + k] + (strip[k] - strip[15 + k]) * td;
				this.out[one + k] = strip[k];
				this.out[one + 5 + k] = strip[5 + k];
				this.out[one + 10 + k] = p;
				this.out[one + 15 + k] = r;
				this.out[two + k] = r;
				this.out[two + 5 + k] = p;
				this.out[two + 10 + k] = strip[10 + k];
				this.out[two + 15 + k] = strip[15 + k];
			}
			System.arraycopy(strip, 20, this.out, one + 20, 3);
			System.arraycopy(strip, 20, this.out, two + 20, 3);
			this.of[this.n] = (byte) near;
			this.of[this.n + 1] = (byte) far;
			this.n += 2;
			if (lips) {
				// Each side of the tear keeps its own curled edge; it shows once the other side has gone
				float into = sign * (near != 0 ? -1f : 1f);
				lip(one + 10, one + 15, near, section, rip, into, twoSided);
				lip(one + 10, one + 15, far, section, rip, -into, twoSided);
			}
		}

		/**
		 * A strip of metal bent in from a torn edge between two points of the output: a little way towards the middle
		 * of the car, and curled into the gap or back from it, by amounts that differ from corner to corner.
		 *
		 * @param into which way along the rip's axis the gap lies from this side
		 */
		private void lip(int p, int r, int owner, int tear, Rip rip, float into, boolean twoSided) {
			int salt = rip.salt + (into > 0f ? 17 : 91);
			float[] bentP = bent(this.out, p, rip.axis, into, salt);
			float[] bentR = bent(this.out, r, rip.axis, into, salt);
			float ex = this.out[r] - this.out[p];
			float ey = this.out[r + 1] - this.out[p + 1];
			float ez = this.out[r + 2] - this.out[p + 2];
			float nx = ey * bentP[2] - ez * bentP[1];
			float ny = ez * bentP[0] - ex * bentP[2];
			float nz = ex * bentP[1] - ey * bentP[0];
			float length = (float) Math.sqrt(nx * nx + ny * ny + nz * nz);
			if (length < 1.0e-7f) {
				return;
			}
			nx /= length;
			ny /= length;
			nz /= length;
			int[] from = {p, r, r, p};
			for (int side = 0; side < (twoSided ? 2 : 1); side++) {
				int q = this.n * QUAD;
				// The edge, then the bent corners; turned round for the face that looks the other way
				float[][] move = side == 0 ? new float[][] {null, null, bentR, bentP} : new float[][] {bentP, bentR, null, null};
				for (int v = 0; v < 4; v++) {
					for (int k = 0; k < 5; k++) {
						this.out[q + v * 5 + k] = this.out[from[v] + k] + (k < 3 && move[v] != null ? move[v][k] : 0f);
					}
				}
				float turn = side == 0 ? 1f : -1f;
				this.out[q + 20] = nx * turn;
				this.out[q + 21] = ny * turn;
				this.out[q + 22] = nz * turn;
				this.of[this.n++] = (byte) (LIP | owner | tear << 3);
			}
		}

		private static float[] bent(float[] out, int at, int axis, float into, int salt) {
			float x = out[at];
			float y = out[at + 1];
			float z = out[at + 2];
			float inward = 0.02f + 0.07f * hash(x, y, z, salt);
			float curl = -0.03f + 0.10f * hash(x, y, z, salt + 1);
			if (axis == 2) {
				float dx = -x;
				float dy = 0.9f - y;
				float length = (float) Math.sqrt(dx * dx + dy * dy);
				if (length < 1.0e-3f) {
					dx = 0f;
					dy = 1f;
					length = 1f;
				}
				return new float[] {dx / length * inward, dy / length * inward, into * curl};
			}
			return new float[] {-Math.signum(x) * inward, into * curl, 0f};
		}
	}
}
