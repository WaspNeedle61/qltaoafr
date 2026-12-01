package dev.golfgti.client.render;

import java.util.ArrayDeque;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Random;

/**
 * Where a body shell parts when a crash tears a section off it, and where its panels split when they are crushed.
 *
 * A real shell does not come apart along a ruled line, nor along an evenly jagged one. Photographs and crash
 * investigators' accounts of severed cars show a mixture: stretches where the spot welds of a seam have let go one
 * after another, leaving a straight edge with a step where the tear jumped to the next seam; open sheet (roof, floor,
 * wings) torn into tongues that curl back; box members (sills, pillars) snapped short, each at its own place; the
 * inner structure parting somewhere else than the skin over it; bare steel inside every curl; and the wiring loom
 * hanging out of both halves. This cuts a shell's mesh along such lines, one set of them for each of a few variants
 * so that two cars do not tear alike, and adds the curled metal and the wires.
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
	/** In a face's rupture marking: an edge curled back from the rupture, there only once it has opened. */
	static final int RUPTURE_LIP = 0x80;
	/** Ruptures to each crush zone; the second opens at a deeper crush than the first. */
	static final int RUPTURES_PER_ZONE = 2;
	private static final int ZONES = 7;

	private static final int QUAD = 23;
	/** Trim further out than this is the lining of a pillar, and parts with the skin over it. */
	private static final float PILLAR_X = 0.78f;

	/**
	 * A part cut up; for each of its faces the section it belongs to, or its {@link #LIP} marking; and the number
	 * (from 1) of the rupture that swallows it, or with {@link #RUPTURE_LIP} of the one that bares it.
	 */
	record Torn(float[] data, byte[] sections, byte[] ruptures) {
	}

	private ShellTear() {
	}

	/**
	 * @param parts   body_paint (the skin), body (trim and structure) and glass, those that there are
	 * @param cuts    where the shell parts: front, rear, the waist under the roof, and the lining over the heads
	 * @param metalUv where in the texture bare steel is, for the inside of torn skin; null leaves it painted
	 * @param wireUv  where black is, for the wiring that hangs out of a tear; null leaves the wiring out
	 */
	static Map<String, Torn> tear(Map<String, float[]> parts, float[] cuts, int variant, float[] metalUv, float[] wireUv) {
		Random random = new Random(7919L * variant + 13);
		Rip front = new Rip(random, 2, cuts[0], 1f);
		Rip rear = new Rip(random, 2, cuts[1], 0.7f);
		// The pillars snap some way above the waist
		Rip roof = new Rip(random, 1, cuts[2] + 0.2f, 1f);
		float[] skin = parts.get("body_paint");
		float half = 0f;
		float top = 0f;
		float roofBack = Float.MAX_VALUE;
		float roofFront = -Float.MAX_VALUE;
		for (int pass = 0; skin != null && pass < 2; pass++) {
			for (int at = 0; at + QUAD <= skin.length; at += QUAD) {
				for (int v = 0; v < 4; v++) {
					half = Math.max(half, Math.abs(skin[at + v * 5]));
					top = Math.max(top, skin[at + v * 5 + 1]);
					// Second time round, with the height of the roof known: how far along the car it reaches
					if (pass == 1 && skin[at + v * 5 + 1] > top - 0.1f && skin[at + 21] > 0.8f) {
						roofBack = Math.min(roofBack, skin[at + v * 5 + 2]);
						roofFront = Math.max(roofFront, skin[at + v * 5 + 2]);
					}
				}
			}
		}
		if (roofBack > roofFront) {
			roofBack = cuts[1];
			roofFront = cuts[0];
		}
		Rupture[] ruptures = skin != null ? Rupture.all(random, cuts, half, top, roofBack, roofFront) : new Rupture[0];
		boolean structure = parts.containsKey("body");
		Extra extra = new Extra(structure ? metalUv : null);
		Map<String, Torn> out = new LinkedHashMap<>();
		if (skin != null) {
			Work work = new Work(skin, extra);
			work.rip(front, 1f, FRONT, true, true, Float.NaN, false);
			work.rip(rear, -1f, REAR, true, true, Float.NaN, false);
			work.rip(roof, 1f, ROOF, true, true, Float.NaN, false);
			for (int i = 0; i < ruptures.length; i++) {
				work.rupture(ruptures[i], i + 1, true);
			}
			out.put("body_paint", work.done());
		}
		if (structure) {
			// The structure parts a little way from where the skin over it does
			Work work = new Work(parts.get("body"), null);
			work.rip(front.inner(), 1f, FRONT, true, false, Float.NaN, false);
			work.rip(rear.inner(), -1f, REAR, true, false, Float.NaN, false);
			// Inside, only the pillar linings tear with the skin; the rest stays unless it is over the heads
			work.rip(roof.inner(), 1f, ROOF, true, false, cuts[3], true);
			for (int i = 0; i < ruptures.length; i++) {
				work.rupture(ruptures[i].inner(), i + 1, false);
			}
			if (wireUv != null) {
				wires(extra, new Random(104729L * variant + 7), cuts[0], 1f, FRONT, wireUv);
				wires(extra, new Random(104729L * variant + 8), cuts[1], -1f, REAR, wireUv);
			}
			work.append(extra);
			out.put("body", work.done());
		}
		if (parts.containsKey("glass")) {
			// Glass does not tear: a pane goes whole with whichever section holds most of it
			Work work = new Work(parts.get("glass"), null);
			work.rip(new Rip(cuts[0]), 1f, FRONT, false, false, Float.NaN, false);
			work.rip(new Rip(cuts[1]), -1f, REAR, false, false, Float.NaN, false);
			work.rip(roof, 1f, ROOF, false, false, cuts[2], false);
			out.put("glass", work.done());
		}
		return out;
	}

	/**
	 * The wiring loom, pulled out of both sides of a tear: a few strands from the cabin's side and a few from the
	 * section's, each sagging towards the road.
	 *
	 * @param dir which way along the car the section lies from the cabin
	 */
	private static void wires(Extra extra, Random random, float base, float dir, int section, float[] uv) {
		float[] quad = new float[QUAD];
		for (int side = 0; side < 2; side++) {
			// From the cabin towards the section, or back from the section
			float out = side == 0 ? dir : -dir;
			int marking = LIP | (side == 0 ? 0 : section) | section << 3;
			for (int strand = 0; strand < 5; strand++) {
				float x = (random.nextBoolean() ? 1f : -1f) * (strand == 0 ? 0.08f : 0.35f + random.nextFloat() * 0.5f);
				float y = 0.42f + random.nextFloat() * 0.5f;
				float start = base - out * (0.10f + random.nextFloat() * 0.08f);
				float length = 0.26f + random.nextFloat() * 0.32f;
				float drop = Math.min(y - 0.13f, 0.15f + random.nextFloat() * 0.5f);
				float sway = (random.nextFloat() - 0.5f) * 0.16f;
				float phase = random.nextFloat() * 3f;
				float thick = 0.006f + random.nextFloat() * 0.004f;
				float[] last = null;
				for (int k = 0; k <= 5; k++) {
					float s = k / 5f;
					float[] at = {x + sway * (float) Math.sin(s * 2.4f + phase) * s, y - drop * s * s, start + out * length * (float) Math.pow(s, 0.8)};
					if (last != null) {
						// Two ribbons crossed, so that the strand has some thickness from wherever it is seen
						for (int turn = 0; turn < 2; turn++) {
							float wx = turn == 0 ? thick : 0f;
							float wy = turn == 0 ? 0f : thick;
							float[][] corners = {{last[0] - wx, last[1] - wy, last[2]}, {last[0] + wx, last[1] + wy, last[2]},
									{at[0] + wx, at[1] + wy, at[2]}, {at[0] - wx, at[1] - wy, at[2]}};
							for (int v = 0; v < 4; v++) {
								System.arraycopy(corners[v], 0, quad, v * 5, 3);
								quad[v * 5 + 3] = uv[0];
								quad[v * 5 + 4] = uv[1];
							}
							quad[20] = turn == 0 ? 0f : 1f;
							quad[21] = turn == 0 ? 1f : 0f;
							quad[22] = 0f;
							extra.add(quad, marking, 0);
						}
					}
					last = at;
				}
			}
		}
	}

	/** What a curled edge needs to know of the line it lies along. */
	private interface Edge {
		/** How far along the line a point is, in metres or thereabouts. */
		float along(float x, float y, float z);

		/** 0 where a seam let go or a member snapped and left a short flange, 1 where sheet tore into tongues. */
		float weight(float x, float y, float z);

		/** Which way the middle of the car lies from a point. */
		void inward(float x, float y, float z, float[] into);

		/** Above this, of a number that wanders 0 to 1 along the line, the metal flares outwards instead of folding in. */
		float flare();

		/** How long the tongues are, 1 being those of a shell torn in two. */
		float scale();

		/** How far round a tongue is bent, in radians, for a number 0 to 1. */
		float bend(float chance);

		int salt();

		/** How long the tongue at a point is, where that is laid down by the shape of the opening; otherwise negative. */
		default float tongue(float x, float y, float z) {
			return -1f;
		}

		/** How many pleats the sheet is pushed up into at a point, if it is not simply curled. */
		default int folds(float x, float y, float z) {
			return 0;
		}
	}

	/** One ragged line: round the body at some place along it, or level across the pillars. */
	private static final class Rip implements Edge {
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
		final float amount;
		/** However the line wanders, it stays within this of where the shell is meant to part. */
		final float reach;
		final int salt;
		/** The structure under the skin, which parts along a line of its own near the skin's. */
		final boolean inner;

		Rip(Random random, int axis, float base, float amount) {
			this.axis = axis;
			this.base = base;
			this.amount = amount;
			this.inner = false;
			if (axis == 2) {
				// Slanted across the car and from sill to roof, as the blow that tore it was
				this.slopeX = (random.nextFloat() - 0.5f) * 0.36f;
				this.slopeY = (random.nextFloat() - 0.5f) * 0.40f;
				this.waveA = 0.03f + random.nextFloat() * 0.03f;
				this.waveAt = 3f + random.nextFloat() * 4f;
				this.waveB = 0.03f + random.nextFloat() * 0.03f;
				this.waveBt = 4f + random.nextFloat() * 5f;
				this.reach = 0.26f * amount;
			} else {
				// Higher on one side than the other, and from pillar to pillar
				this.slopeX = (random.nextFloat() - 0.5f) * 0.2f;
				this.slopeY = 0f;
				this.waveA = 0.05f + random.nextFloat() * 0.05f;
				this.waveAt = 1.5f + random.nextFloat() * 2f;
				this.waveB = 0f;
				this.waveBt = 0f;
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
			this.amount = 0f;
			this.reach = 1f;
			this.salt = 0;
			this.inner = false;
		}

		private Rip(Rip skin) {
			this.axis = skin.axis;
			this.base = skin.base;
			this.slopeX = skin.slopeX;
			this.slopeY = skin.slopeY;
			this.waveA = skin.waveA;
			this.waveAt = skin.waveAt;
			this.waveAphase = skin.waveAphase;
			this.waveB = skin.waveB;
			this.waveBt = skin.waveBt;
			this.waveBphase = skin.waveBphase;
			this.amount = skin.amount;
			this.reach = skin.reach;
			this.salt = skin.salt;
			this.inner = true;
		}

		Rip inner() {
			return new Rip(this);
		}

		@Override
		public float along(float x, float y, float z) {
			// Round the body from under the floor, so that the place where the count starts again is out of sight
			return this.axis == 2 ? (float) Math.atan2(x, y - 0.9f) * 0.9f : z + (x > 0f ? 7f : 0f);
		}

		@Override
		public float weight(float x, float y, float z) {
			if (this.amount == 0f) {
				return 0f;
			}
			if (this.axis != 2) {
				// Pillars are box members
				return 0.15f;
			}
			float weight = smooth((noise(along(x, y, z) * 0.9f, this.salt + 2) - 0.42f) / 0.16f);
			// So are the sills
			return y < 0.5f && Math.abs(x) > 0.7f ? weight * 0.2f : weight;
		}

		@Override
		public void inward(float x, float y, float z, float[] into) {
			if (this.axis == 2) {
				float dx = -x;
				float dy = 0.9f - y;
				float length = (float) Math.sqrt(dx * dx + dy * dy);
				into[0] = length < 1.0e-3f ? 0f : dx / length;
				into[1] = length < 1.0e-3f ? 1f : dy / length;
			} else {
				into[0] = -Math.signum(x);
				into[1] = 0f;
			}
			into[2] = 0f;
		}

		@Override
		public float flare() {
			return 0.6f;
		}

		@Override
		public float scale() {
			return 1f;
		}

		@Override
		public float bend(float chance) {
			return 0.5f + 2.2f * chance;
		}

		@Override
		public int salt() {
			return this.salt;
		}

		/** How far the line strays, at a point, from its smooth course. */
		private float ragged(float x, float y, float z) {
			if (this.amount == 0f) {
				return 0f;
			}
			float u = along(x, y, z);
			float shift = this.inner ? 1.7f : 0f;
			float fine = 0.012f * (hash(x, y, z, this.salt) * 2f - 1f);
			if (this.axis != 2) {
				// Each pillar at a height of its own
				return this.amount * ((cell(u * 1.6f + shift, this.salt + 3) - 0.5f) * 0.10f + fine);
			}
			float weight = weight(x, y, z);
			// A seam unzipped: straight, with the scallops of welds pulled out of the flange, and a step to the next
			float seam = (cell(u * 2.2f + shift * 0.3f, this.salt + 3) - 0.5f) * 0.07f + 0.012f * Math.abs((float) Math.sin(u * 70f));
			// Sheet torn into tongues, longer on one flank than the other and of no two sizes alike
			float phase = u * 5f + 1.2f * noise(u * 2f, this.salt + 6) + shift;
			float part = phase - (float) Math.floor(phase);
			float tongue = part < 0.7f ? part / 0.7f : (1f - part) / 0.3f;
			float size = (0.05f + 0.07f * noise(u * 1.7f, this.salt + 8)) * (this.inner ? 0.7f : 1f);
			return this.amount * (seam * (1f - weight) + (tongue - 0.5f) * 2f * size * weight + fine * (0.4f + 0.6f * weight) + (this.inner ? 0.02f : 0f));
		}

		/** How far a point lies beyond the line: ahead of it, or above it. */
		float beyond(float x, float y, float z) {
			float ragged = ragged(x, y, z);
			if (this.axis == 2) {
				float wander = this.slopeX * x + this.slopeY * (y - 0.9f) + this.waveA * (float) Math.sin(this.waveAt * x + this.waveAphase)
						+ this.waveB * (float) Math.sin(this.waveBt * y + this.waveBphase);
				return z - (this.base + this.reach * (float) Math.tanh(wander / this.reach) + ragged);
			}
			float wander = this.slopeX * x + this.waveA * (float) Math.sin(this.waveAt * z + this.waveAphase);
			return y - (this.base + this.reach * (float) Math.tanh(wander / this.reach) + ragged);
		}
	}

	/**
	 * A split in a crushed panel: a lens-shaped opening along a wavering line across the flank of the car or its
	 * roof, wider in some places than others and running out to a crack at each end.
	 */
	private static final class Rupture implements Edge {
		/** Sheet pulled apart across a crease: a lens-shaped split, which may branch at one end. */
		static final int SPLIT = 0;
		/** Sheet ploughed up by what struck it: two cracks run apart, and the strip between them is pushed up in pleats where they stop. */
		static final int WEDGE = 1;
		/** Sheet punched through: cracks run out from one point and the tongues between them are bent back. */
		static final int PETALS = 2;
		/** A welded seam let go: a long narrow gap with a scalloped edge and only a short flange left along it. */
		static final int SEAM = 3;
		/** From one scallop of a parted seam to the next. */
		private static final float PITCH = 0.08f;

		final int kind;
		/** 1 or -1 for the left or right flank, 0 for the roof. */
		final int side;
		/** Skin nearer the middle of the car than this (or lower, on the roof) is not this panel. */
		final float limit;
		final float centreA;
		final float centreB;
		final float cos;
		final float sin;
		final float length;
		/** Half the opening at its widest; of a punched hole, how far its edge is from its middle. */
		final float width;
		final float bow;
		final float phase;
		final int salt;
		final boolean inner;
		/** Which end of a split branches, 1 or -1, or 0 for neither. */
		final float fork;
		final int petals;
		final float flare;
		private final float reachAlong;
		private final float reachAcross;

		Rupture(Random random, int kind, int side, float limit, float centreA, float centreB, float angle, float length, float width) {
			this.kind = kind;
			this.side = side;
			this.limit = limit;
			this.centreA = centreA;
			this.centreB = centreB;
			this.cos = (float) Math.cos(angle);
			this.sin = (float) Math.sin(angle);
			this.length = kind == PETALS ? width * 2f : length;
			this.width = width;
			this.bow = kind == SPLIT ? (random.nextFloat() - 0.5f) * 0.5f : 0f;
			this.phase = random.nextFloat() * 6.2832f;
			this.salt = random.nextInt();
			this.inner = false;
			this.fork = kind == SPLIT && random.nextFloat() < 0.7f ? random.nextBoolean() ? 1f : -1f : 0f;
			this.petals = 4 + random.nextInt(3);
			// What is punched in from outside mostly folds inwards; a seam's flange stays turned in
			this.flare = kind == PETALS ? random.nextFloat() < 0.6f ? 0.92f : 0.08f : kind == SEAM ? 0.8f : 0.35f;
			this.reachAlong = reachAlong();
			this.reachAcross = reachAcross();
		}

		private Rupture(Rupture skin) {
			this.kind = skin.kind;
			this.side = skin.side;
			this.limit = skin.limit;
			this.centreA = skin.centreA;
			this.centreB = skin.centreB;
			this.cos = skin.cos;
			this.sin = skin.sin;
			this.length = skin.length;
			this.width = skin.width * 0.8f;
			this.bow = skin.bow;
			this.phase = skin.phase;
			this.salt = skin.salt;
			this.inner = true;
			// What is under the skin breaks through, without the skin's fine cracks
			this.fork = 0f;
			this.petals = skin.petals;
			this.flare = skin.flare;
			this.reachAlong = reachAlong();
			this.reachAcross = reachAcross();
		}

		private float reachAlong() {
			return switch (this.kind) {
				case PETALS -> this.width * 1.75f;
				case SPLIT -> this.length / 2f * (this.fork != 0f ? 1.25f : 1f);
				default -> this.length / 2f;
			};
		}

		private float reachAcross() {
			return switch (this.kind) {
				case PETALS -> this.width * 1.75f;
				case WEDGE -> this.width * 1.6f;
				case SEAM -> this.width * 1.1f;
				default -> this.fork != 0f ? Math.max(this.width * 1.45f, 0.19f * this.length + this.width) : this.width * 1.45f;
			};
		}

		/** What lies close under the skin opens with it, a little less widely. */
		Rupture inner() {
			return new Rupture(this);
		}

		/** Two to each crush zone, in the order of the zones: front left and right, rear, sides, roof. */
		static Rupture[] all(Random random, float[] cuts, float half, float top, float roofBack, float roofFront) {
			Rupture[] all = new Rupture[ZONES * RUPTURES_PER_ZONE];
			float flank = half - 0.2f;
			// Heights are the Golf's, brought to the height of this car's waist
			float scale = cuts[2] / 1.13f;
			for (int zone = 0; zone < ZONES; zone++) {
				int side = zone == 6 ? 0 : zone % 2 == 0 ? 1 : -1;
				Rupture first;
				Rupture second;
				if (zone < 4) {
					// A wing or a rear quarter: ploughed up from the end that was struck, or split along its crease; then
					// the seam behind the wheel arch lets go, or something comes through the panel
					boolean front = zone < 2;
					float end = front ? cuts[0] : cuts[1];
					float away = front ? 1f : -1f;
					float height = (front ? 0.78f : 0.82f) * scale;
					if (random.nextFloat() < 0.5f) {
						first = new Rupture(random, WEDGE, side, flank, end + away * (0.5f + random.nextFloat() * 0.25f), height + random.nextFloat() * 0.14f,
								(front ? 3.1416f : 0f) + (random.nextFloat() - 0.5f) * 0.4f, 0.36f + random.nextFloat() * 0.2f, 0.04f + random.nextFloat() * 0.03f);
					} else {
						first = new Rupture(random, SPLIT, side, flank, end + away * (0.45f + random.nextFloat() * 0.3f), height + random.nextFloat() * 0.14f,
								(random.nextFloat() - 0.5f) * 0.5f, 0.42f + random.nextFloat() * 0.25f, 0.04f + random.nextFloat() * 0.035f);
					}
					if (random.nextFloat() < 0.35f) {
						second = new Rupture(random, PETALS, side, flank, end + away * (0.2f + random.nextFloat() * 0.2f), height - 0.1f + random.nextFloat() * 0.15f,
								0f, 0f, 0.055f + random.nextFloat() * 0.03f);
					} else {
						second = new Rupture(random, SEAM, side, flank, end + away * (0.12f + random.nextFloat() * 0.15f), height - 0.16f + random.nextFloat() * 0.2f,
								(random.nextBoolean() ? 1f : -1f) * (1.1f + random.nextFloat() * 0.4f), 0.26f + random.nextFloat() * 0.14f, 0.022f + random.nextFloat() * 0.012f);
					}
				} else if (zone < 6) {
					// A flank, of which the shell has the sill under the door and the pillar behind it: the sill's seam
					// parts, then the pillar splits
					first = new Rupture(random, SEAM, side, flank, (cuts[0] + cuts[1]) / 2f + (random.nextFloat() - 0.5f) * 0.8f, (0.33f + random.nextFloat() * 0.06f) * scale,
							(random.nextFloat() - 0.5f) * 0.12f, 0.4f + random.nextFloat() * 0.25f, 0.02f + random.nextFloat() * 0.012f);
					second = new Rupture(random, SPLIT, side, flank, cuts[1] - 0.12f - random.nextFloat() * 0.08f, (0.75f + random.nextFloat() * 0.15f) * scale,
							1.5708f + (random.nextFloat() - 0.5f) * 0.5f, 0.26f + random.nextFloat() * 0.1f, 0.02f + random.nextFloat() * 0.015f);
				} else {
					// The roof buckles and splits, then is punched through
					float middle = (roofBack + roofFront) / 2f;
					float span = Math.max(0.2f, roofFront - roofBack - 0.5f);
					first = new Rupture(random, random.nextFloat() < 0.3f ? WEDGE : SPLIT, 0, top - 0.24f, (random.nextFloat() - 0.5f) * 0.6f, middle + (random.nextFloat() - 0.5f) * span * 0.6f,
							random.nextFloat() * 6.2832f, 0.45f + random.nextFloat() * 0.3f, 0.04f + random.nextFloat() * 0.035f);
					second = new Rupture(random, PETALS, 0, top - 0.24f, (random.nextFloat() - 0.5f) * 0.9f, middle + (random.nextFloat() - 0.5f) * span,
							0f, 0f, 0.07f + random.nextFloat() * 0.045f);
				}
				all[zone * RUPTURES_PER_ZONE] = first;
				all[zone * RUPTURES_PER_ZONE + 1] = second;
			}
			return all;
		}

		private float a(float x, float z) {
			return this.side == 0 ? x : z;
		}

		private float b(float y, float z) {
			return this.side == 0 ? z : y;
		}

		@Override
		public float along(float x, float y, float z) {
			return (a(x, z) - this.centreA) * this.cos + (b(y, z) - this.centreB) * this.sin;
		}

		/** How far to one side of the opening's middle line a point lies; a split's middle line bows and wavers. */
		private float across(float x, float y, float z) {
			float d = -(a(x, z) - this.centreA) * this.sin + (b(y, z) - this.centreB) * this.cos;
			if (this.kind != SPLIT) {
				return d;
			}
			float s = along(x, y, z);
			return d + this.bow * s * s + 0.012f * (float) Math.sin(s * 23f + this.phase);
		}

		/** How finely the panel has to be cut up for the opening's shape to show. */
		float cell() {
			return this.kind == PETALS || this.kind == SEAM || this.fork != 0f ? 0.024f : 0.035f;
		}

		private float sector() {
			return 6.2832f / this.petals;
		}

		/** Which of the tongues round a punched hole a point belongs to, counted round from nowhere in particular. */
		private int petal(float s, float d) {
			return (int) Math.floor(((float) Math.atan2(d, s) + this.phase + 6.2832f) / sector());
		}

		/** How far round from the middle of its tongue a point is. */
		private float off(float s, float d) {
			return (float) Math.atan2(d, s) + this.phase + 6.2832f - (petal(s, d) + 0.5f) * sector();
		}

		/** How far from the middle of a punched hole the foot of a tongue is: no two the same. */
		private float foot(int petal) {
			return this.width * (0.7f + 0.5f * hash(Math.floorMod(petal, this.petals), this.salt + 9));
		}

		/** Positive inside the opening, for a point so far along it and across it. */
		private float field(float s, float d) {
			float t = 2f * s / this.length;
			switch (this.kind) {
				case WEDGE: {
					float open = this.width * 1.3f * (t + 1f) / 2f * (0.8f + 0.4f * noise(s * 9f, this.salt + 4));
					return Math.min(open - Math.abs(d), this.length / 2f - s);
				}
				case PETALS: {
					float r = (float) Math.sqrt(s * s + d * d);
					float phi = off(s, d);
					float hole = foot(petal(s, d)) / (float) Math.cos(phi) - r;
					// The cracks between the tongues run on past the hole
					float reach = this.width * 1.7f;
					float crack = 0.016f * (1f - r / reach) - r * (float) Math.sin(sector() / 2f - Math.abs(phi));
					return this.inner ? hole : Math.max(hole, crack);
				}
				case SEAM: {
					float open = this.width * (0.5f + 0.5f * Math.abs((float) Math.sin(3.1416f * s / PITCH + this.phase))) * smooth((1f - Math.abs(t)) * 5f);
					return open - Math.abs(d) - (Math.abs(t) > 1f ? 1f : 0f);
				}
				default: {
					float open = this.width * (1f - t * t) * (0.55f + 0.9f * noise(s * 9f, this.salt + 4));
					float split = open - Math.abs(d);
					float u = t * this.fork;
					if (u > 0.5f) {
						// Two cracks run on from the end, one further than the other
						float run = (u - 0.5f) * this.length / 2f;
						float thick = this.width * 0.5f * (1f - (u - 0.5f) / 0.75f);
						split = Math.max(split, Math.max(thick - Math.abs(d - 0.5f * run), thick * 0.8f - (u > 0.95f ? 1f : 0f) - Math.abs(d + 0.3f * run)));
					}
					return split;
				}
			}
		}

		/** Positive inside the opening. */
		float inside(float x, float y, float z) {
			return field(along(x, y, z), across(x, y, z)) + 0.005f * (hash(x, y, z, this.salt) * 2f - 1f);
		}

		/** Whether a face is of the panel that splits: on its flank or the roof, and looking outwards or inwards there. */
		boolean takes(float[] data, int q) {
			// Under the skin, only what lies close to it
			float limit = this.limit + (this.inner ? 0.08f : 0f);
			if (this.side == 0) {
				float y = (data[q + 1] + data[q + 6] + data[q + 11] + data[q + 16]) / 4f;
				return y > limit && Math.abs(data[q + 21]) > 0.45f && reaches(data, q);
			}
			float x = (data[q] + data[q + 5] + data[q + 10] + data[q + 15]) / 4f;
			return x * this.side > limit && Math.abs(data[q + 20]) > 0.45f && reaches(data, q);
		}

		/** Whether a face comes anywhere near the opening. */
		boolean reaches(float[] data, int q) {
			float sLo = Float.MAX_VALUE;
			float sHi = -Float.MAX_VALUE;
			float dLo = Float.MAX_VALUE;
			float dHi = -Float.MAX_VALUE;
			for (int v = 0; v < 4; v++) {
				float s = along(data[q + v * 5], data[q + v * 5 + 1], data[q + v * 5 + 2]);
				float d = across(data[q + v * 5], data[q + v * 5 + 1], data[q + v * 5 + 2]);
				sLo = Math.min(sLo, s);
				sHi = Math.max(sHi, s);
				dLo = Math.min(dLo, d);
				dHi = Math.max(dHi, d);
			}
			float margin = 0.02f;
			return sLo < this.reachAlong + margin && sHi > -this.reachAlong - margin && dLo < this.reachAcross + margin && dHi > -this.reachAcross - margin;
		}

		/** Which way, in the panel, the opening lies from a point on its edge. */
		void towards(float x, float y, float z, float[] into) {
			float s = along(x, y, z);
			float d = across(x, y, z);
			float step = 0.006f;
			float gs = field(s + step, d) - field(s - step, d);
			float gd = field(s, d + step) - field(s, d - step);
			float size = (float) Math.sqrt(gs * gs + gd * gd);
			if (size < 1.0e-6f) {
				gs = 0f;
				gd = d > 0f ? -1f : 1f;
				size = 1f;
			}
			float da = (gs * this.cos - gd * this.sin) / size;
			float db = (gs * this.sin + gd * this.cos) / size;
			if (this.side == 0) {
				into[0] = da;
				into[1] = 0f;
				into[2] = db;
			} else {
				into[0] = 0f;
				into[1] = db;
				into[2] = da;
			}
		}

		@Override
		public float weight(float x, float y, float z) {
			return this.kind == SEAM ? 0.2f : this.kind == PETALS ? 1f : 0.8f;
		}

		@Override
		public void inward(float x, float y, float z, float[] into) {
			into[0] = -this.side;
			into[1] = this.side == 0 ? -1f : 0f;
			into[2] = 0f;
		}

		@Override
		public float flare() {
			return this.flare;
		}

		@Override
		public float scale() {
			return this.kind == WEDGE ? 0.5f : 0.36f;
		}

		@Override
		public float bend(float chance) {
			// Stood up out of the panel, or it would only cover the opening again
			return this.kind == PETALS ? 1f + 0.8f * chance : 1.1f + 1.5f * chance;
		}

		@Override
		public float tongue(float x, float y, float z) {
			if (this.kind != PETALS) {
				return -1f;
			}
			// Each tongue is the triangle of sheet between two cracks, as long in the middle as the hole is deep
			float s = along(x, y, z);
			float d = across(x, y, z);
			float phi = off(s, d);
			float foot = foot(petal(s, d));
			if (Math.sqrt(s * s + d * d) > foot / Math.cos(phi) * 1.15f) {
				return 0.01f;
			}
			return Math.max(0.01f, 0.9f * foot * (1f - (float) (Math.tan(Math.abs(phi)) / Math.tan(sector() / 2f))));
		}

		@Override
		public int folds(float x, float y, float z) {
			return this.kind == WEDGE && !this.inner && along(x, y, z) > this.length / 2f - 0.03f ? 4 : 0;
		}

		@Override
		public int salt() {
			return this.salt;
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

	private static float hash(int i, int salt) {
		int h = i * 374761393 ^ salt * 668265263;
		h = (h ^ h >>> 13) * 1274126177;
		h ^= h >>> 16;
		return (h & 0xFFFF) / 65535f;
	}

	/** A number 0 to 1 that keeps its value over each whole step of {@code t} and jumps at the next. */
	private static float cell(float t, int salt) {
		return hash((int) Math.floor(t), salt);
	}

	/** A number 0 to 1 that wanders smoothly as {@code t} goes on. */
	private static float noise(float t, int salt) {
		int i = (int) Math.floor(t);
		float f = smooth(t - i);
		return hash(i, salt) * (1f - f) + hash(i + 1, salt) * f;
	}

	private static float smooth(float t) {
		t = Math.max(0f, Math.min(1f, t));
		return t * t * (3f - 2f * t);
	}

	/** Faces that belong to another part than the one being cut: the steel inside the skin's curls, and the wiring. */
	private static final class Extra {
		final float[] metalUv;
		float[] data = new float[QUAD * 64];
		byte[] sections = new byte[64];
		byte[] ruptures = new byte[64];
		int count;

		Extra(float[] metalUv) {
			this.metalUv = metalUv;
		}

		void add(float[] quad, int section, int rupture) {
			if (this.count == this.sections.length) {
				this.data = Arrays.copyOf(this.data, this.data.length * 2);
				this.sections = Arrays.copyOf(this.sections, this.count * 2);
				this.ruptures = Arrays.copyOf(this.ruptures, this.count * 2);
			}
			System.arraycopy(quad, 0, this.data, this.count * QUAD, QUAD);
			this.sections[this.count] = (byte) section;
			this.ruptures[this.count++] = (byte) rupture;
		}
	}

	private static final class Work {
		/** A torn edge is cut about this finely, however long the faces it crosses. */
		private static final float TOOTH = 0.05f;

		private float[] data;
		private byte[] sections;
		private byte[] ruptures;
		private int count;
		private final Extra extra;

		private float[] out;
		private byte[] of;
		private byte[] rup;
		private int n;
		/** After {@link #cut}: whether the first of its two faces lies on the positive side. */
		private boolean cutPositive;

		private final float[] g = new float[4];
		private final float[] into = new float[3];
		private final float[] toGap = new float[3];

		Work(float[] source, Extra extra) {
			this.data = source;
			this.count = source.length / QUAD;
			this.sections = new byte[this.count];
			this.ruptures = new byte[this.count];
			this.extra = extra;
		}

		Torn done() {
			return new Torn(Arrays.copyOf(this.data, this.count * QUAD), Arrays.copyOf(this.sections, this.count), Arrays.copyOf(this.ruptures, this.count));
		}

		void append(Extra more) {
			this.data = Arrays.copyOf(this.data, (this.count + more.count) * QUAD);
			this.sections = Arrays.copyOf(this.sections, this.count + more.count);
			this.ruptures = Arrays.copyOf(this.ruptures, this.count + more.count);
			System.arraycopy(more.data, 0, this.data, this.count * QUAD, more.count * QUAD);
			System.arraycopy(more.sections, 0, this.sections, this.count, more.count);
			System.arraycopy(more.ruptures, 0, this.ruptures, this.count, more.count);
			this.count += more.count;
		}

		private void begin() {
			this.out = new float[Math.max(1, this.count) * QUAD * 2];
			this.of = new byte[Math.max(1, this.count) * 2];
			this.rup = new byte[Math.max(1, this.count) * 2];
			this.n = 0;
		}

		private void end() {
			this.data = this.out;
			this.sections = this.of;
			this.ruptures = this.rup;
			this.count = this.n;
		}

		private void room(int quads) {
			if ((this.n + quads) * QUAD > this.out.length) {
				this.out = Arrays.copyOf(this.out, Math.max(this.out.length * 2, (this.n + quads) * QUAD));
				this.of = Arrays.copyOf(this.of, this.out.length / QUAD);
				this.rup = Arrays.copyOf(this.rup, this.out.length / QUAD);
			}
		}

		private void put(float[] from, int q, int section, int rupture) {
			room(1);
			System.arraycopy(from, q, this.out, this.n * QUAD, QUAD);
			this.of[this.n] = (byte) section;
			this.rup[this.n++] = (byte) rupture;
		}

		/**
		 * Parts what lies beyond a line from what is left of the cabin.
		 *
		 * @param sign      1 if beyond the line is what tears off, -1 if it is what lies short of it
		 * @param skin      the painted skin, whose curls are painted outside and bare inside
		 * @param level     if a number, faces are not cut but go whole by the height of their middle
		 * @param pillars   with {@code level}: faces out at the pillars are cut along the line all the same
		 */
		void rip(Rip rip, float sign, int section, boolean lips, boolean skin, float level, boolean pillars) {
			if (this.extra != null) {
				// The steel inside a curl rides on whatever the curl does
				for (int i = 0; i < this.extra.count; i++) {
					int q = i * QUAD;
					if ((this.extra.sections[i] & LIP) != 0 && (this.extra.sections[i] & 7) == 0 && sign * (rip.beyond(this.extra.data[q], this.extra.data[q + 1], this.extra.data[q + 2])
							+ rip.beyond(this.extra.data[q + 5], this.extra.data[q + 6], this.extra.data[q + 7])) > 0f) {
						this.extra.sections[i] |= (byte) section;
					}
				}
			}
			begin();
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
					put(this.data, q, was, 0);
					continue;
				}
				if (was != 0) {
					put(this.data, q, was, 0);
					continue;
				}
				if (!Float.isNaN(level)) {
					float x = (this.data[q] + this.data[q + 5] + this.data[q + 10] + this.data[q + 15]) / 4f;
					if (!pillars || Math.abs(x) <= PILLAR_X) {
						float y = (this.data[q + 1] + this.data[q + 6] + this.data[q + 11] + this.data[q + 16]) / 4f;
						put(this.data, q, y > level ? section : 0, 0);
						continue;
					}
				}
				int first = -1;
				int beyond = 0;
				for (int v = 0; v < 4; v++) {
					this.g[v] = sign * rip.beyond(this.data[q + v * 5], this.data[q + v * 5 + 1], this.data[q + v * 5 + 2]);
				}
				if (Math.abs(this.data[q + (rip.axis == 2 ? 22 : 21)]) > 0.85f) {
					// A face that lies in the plane of the tear is not combed into strips by it: a bulkhead goes whole
					put(this.data, q, this.g[0] + this.g[1] + this.g[2] + this.g[3] > 0f ? section : 0, 0);
					continue;
				}
				for (int v = 0; v < 4; v++) {
					boolean here = this.g[v] > 0f;
					beyond += here ? 1 : 0;
					// The corner that starts a pair lying on one side, the one before it being on the other
					if (here == this.g[(v + 1) % 4] > 0f && here != this.g[(v + 3) % 4] > 0f) {
						first = v;
					}
				}
				if (beyond != 2 || first < 0) {
					// Not crossed from edge to opposite edge: it goes whole with the side most of it is on
					put(this.data, q, this.g[0] + this.g[1] + this.g[2] + this.g[3] > 0f ? section : 0, 0);
					continue;
				}
				// a and b lie on one side, c and d on the other; the tear runs across from the edge b-c to the edge d-a.
				// The face is taken in strips along it, each torn at its own place.
				int a = q + first * 5;
				int b = q + (first + 1) % 4 * 5;
				int c = q + (first + 2) % 4 * 5;
				int d = q + (first + 3) % 4 * 5;
				float run = (float) Math.sqrt(square(this.data[b] - this.data[a]) + square(this.data[b + 1] - this.data[a + 1]) + square(this.data[b + 2] - this.data[a + 2]));
				int strips = Math.max(1, Math.min(14, Math.round(run / TOOTH)));
				System.arraycopy(this.data, q + 20, strip, 20, 3);
				for (int s = 0; s < strips; s++) {
					between(strip, 0, a, b, s, strips);
					between(strip, 5, a, b, s + 1, strips);
					between(strip, 10, d, c, s + 1, strips);
					between(strip, 15, d, c, s, strips);
					tear(strip, rip, sign, section, lips, skin);
				}
			}
			end();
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

		/**
		 * Cuts a face in two where a quantity, given at its corners, changes sign, if that is along a line from one
		 * edge to the opposite one: the two faces are added to the output, and their common edge is the third and
		 * fourth corner of the first.
		 */
		private boolean cut(float[] face, float[] at) {
			int first = -1;
			int positive = 0;
			for (int v = 0; v < 4; v++) {
				boolean here = at[v] > 0f;
				positive += here ? 1 : 0;
				if (here == at[(v + 1) % 4] > 0f && here != at[(v + 3) % 4] > 0f) {
					first = v;
				}
			}
			if (positive != 2 || first < 0) {
				return false;
			}
			int a = first * 5;
			int b = (first + 1) % 4 * 5;
			int c = (first + 2) % 4 * 5;
			int d = (first + 3) % 4 * 5;
			float ga = at[first];
			float gb = at[(first + 1) % 4];
			float gc = at[(first + 2) % 4];
			float gd = at[(first + 3) % 4];
			float tb = gb / (gb - gc);
			float td = gd / (gd - ga);
			if (!(tb > 0.03f && tb < 0.97f && td > 0.03f && td < 0.97f)) {
				// So near a corner that one of the two would be a sliver
				return false;
			}
			room(2);
			int one = this.n * QUAD;
			int two = one + QUAD;
			for (int k = 0; k < 5; k++) {
				float p = face[b + k] + (face[c + k] - face[b + k]) * tb;
				float r = face[d + k] + (face[a + k] - face[d + k]) * td;
				this.out[one + k] = face[a + k];
				this.out[one + 5 + k] = face[b + k];
				this.out[one + 10 + k] = p;
				this.out[one + 15 + k] = r;
				this.out[two + k] = r;
				this.out[two + 5 + k] = p;
				this.out[two + 10 + k] = face[c + k];
				this.out[two + 15 + k] = face[d + k];
			}
			System.arraycopy(face, 20, this.out, one + 20, 3);
			System.arraycopy(face, 20, this.out, two + 20, 3);
			this.rup[this.n] = 0;
			this.rup[this.n + 1] = 0;
			this.n += 2;
			this.cutPositive = ga > 0f;
			return true;
		}

		/** Tears one strip of a face at the place where the line crosses it. */
		private void tear(float[] strip, Rip rip, float sign, int section, boolean lips, boolean skin) {
			for (int v = 0; v < 4; v++) {
				this.g[v] = sign * rip.beyond(strip[v * 5], strip[v * 5 + 1], strip[v * 5 + 2]);
			}
			int at = this.n;
			if (!cut(strip, this.g)) {
				// The ragged line has stepped clear of this strip: a tooth, or the gap beside one
				put(strip, 0, this.g[0] + this.g[1] + this.g[2] + this.g[3] > 0f ? section : 0, 0);
				return;
			}
			int near = this.cutPositive ? section : 0;
			int far = section - near;
			this.of[at] = (byte) near;
			this.of[at + 1] = (byte) far;
			if (lips) {
				// Each side of the tear keeps its own curled edge; it shows once the other side has gone
				float gap = sign * (near != 0 ? -1f : 1f);
				int p = at * QUAD + 10;
				int r = at * QUAD + 15;
				float[] normal = {strip[20], strip[21], strip[22]};
				for (int side = 0; side < 2; side++) {
					float way = side == 0 ? gap : -gap;
					this.toGap[0] = 0f;
					this.toGap[1] = rip.axis == 2 ? 0f : way;
					this.toGap[2] = rip.axis == 2 ? way : 0f;
					lip(p, r, rip, normal, LIP | (side == 0 ? near : far) | section << 3, 0, skin);
				}
			}
		}

		/**
		 * Opens a split in a crushed panel: the faces it crosses are cut up small, those inside it are marked as
		 * swallowed by it, and the edge left round it is curled.
		 *
		 * @param number which rupture this is, from 1
		 */
		void rupture(Rupture rupture, int number, boolean skin) {
			begin();
			ArrayDeque<float[]> todo = new ArrayDeque<>();
			for (int i = 0; i < this.count; i++) {
				int q = i * QUAD;
				int section = this.sections[i];
				if ((section & LIP) != 0 || this.ruptures[i] != 0 || !rupture.takes(this.data, q)) {
					put(this.data, q, section, this.ruptures[i]);
					continue;
				}
				todo.push(Arrays.copyOfRange(this.data, q, q + QUAD));
				while (!todo.isEmpty()) {
					float[] face = todo.pop();
					if (!rupture.reaches(face, 0)) {
						put(face, 0, section, 0);
						continue;
					}
					float one = (distance(face, 0, 5) + distance(face, 15, 10)) / 2f;
					float other = (distance(face, 5, 10) + distance(face, 0, 15)) / 2f;
					if (Math.max(one, other) > rupture.cell()) {
						// Halved across its longer way
						float[] left = face.clone();
						float[] right = face.clone();
						int[] corners = one >= other ? new int[] {0, 5, 10, 15} : new int[] {5, 10, 15, 0};
						for (int k = 0; k < 5; k++) {
							float m1 = (face[corners[0] + k] + face[corners[1] + k]) / 2f;
							float m2 = (face[corners[3] + k] + face[corners[2] + k]) / 2f;
							left[corners[1] + k] = m1;
							left[corners[2] + k] = m2;
							right[corners[0] + k] = m1;
							right[corners[3] + k] = m2;
						}
						todo.push(left);
						todo.push(right);
						continue;
					}
					int inside = 0;
					for (int v = 0; v < 4; v++) {
						this.g[v] = rupture.inside(face[v * 5], face[v * 5 + 1], face[v * 5 + 2]);
						inside += this.g[v] > 0f ? 1 : 0;
					}
					int at = this.n;
					if (inside == 4 || inside == 0 || !cut(face, this.g)) {
						put(face, 0, section, this.g[0] + this.g[1] + this.g[2] + this.g[3] > 0f || inside == 4 ? number : 0);
						continue;
					}
					this.of[at] = (byte) section;
					this.of[at + 1] = (byte) section;
					this.rup[at] = (byte) (this.cutPositive ? number : 0);
					this.rup[at + 1] = (byte) (this.cutPositive ? 0 : number);
					// The edge that is left curls back from the opening
					int p = at * QUAD + 10;
					int r = at * QUAD + 15;
					rupture.towards(this.out[p], this.out[p + 1], this.out[p + 2], this.toGap);
					lip(p, r, rupture, new float[] {face[20], face[21], face[22]}, section, number | RUPTURE_LIP, skin);
				}
			}
			end();
		}

		private static float distance(float[] face, int a, int b) {
			return distance(face, a, face, b);
		}

		private static float distance(float[] one, int a, float[] other, int b) {
			return (float) Math.sqrt(square(one[a] - other[b]) + square(one[a + 1] - other[b + 1]) + square(one[a + 2] - other[b + 2]));
		}

		/**
		 * The metal along a torn edge between two points of the output. Where a seam let go it is a short flange
		 * turned in; where sheet tore, a tongue that curls round in two bends, into the car or out of it, by amounts
		 * that change along the tear as they would with the blow that made it.
		 *
		 * {@link #toGap} must hold which way the opening lies from the edge.
		 */
		private void lip(int p, int r, Edge edge, float[] normal, int section, int rupture, boolean skin) {
			lip(Arrays.copyOfRange(this.out, p, p + 5), Arrays.copyOfRange(this.out, r, r + 5), edge, normal, section, rupture, skin);
		}

		private void lip(float[] from, float[] to, Edge edge, float[] normal, int section, int rupture, boolean skin) {
			if (distance(from, 0, to, 0) > 0.075f) {
				// A long edge curls piece by piece, not as one flat flap
				float[] middle = new float[5];
				for (int k = 0; k < 5; k++) {
					middle[k] = (from[k] + to[k]) / 2f;
				}
				lip(from, middle, edge, normal, section, rupture, skin);
				lip(middle, to, edge, normal, section, rupture, skin);
				return;
			}
			float[] gap = this.toGap.clone();
			int folds = Math.max(edge.folds(from[0], from[1], from[2]), edge.folds(to[0], to[1], to[2]));
			if (folds > 0) {
				// Pushed along ahead of what tore it, the sheet stands up in pleats, one side showing and then the other
				edge.inward(from[0], from[1], from[2], this.into);
				float[] a = from;
				float[] b = to;
				for (int k = 1; k <= folds; k++) {
					float[] nextA = pleat(from, gap, k, edge.salt());
					float[] nextB = pleat(to, gap, k, edge.salt());
					flap(a, b, nextA, nextB, normal, gap, section, rupture, skin);
					a = nextA;
					b = nextB;
				}
				return;
			}
			float[] curlFrom = curl(from, edge);
			float[] curlTo = curl(to, edge);
			if (curlFrom[6] + curlTo[6] == 0f) {
				flap(from, to, moved(from, curlFrom, 3), moved(to, curlTo, 3), normal, gap, section, rupture, skin);
				return;
			}
			float[] midFrom = moved(from, curlFrom, 0);
			float[] midTo = moved(to, curlTo, 0);
			flap(from, to, midFrom, midTo, normal, gap, section, rupture, skin);
			flap(midFrom, midTo, moved(from, curlFrom, 3), moved(to, curlTo, 3), normal, gap, section, rupture, skin);
		}

		/** Where the {@code k}th fold of a pleated edge lies over a point of it; {@link #into} must be set. */
		private float[] pleat(float[] point, float[] gap, int k, int salt) {
			float out = k * (0.012f + 0.008f * hash(point[0], point[1], point[2], salt + 31));
			float over = k % 2 == 1 ? 0.03f + 0.035f * hash(point[0], point[1], point[2], salt + 32 + k) : 0.006f * k;
			return new float[] {point[0] - this.into[0] * out + gap[0] * over, point[1] - this.into[1] * out + gap[1] * over,
					point[2] - this.into[2] * out + gap[2] * over, point[3], point[4]};
		}

		private static float[] moved(float[] point, float[] by, int at) {
			return new float[] {point[0] + by[at], point[1] + by[at + 1], point[2] + by[at + 2], point[3], point[4]};
		}

		/** Where a point of a torn edge is bent to: half way round the curl, and all the way; and whether it curls at all. */
		private float[] curl(float[] point, Edge edge) {
			float x = point[0];
			float y = point[1];
			float z = point[2];
			float u = edge.along(x, y, z);
			float weight = edge.weight(x, y, z);
			int salt = edge.salt();
			float each = hash(x, y, z, salt + 17);
			float flange = 0.02f + 0.015f * each;
			float tongue = (0.05f + 0.11f * noise(u * 6f, salt + 21)) * (0.6f + 0.4f * each) * edge.scale();
			float laid = edge.tongue(x, y, z);
			float length = laid >= 0f ? laid : flange + (tongue - flange) * weight;
			float angle = 1.5f + (edge.bend(noise(u * 4f, salt + 22)) - 1.5f) * weight;
			float way = noise(u * 1.1f, salt + 23) > edge.flare() ? -1f : 1f;
			edge.inward(x, y, z, this.into);
			float[] bent = new float[7];
			float c1 = (float) Math.cos(angle * 0.5f);
			float s1 = (float) Math.sin(angle * 0.5f) * way;
			float c2 = (float) Math.cos(angle * 1.2f);
			float s2 = (float) Math.sin(angle * 1.2f) * way;
			for (int k = 0; k < 3; k++) {
				bent[k] = length * 0.5f * (this.toGap[k] * c1 + this.into[k] * s1);
				bent[3 + k] = bent[k] + length * 0.5f * (this.toGap[k] * c2 + this.into[k] * s2);
			}
			bent[6] = weight > 0.3f ? 1f : 0f;
			return bent;
		}

		/**
		 * One face of a curl, from an edge to where it is bent to. Skin is painted on the side that was outside before
		 * it was bent, and bare steel on the other.
		 */
		private void flap(float[] p, float[] r, float[] p2, float[] r2, float[] normal, float[] gap, int section, int rupture, boolean skin) {
			float ex = r[0] - p[0];
			float ey = r[1] - p[1];
			float ez = r[2] - p[2];
			float bx = p2[0] - p[0];
			float by = p2[1] - p[1];
			float bz = p2[2] - p[2];
			float nx = ey * bz - ez * by;
			float ny = ez * bx - ex * bz;
			float nz = ex * by - ey * bx;
			float length = (float) Math.sqrt(nx * nx + ny * ny + nz * nz);
			if (length < 1.0e-7f) {
				return;
			}
			nx /= length;
			ny /= length;
			nz /= length;
			float[][] round = {p, r, r2, p2};
			if (!skin) {
				face(round, false, nx, ny, nz, section, rupture);
				return;
			}
			// Bent through an angle about the edge, the outside of the sheet turns from the face's normal towards
			// the way back from the gap
			float along = bx * gap[0] + by * gap[1] + bz * gap[2];
			float up = bx * normal[0] + by * normal[1] + bz * normal[2];
			float painted = nx * (normal[0] * along - gap[0] * up) + ny * (normal[1] * along - gap[1] * up) + nz * (normal[2] * along - gap[2] * up);
			boolean turned = painted < 0f;
			float turn = turned ? -1f : 1f;
			face(round, turned, nx * turn, ny * turn, nz * turn, section, rupture);
			if (this.extra == null || this.extra.metalUv == null) {
				face(round, !turned, -nx * turn, -ny * turn, -nz * turn, section, rupture);
				return;
			}
			// The steel lies a hair inside the paint, so that each shows from its own side
			float[] steel = new float[QUAD];
			for (int v = 0; v < 4; v++) {
				float[] corner = round[turned ? v : 3 - v];
				steel[v * 5] = corner[0] - nx * turn * 0.003f;
				steel[v * 5 + 1] = corner[1] - ny * turn * 0.003f;
				steel[v * 5 + 2] = corner[2] - nz * turn * 0.003f;
				steel[v * 5 + 3] = this.extra.metalUv[0];
				steel[v * 5 + 4] = this.extra.metalUv[1];
			}
			steel[20] = -nx * turn;
			steel[21] = -ny * turn;
			steel[22] = -nz * turn;
			this.extra.add(steel, section, rupture);
		}

		private void face(float[][] round, boolean reversed, float nx, float ny, float nz, int section, int rupture) {
			room(1);
			int q = this.n * QUAD;
			for (int v = 0; v < 4; v++) {
				System.arraycopy(round[reversed ? 3 - v : v], 0, this.out, q + v * 5, 5);
			}
			this.out[q + 20] = nx;
			this.out[q + 21] = ny;
			this.out[q + 22] = nz;
			this.of[this.n] = (byte) section;
			this.rup[this.n++] = (byte) rupture;
		}
	}
}
