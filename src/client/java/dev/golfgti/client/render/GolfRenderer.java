package dev.golfgti.client.render;

import dev.golfgti.GolfGti;
import dev.golfgti.client.GearLever;
import net.minecraft.client.render.LightmapTextureManager;
import dev.golfgti.entity.GolfEntity;
import dev.golfgti.tuning.Tuning;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.WeakHashMap;
import net.minecraft.client.render.LightmapTextureManager;
import net.minecraft.client.render.OverlayTexture;
import net.minecraft.client.render.RenderLayer;
import net.minecraft.client.render.VertexConsumer;
import net.minecraft.client.render.VertexConsumerProvider;
import net.minecraft.client.render.WorldRenderer;
import net.minecraft.client.render.entity.EntityRenderer;
import net.minecraft.client.render.entity.EntityRendererFactory;
import net.minecraft.client.util.math.MatrixStack;
import net.minecraft.client.world.ClientWorld;
import net.minecraft.util.Identifier;
import net.minecraft.util.math.MathHelper;
import net.minecraft.util.math.RotationAxis;
import org.joml.Quaternionf;

public class GolfRenderer extends EntityRenderer<GolfEntity> {
	private static final Identifier CRACKS = GolfGti.id("textures/entity/cracks.png");
	private static final Identifier DIRT = GolfGti.id("textures/entity/dirt.png");
	private static final Identifier SCRATCHES = GolfGti.id("textures/entity/scratches.png");
	private static final Identifier WHITE = Identifier.ofVanilla("textures/misc/white.png");
	private static final Identifier FLAKE = GolfGti.id("textures/entity/customs_flake.png");
	private static final Identifier CHROME = GolfGti.id("textures/entity/customs_chrome.png");
	private static final Identifier GLOW = GolfGti.id("textures/entity/customs_glow.png");
	private static final Identifier[] LIVERIES = {null, GolfGti.id("textures/entity/livery_1.png"), GolfGti.id("textures/entity/livery_2.png"),
			GolfGti.id("textures/entity/livery_3.png"), GolfGti.id("textures/entity/livery_4.png"), GolfGti.id("textures/entity/livery_5.png")};
	private static final int[] LIVERY_KINDS = {0, CarMesh.OVER_STRIPES, CarMesh.OVER_STRIPES, CarMesh.OVER_SIDE, CarMesh.OVER_SIDE, CarMesh.OVER_ROOF};
	private static final int FULL_BRIGHT = LightmapTextureManager.MAX_LIGHT_COORDINATE;
	private static final int NO_OVERLAY = OverlayTexture.DEFAULT_UV;

	/** Dial sweeps matching the cluster art: rev counter 0-7000 rpm, speedometer 0-220 km/h, fuel gauge E-F. */
	private static final float DIAL_START = -135f;
	private static final float DIAL_SWEEP = 270f;
	private static final float RPM_MAX = 7000f;
	private static final float KMH_MAX = 220f;
	private static final float FUEL_START = -60f;
	private static final float FUEL_SWEEP = 120f;
	/** Handbrake lever rests at 12 degrees and rises another 26 when applied. */
	private static final float HANDBRAKE_REST = 12f;
	private static final float HANDBRAKE_TRAVEL = 26f;
	private static final float THROTTLE_PEDAL_TRAVEL = 14f;
	private static final float WINDOW_DROP = 0.56f;
	private static final float BRAKE_PEDAL_TRAVEL = 10f;

	/**
	 * Gear lever positions in the 020 five-speed H pattern: column (+1 = driver's side, the 1-2 column) and row
	 * (+1 = forward row 1-3-5, -1 = back row 2-4). Reverse lies beyond first, towards the driver and forward.
	 * Neutral rests in the middle of the gate between 3 and 4.
	 */
	private static final int[][] GEAR_CELLS = {
			{2, 1},     // reverse, beyond first: left and forward
			{0, 0},     // neutral
			{1, 1},     // first
			{1, -1},    // second
			{0, 1},     // third
			{0, -1},    // fourth
			{-1, 1},    // fifth
	};

	/** Smoothed cockpit animation state, one per car; lives only on the render thread. */
	private static final class Cabin {
		float time = Float.NaN;
		float kmh;
		float rpm;
		float fuel;
		float leverX;
		float leverZ;
		float handbrake;
		float throttle;
		float brake;
		float windowL;
		float windowR;
		float tool;
		/** Dozer blade tilt, -1 to 1. */
		float bladeTilt;
		float door;
		float pods;
		final WindscreenRain.State rain = new WindscreenRain.State();
	}

	private final Map<GolfEntity, Cabin> cabins = new WeakHashMap<>();

	private final CrashDeform deform = new CrashDeform();
	private boolean frontBumperLost;
	private float wheelScale = 1f;
	/** Parts the customs workshop has bolted to the shell this frame, and what each hangs on. */
	private final List<String> fitted = new ArrayList<>();
	private final List<MatrixStack.Entry> fittedAt = new ArrayList<>();
	/** Where pop-up headlamps are this frame, or null if the car has none. */
	private MatrixStack.Entry pods;
	private MatrixStack.Entry toolAt;

	/** Panels that a crash can tear off, and the entity flags that say so. */
	static final String[] PANELS = {"bonnet", "bumper_front", "bumper_rear", "door_l", "door_r", "hatch", "door_rl", "door_rr"};
	private static final int[] PANEL_BITS = {GolfEntity.P_BONNET, GolfEntity.P_BUMPER_F, GolfEntity.P_BUMPER_R, GolfEntity.P_DOOR_L, GolfEntity.P_DOOR_R, GolfEntity.P_HATCH, GolfEntity.P_DOOR_RL, GolfEntity.P_DOOR_RR};
	/** Colour of burnt paint. */
	static final float SOOT = 0.09f;

	public GolfRenderer(EntityRendererFactory.Context context) {
		super(context);
		this.shadowRadius = 1.5f;
	}

	@Override
	public Identifier getTexture(GolfEntity entity) {
		CarMesh.select(entity);
		return CarMesh.texture();
	}

	/** The matrix for a part that has swung about a point on the body. */
	private static MatrixStack.Entry hinged(MatrixStack matrices, float[] pivot, float dx, float dy, float dz, Quaternionf rotation) {
		matrices.push();
		matrices.translate(pivot[0] + dx, pivot[1] + dy, pivot[2] + dz);
		matrices.multiply(rotation);
		matrices.translate(-pivot[0] - dx, -pivot[1] - dy, -pivot[2] - dz);
		MatrixStack.Entry entry = matrices.peek().copy();
		matrices.pop();
		return entry;
	}

	/**
	 * Moves from the car's interpolated position into the frame of its body shell: turned, rolled over, pitched and
	 * leaning on its springs. Returns how far the body has risen on them.
	 */
	public static float applyBodyFrame(GolfEntity car, float tickDelta, MatrixStack matrices) {
		double lift = Double.isNaN(car.visualY) ? 0 : MathHelper.lerp(tickDelta, car.prevVisualY, car.visualY) - MathHelper.lerp(tickDelta, car.prevY, car.getY());
		matrices.translate(0, lift, 0);
		matrices.multiply(RotationAxis.POSITIVE_Y.rotationDegrees(-MathHelper.lerpAngleDegrees(tickDelta, car.prevYaw, car.getYaw())));
		float roll = MathHelper.lerpAngleDegrees(tickDelta, car.prevRoll, car.getRoll());
		float tumble = MathHelper.lerpAngleDegrees(tickDelta, car.prevTumblePitch, car.getTumblePitch());
		if (roll != 0f || tumble != 0f) {
			// Rolled over, the car turns about its middle
			matrices.translate(0, car.spec.rollPivot + car.rollRise(roll, tumble), 0);
			matrices.multiply(RotationAxis.POSITIVE_X.rotationDegrees(-tumble));
			matrices.multiply(RotationAxis.POSITIVE_Z.rotationDegrees(roll));
			matrices.translate(0, -car.spec.rollPivot, 0);
		}
		// A corner sags onto its flat tyre, or right down onto the brake disc if the wheel is gone
		float sagRoll = 0f;
		float sagPitch = 0f;
		for (int i = 0; i < 4; i++) {
			float sag = car.isWheelLost(i) ? 1f : car.isTyreFlat(i) ? 0.4f : 0f;
			sagRoll += (i % 2 == 0 ? -2.5f : 2.5f) * sag;
			sagPitch += (i < 2 ? -1.5f : 1.5f) * sag;
		}
		float pitch = MathHelper.lerp(tickDelta, car.prevTerrainPitch, car.terrainPitch) + MathHelper.lerp(tickDelta, car.prevBodyPitch, car.bodyPitch) + sagPitch;
		float lean = MathHelper.lerp(tickDelta, car.prevTerrainRoll, car.terrainRoll) + MathHelper.lerp(tickDelta, car.prevBodyRoll, car.bodyRoll) + sagRoll;
		float heave = MathHelper.lerp(tickDelta, car.prevHeave, car.heave);
		matrices.multiply(RotationAxis.POSITIVE_X.rotationDegrees(-pitch));
		matrices.multiply(RotationAxis.POSITIVE_Z.rotationDegrees(lean));
		matrices.translate(0, heave, 0);
		return heave;
	}

	@Override
	public void render(GolfEntity car, float yaw, float tickDelta, MatrixStack matrices, VertexConsumerProvider vertexConsumers, int light) {
		CarMesh.select(car);
		CarMesh.setTear(car.getUuid().hashCode());
		TowRope.draw(car, tickDelta, matrices, vertexConsumers, light);
		Identifier texture = CarMesh.texture();
		matrices.push();
		float heave = applyBodyFrame(car, tickDelta, matrices);
		// Lowered springs let the shell down over the wheels
		long mods = car.getMods();
		float drop = Tuning.rideDrop(car.spec, mods);
		matrices.translate(0f, -drop, 0f);
		boolean burnt = car.getChar() > 0.5f;
		MatrixStack.Entry body = matrices.peek();

		// Everything fixed to the shell is bent by crash damage; wheels and controls keep their shape
		CrashDeform crash = this.deform.set(car) ? this.deform : null;
		CarMesh.setDeform(crash);
		// Sections that have been torn off the shell are left out of everything fixed to it
		int torn = (car.isBroken(GolfEntity.P_FRONT_CLIP) ? CarMesh.SECTION_FRONT : 0) | (car.isBroken(GolfEntity.P_REAR_CLIP) ? CarMesh.SECTION_REAR : 0)
				| (car.isBroken(GolfEntity.P_ROOF) ? CarMesh.SECTION_ROOF : 0);
		CarMesh.setCut(torn);
		CarMesh.setRuptures(CarMesh.ruptures(car.getZoneDamage(GolfEntity.Z_FRONT_L), car.getZoneDamage(GolfEntity.Z_FRONT_R), car.getZoneDamage(GolfEntity.Z_REAR_L),
				car.getZoneDamage(GolfEntity.Z_REAR_R), car.getZoneDamage(GolfEntity.Z_SIDE_L), car.getZoneDamage(GolfEntity.Z_SIDE_R), car.getZoneDamage(GolfEntity.Z_ROOF)));

		// Panels are fixed, hanging loose on their hinges, or gone
		boolean[] attached = new boolean[PANELS.length];
		MatrixStack.Entry[] at = new MatrixStack.Entry[PANELS.length];
		for (int i = 0; i < PANELS.length; i++) {
			attached[i] = !car.isBroken(PANEL_BITS[i]);
			at[i] = body;
		}
		float[] flap = new float[6];
		for (int i = 0; i < 6; i++) {
			flap[i] = MathHelper.lerp(tickDelta, car.prevFlap[i], car.flap[i]);
		}
		if (flap[0] > 0f) {
			at[0] = hinged(matrices, CarMesh.anchor("bonnet_hinge"), 0, 0, 0, RotationAxis.POSITIVE_X.rotationDegrees(-flap[0]));
		}
		if (flap[1] > 0f) {
			at[3] = hinged(matrices, CarMesh.anchor("door_l_hinge"), 0, 0, 0, RotationAxis.POSITIVE_Y.rotationDegrees(-flap[1]));
		}
		if (flap[2] > 0f) {
			at[4] = hinged(matrices, CarMesh.anchor("door_r_hinge"), 0, 0, 0, RotationAxis.POSITIVE_Y.rotationDegrees(flap[2]));
		}
		if (flap[3] > 0f) {
			at[5] = hinged(matrices, CarMesh.anchor("hatch_hinge"), 0, 0, 0, RotationAxis.POSITIVE_X.rotationDegrees(flap[3]));
		}
		if (flap[4] > 0f) {
			at[6] = hinged(matrices, CarMesh.anchor("door_rl_hinge"), 0, 0, 0, RotationAxis.POSITIVE_Y.rotationDegrees(-flap[4]));
		}
		if (flap[5] > 0f) {
			at[7] = hinged(matrices, CarMesh.anchor("door_rr_hinge"), 0, 0, 0, RotationAxis.POSITIVE_Y.rotationDegrees(flap[5]));
		}
		// The mirrors stay on the body when a bus's door swings open
		MatrixStack.Entry mirrorAtL = at[3];
		MatrixStack.Entry mirrorAtR = at[4];
		// A bumper that has lost one mounting hangs from the other and drags its far end along the road
		if (car.isLoose(GolfEntity.L_BUMPER_F)) {
			at[1] = hinged(matrices, CarMesh.anchor("bumper_front_center"), 0.85f, 0.05f, -0.1f, new Quaternionf().rotateZ(0.2f).rotateY(0.1f));
		}
		if (car.isLoose(GolfEntity.L_BUMPER_R)) {
			at[2] = hinged(matrices, CarMesh.anchor("bumper_rear_center"), -0.85f, 0.05f, 0.1f, new Quaternionf().rotateZ(-0.2f).rotateY(0.1f));
		}

		// What the customs workshop has fitted takes the place of the standard bumpers, or goes on beside the rest
		boolean frontGone = car.isBroken(GolfEntity.P_FRONT_CLIP);
		boolean rearGone = car.isBroken(GolfEntity.P_REAR_CLIP);
		int frontBumper = attached[1] && !frontGone ? Tuning.Slot.FRONT_BUMPER.of(mods) : 0;
		int rearBumper = attached[2] && !rearGone ? Tuning.Slot.REAR_BUMPER.of(mods) : 0;
		boolean[] stock = attached.clone();
		stock[1] &= frontBumper == 0 || CarMesh.customsAdditive();
		stock[2] &= rearBumper == 0 || CarMesh.customsAdditive();
		this.fitted.clear();
		this.fittedAt.clear();
		if (mods != 0L) {
			fit("mod_bumper_front_", frontBumper, at[1]);
			fit("mod_bumper_rear_", rearBumper, at[2]);
			fit("mod_skirts_", Tuning.Slot.SKIRTS.of(mods), body);
			if (CarMesh.customsBed()) {
				fit("mod_spoiler_", rearGone ? 0 : Tuning.Slot.SPOILER.of(mods), body);
			} else {
				fit("mod_spoiler_", attached[5] && !rearGone ? Tuning.Slot.SPOILER.of(mods) : 0, at[5]);
			}
			if (CarMesh.customsRoof()) {
				fit("mod_bonnet_", Tuning.Slot.BONNET.of(mods), body);
			} else {
				fit("mod_bonnet_", attached[0] && !frontGone ? Tuning.Slot.BONNET.of(mods) : 0, at[0]);
			}
		}

		// A dozer blade or tipper body moves about its pivot, and is too stout to bend
		Cabin cabin = this.cabins.computeIfAbsent(car, key -> new Cabin());
		advance(cabin, car, tickDelta);
		if (car.spec.passengerDoors && cabin.door > 0.001f && attached[4] && CarMesh.hasAnchor("door_r_hinge")) {
			// The door swings out from its front edge; flap[2] is the loose door's angle, which takes over if it is hanging
			at[4] = hinged(matrices, CarMesh.anchor("door_r_hinge"), 0, 0, 0, RotationAxis.POSITIVE_Y.rotationDegrees(Math.max(flap[2], 85f * smoothDoor(cabin.door))));
		}
		MatrixStack.Entry tool = null;
		if (CarMesh.has("tool")) {
			float raised = MathHelper.lerp(cabin.tool, CarMesh.anchor("tool_rest")[0], CarMesh.anchor("tool_active")[0]);
			tool = hinged(matrices, CarMesh.anchor("tool_pivot"), 0, 0, 0, RotationAxis.POSITIVE_X.rotationDegrees(-raised).rotateZ(cabin.bladeTilt * 0.09f));
		}
		this.toolAt = tool;
		// A lorry's livery is a part of its own on the box or the tipper body; a blade's fittings move with the blade
		int partLivery = Tuning.Slot.LIVERY.of(mods);
		if (partLivery != 0 && CarMesh.has("mod_livery_" + partLivery)) {
			fit("mod_livery_", partLivery, tool != null && CarMesh.customsToolLivery() ? tool : body);
		}
		if (tool != null && CarMesh.customsToolFront()) {
			for (int i = 0; i < this.fitted.size(); i++) {
				if (this.fitted.get(i).startsWith("mod_bumper_front_")) {
					this.fittedAt.set(i, tool);
				}
			}
		}

		// Pop-up headlamps are in the nose, and go with it
		this.pods = CarMesh.has("pod") && !car.isBroken(GolfEntity.P_FRONT_CLIP) ? hinged(matrices, CarMesh.anchor("pod_hinge"), 0, 0, 0,
				RotationAxis.POSITIVE_X.rotationDegrees(-CarMesh.anchor("pod_angle")[0] * cabin.pods)) : null;

		// Fire blackens the paint and dulls everything else
		float charred = car.getChar();
		float dull = 1f - 0.82f * charred;
		int color = car.getColor();
		float red = MathHelper.lerp(charred, (color >> 16 & 255) / 255f, SOOT);
		float green = MathHelper.lerp(charred, (color >> 8 & 255) / 255f, SOOT);
		float blue = MathHelper.lerp(charred, (color & 255) / 255f, SOOT);

		// Bodywork: tinted paint first, then the trim drawn over the very same faces
		VertexConsumer paint = vertexConsumers.getBuffer(RenderLayer.getEntityCutout(CarMesh.paint()));
		CarMesh.draw("body_paint", body, paint, light, NO_OVERLAY, red, green, blue, 1f);
		for (int i = 0; i < PANELS.length; i++) {
			if (stock[i]) {
				CarMesh.draw(PANELS[i] + "_paint", at[i], paint, light, NO_OVERLAY, red, green, blue, 1f);
			}
		}
		// Mirror housings in the body colour (the fleet's cars); they go with their doors
		boolean mirrorLeft = attached[3] && !car.isLoose(GolfEntity.L_MIRROR_L);
		boolean mirrorRight = attached[4] && !car.isLoose(GolfEntity.L_MIRROR_R);
		if (mirrorLeft) {
			CarMesh.draw("mirror_l_paint", mirrorAtL, paint, light, NO_OVERLAY, red, green, blue, 1f);
		}
		if (mirrorRight) {
			CarMesh.draw("mirror_r_paint", mirrorAtR, paint, light, NO_OVERLAY, red, green, blue, 1f);
		}
		drawTool("tool_paint", tool, crash, paint, light, red, green, blue);
		if (this.pods != null) {
			CarMesh.draw("pod_paint", this.pods, paint, light, NO_OVERLAY, red, green, blue, 1f);
		}
		if (!this.fitted.isEmpty()) {
			VertexConsumer fittedPaint = vertexConsumers.getBuffer(RenderLayer.getEntityCutoutNoCull(CarMesh.CUSTOMS_PAINT));
			for (int i = 0; i < this.fitted.size(); i++) {
				CrashDeform bent = unbend(this.fittedAt.get(i));
				CarMesh.draw(this.fitted.get(i) + "_paint", this.fittedAt.get(i), fittedPaint, light, NO_OVERLAY, red, green, blue, 1f);
				CarMesh.setDeform(bent);
			}
		}
		VertexConsumer trim = vertexConsumers.getBuffer(RenderLayer.getEntityCutout(texture));
		CarMesh.draw("body_paint", body, trim, light, NO_OVERLAY, dull, dull, dull, 1f);
		for (int i = 0; i < PANELS.length; i++) {
			if (stock[i]) {
				CarMesh.draw(PANELS[i] + "_paint", at[i], trim, light, NO_OVERLAY, dull, dull, dull, 1f);
			}
		}

		if (mirrorLeft) {
			CarMesh.draw("mirror_l_paint", mirrorAtL, trim, light, NO_OVERLAY, dull, dull, dull, 1f);
		}
		if (mirrorRight) {
			CarMesh.draw("mirror_r_paint", mirrorAtR, trim, light, NO_OVERLAY, dull, dull, dull, 1f);
		}
		drawTool("tool_paint", tool, crash, trim, light, dull, dull, dull);
		if (this.pods != null) {
			CarMesh.draw("pod_paint", this.pods, trim, light, NO_OVERLAY, dull, dull, dull, 1f);
		}

		if (mods != 0L && charred < 0.3f) {
			drawPaintwork(mods, body, at, stock, vertexConsumers, light, red, green, blue);
		}

		// Scraped paint and road dirt lie on top of the same faces again
		float scrapedRoof = car.getScrape(GolfEntity.SCRAPE_ROOF);
		float scrapedLeft = car.getScrape(GolfEntity.SCRAPE_LEFT);
		float scrapedRight = car.getScrape(GolfEntity.SCRAPE_RIGHT);
		if (Math.max(scrapedRoof, Math.max(scrapedLeft, scrapedRight)) > 0.02f) {
			VertexConsumer scratches = vertexConsumers.getBuffer(RenderLayer.getEntityTranslucentCull(SCRATCHES));
			CarMesh.drawGrime("body_paint", body, scratches, light, NO_OVERLAY, CarMesh.GRIME_SCRAPES, scrapedRoof, scrapedLeft, scrapedRight);
			for (int i = 0; i < PANELS.length; i++) {
				if (stock[i]) {
					CarMesh.drawGrime(PANELS[i] + "_paint", at[i], scratches, light, NO_OVERLAY, CarMesh.GRIME_SCRAPES, scrapedRoof, scrapedLeft, scrapedRight);
				}
			}
		}
		float dirt = car.getDirt() * (1f - charred);
		if (dirt > 0.02f) {
			VertexConsumer mud = vertexConsumers.getBuffer(RenderLayer.getEntityTranslucentCull(DIRT));
			CarMesh.drawGrime("body_paint", body, mud, light, NO_OVERLAY, CarMesh.GRIME_DIRT, dirt, 0f, 0f);
			for (int i = 0; i < PANELS.length; i++) {
				if (stock[i]) {
					CarMesh.drawGrime(PANELS[i] + "_paint", at[i], mud, light, NO_OVERLAY, CarMesh.GRIME_DIRT, dirt, 0f, 0f);
				}
			}
		}

		VertexConsumer solid = vertexConsumers.getBuffer(RenderLayer.getEntityCutoutNoCull(texture));
		CarMesh.draw("body", body, solid, light, NO_OVERLAY, dull, dull, dull, 1f);
		for (int i = 0; i < PANELS.length; i++) {
			if (stock[i]) {
				CarMesh.draw(PANELS[i], at[i], solid, light, NO_OVERLAY, dull, dull, dull, 1f);
			}
		}
		drawTool("tool", tool, crash, solid, light, dull, dull, dull);
		LoadHeap.draw(car, tool, vertexConsumers, light);
		if (this.pods != null) {
			CarMesh.draw("pod", this.pods, solid, light, NO_OVERLAY, dull, dull, dull, 1f);
		}
		if (mirrorLeft) {
			CarMesh.draw("mirror_l", mirrorAtL, solid, light, NO_OVERLAY, dull, dull, dull, 1f);
		}
		if (mirrorRight) {
			CarMesh.draw("mirror_r", mirrorAtR, solid, light, NO_OVERLAY, dull, dull, dull, 1f);
		}
		int exhaust = rearGone ? 0 : Tuning.Slot.EXHAUST.of(mods);
		MatrixStack.Entry pipe = null;
		if (!car.isLoose(GolfEntity.L_EXHAUST_LOST)) {
			// Hanging, the silencer pivots down from its front mounting until the tailpipe is on the road
			pipe = car.isLoose(GolfEntity.L_EXHAUST_HANGING)
					? hinged(matrices, CarMesh.anchor("exhaust_mount"), 0, 0, 0, RotationAxis.POSITIVE_X.rotationDegrees(-13f)) : body;
			if (exhaust == 0) {
				CarMesh.draw("exhaust", pipe, solid, light, NO_OVERLAY, dull, dull, dull, 1f);
			}
		}
		for (int seat = 0; seat < car.getPassengerList().size() && seat < 4; seat++) {
			if (car.isBelted(seat)) {
				CarMesh.draw("belt_worn_" + seat, body, solid, light, NO_OVERLAY, dull, dull, dull, 1f);
			}
		}
		CarMesh.setDeform(null);
		CarMesh.setCut(0);
		// A lift kit comes with taller tyres: half of the lift is theirs
		this.wheelScale = drop < 0f ? 1f - 0.5f * drop / CarMesh.anchor("wheel_radius")[0] : 1f;
		drawWheels(car, tickDelta, matrices, solid, light, dull, heave - drop, mods, false);
		drawCabinParts(car, tickDelta, matrices, solid, light);
		// The workshop's parts have an atlas of their own, and so come after everything on the car's
		boolean alloys = Tuning.Slot.WHEELS.of(mods) != 0;
		VertexConsumer custom = alloys || !this.fitted.isEmpty() || exhaust != 0 && pipe != null
				? vertexConsumers.getBuffer(RenderLayer.getEntityCutoutNoCull(CarMesh.CUSTOMS)) : null;
		if (alloys) {
			drawWheels(car, tickDelta, matrices, custom, light, dull, heave - drop, mods, true);
		}
		CarMesh.setDeform(crash);
		CarMesh.setCut(torn);
		if (custom != null) {
			for (int i = 0; i < this.fitted.size(); i++) {
				CrashDeform bent = unbend(this.fittedAt.get(i));
				CarMesh.draw(this.fitted.get(i), this.fittedAt.get(i), custom, light, NO_OVERLAY, dull, dull, dull, 1f);
				CarMesh.setDeform(bent);
			}
			if (exhaust != 0 && pipe != null) {
				CarMesh.draw("mod_exhaust_" + exhaust, pipe, custom, light, NO_OVERLAY, dull, dull, dull, 1f);
			}
		}

		// Glass cracks first; crushed far enough, or in a fire, the pane is gone altogether
		float nose = Math.max(car.getZoneDamage(GolfEntity.Z_FRONT_L), car.getZoneDamage(GolfEntity.Z_FRONT_R));
		float tail = Math.max(car.getZoneDamage(GolfEntity.Z_REAR_L), car.getZoneDamage(GolfEntity.Z_REAR_R));
		float top = car.getZoneDamage(GolfEntity.Z_ROOF);
		int present = (burnt || nose > 0.9f || top > 0.5f ? 0 : CarMesh.PANE_FRONT) | (burnt || tail > 0.9f || top > 0.5f ? 0 : CarMesh.PANE_REAR)
				| (burnt || car.getZoneDamage(GolfEntity.Z_SIDE_L) > 0.8f || top > 0.4f ? 0 : CarMesh.PANE_LEFT)
				| (burnt || car.getZoneDamage(GolfEntity.Z_SIDE_R) > 0.8f || top > 0.4f ? 0 : CarMesh.PANE_RIGHT);
		if (car.isBroken(GolfEntity.P_ROOF)) {
			present &= ~CarMesh.PANE_FRONT;
		}
		if (car.spec.bike) {
			// No glass, so no windscreen to rain on or tint
			present = 0;
		}
		int cracked = present & ((car.isBroken(GolfEntity.P_WINDSCREEN) ? CarMesh.PANE_FRONT : 0) | (car.isBroken(GolfEntity.P_REAR_GLASS) ? CarMesh.PANE_REAR : 0)
				| (car.isBroken(GolfEntity.P_GLASS_L) ? CarMesh.PANE_LEFT : 0) | (car.isBroken(GolfEntity.P_GLASS_R) ? CarMesh.PANE_RIGHT : 0));
		// Wound down, a door glass sinks into its door
		MatrixStack.Entry[] glassAt = at.clone();
		boolean[] glazed = attached.clone();
		for (int side = 0; side < 2; side++) {
			float down = side == 0 ? cabin.windowL : cabin.windowR;
			if (down > 0.97f) {
				glazed[3 + side] = false;
			} else if (down > 0.01f) {
				glassAt[3 + side] = at[3 + side].copy();
				glassAt[3 + side].getPositionMatrix().translate(0f, -WINDOW_DROP * down, 0f);
			}
		}
		// Rain gathers on the windscreen, and the wipers clear it
		WindscreenRain.advance(cabin.rain, car, tickDelta, (present & CarMesh.PANE_FRONT) != 0);
		if (WindscreenRain.isWet(cabin.rain)) {
			WindscreenRain.draw(cabin.rain, body, vertexConsumers.getBuffer(RenderLayer.getEntityTranslucent(WindscreenRain.TEXTURE)), light);
		}
		if (present != 0) {
			drawGlass(body, glassAt, vertexConsumers.getBuffer(RenderLayer.getEntityNoOutline(texture)), light, glazed, present, false, 1f, 1f);
		}
		if (cracked != 0) {
			drawGlass(body, glassAt, vertexConsumers.getBuffer(RenderLayer.getEntityNoOutline(CRACKS)), light, glazed, cracked, true, 1f, 1f);
		}
		float tint = Tuning.tint(mods);
		if (tint > 0f && present != 0) {
			// Film on the windows; the windscreen gets a lighter one, for the driver's sake
			VertexConsumer film = vertexConsumers.getBuffer(RenderLayer.getEntityTranslucent(WHITE));
			drawGlass(body, glassAt, film, light, glazed, present & CarMesh.PANE_FRONT, false, 0.02f, tint * 0.4f);
			drawGlass(body, glassAt, film, light, glazed, present & ~CarMesh.PANE_FRONT, false, 0.02f, tint);
		}

		if (!burnt) {
			drawLamps(car, body, vertexConsumers.getBuffer(RenderLayer.getEyes(texture)), light);
			drawGlows(car, mods, frontBumper, body, at[1], vertexConsumers, drop - heave);
		}
		// The mirrors come last: each live one has a texture, and so a buffer, of its own
		if (attached[3] && !car.isLoose(GolfEntity.L_MIRROR_L)) {
			drawMirror(car, 0, body, mirrorAtL, vertexConsumers, light, dull);
		}
		if (attached[4] && !car.isLoose(GolfEntity.L_MIRROR_R)) {
			drawMirror(car, 1, body, mirrorAtR, vertexConsumers, light, dull);
		}
		if (!car.isBroken(GolfEntity.P_ROOF)) {
			drawMirror(car, 2, body, body, vertexConsumers, light, dull);
		}
		CarMesh.setDeform(null);
		CarMesh.setCut(0);
		matrices.pop();
		super.render(car, yaw, tickDelta, matrices, vertexConsumers, light);
		if (this.dispatcher.shouldRenderHitboxes() && !car.isInvisible()) {
			// With hitboxes shown (F3+B), the outline the vehicle really collides with, beside the square hitbox
			matrices.push();
			matrices.multiply(RotationAxis.POSITIVE_Y.rotationDegrees(-MathHelper.lerpAngleDegrees(tickDelta, car.prevYaw, car.getYaw())));
			VertexConsumer lines = vertexConsumers.getBuffer(RenderLayer.getLines());
			for (double[] slice : car.spec.outline) {
				WorldRenderer.drawBox(matrices, lines, -slice[2], 0.15, slice[0], slice[2], slice[3], slice[1], 1f, 0.55f, 0.1f, 1f);
			}
			matrices.pop();
		}
	}

	private static void drawTool(String part, MatrixStack.Entry at, CrashDeform crash, VertexConsumer consumer, int light, float r, float g, float b) {
		if (at != null) {
			CarMesh.setDeform(null);
			CarMesh.draw(part, at, consumer, light, NO_OVERLAY, r, g, b, 1f);
			CarMesh.setDeform(crash);
		}
	}

	private final float[] mirrorCorners = new float[12];
	private final float[] mirrorUvs = new float[8];

	/** A mirror shows the world behind to whoever sits in the car; from elsewhere it is a glint of sky and road. */
	private void drawMirror(GolfEntity car, int mirror, MatrixStack.Entry body, MatrixStack.Entry at, VertexConsumerProvider vertexConsumers, int light, float dull) {
		float[] corners = this.mirrorCorners;
		float[] uvs = this.mirrorUvs;
		if (!CarMesh.corners(MirrorRenderer.PARTS[mirror], corners, uvs)) {
			return;
		}
		boolean silvered = car.getChar() < 0.5f;
		if (silvered) {
			MirrorRenderer.noteDrawn(car, mirror, body.getPositionMatrix(), at.getPositionMatrix(), corners);
		}
		VertexConsumer consumer;
		int shade;
		if (silvered && MirrorRenderer.isLive(car, mirror)) {
			consumer = vertexConsumers.getBuffer(RenderLayer.getText(MirrorRenderer.texture(mirror)));
			uvs = MirrorRenderer.uvs(mirror);
			light = LightmapTextureManager.MAX_LIGHT_COORDINATE;
			// Not quite all the light comes back off the glass
			shade = 0xFFE6EBEE;
		} else {
			consumer = vertexConsumers.getBuffer(RenderLayer.getText(CarMesh.texture()));
			int level = (int) (255 * dull * (0.35f + 0.65f * LightmapTextureManager.getSkyLightCoordinates(light) / 15f));
			shade = 0xFF000000 | level << 16 | level << 8 | level;
			light = LightmapTextureManager.MAX_LIGHT_COORDINATE;
		}
		for (int v = 0; v < 4; v++) {
			consumer.vertex(at.getPositionMatrix(), corners[v * 3], corners[v * 3 + 1], corners[v * 3 + 2]).color(shade).texture(uvs[v * 2], uvs[v * 2 + 1]).light(light);
		}
	}

	/**
	 * A blade or tipper body is drawn unbent, so what rides on it must be too: sets the crash deformation aside for a
	 * part on the tool and returns what was in force, to be put back after the part is drawn.
	 */
	private CrashDeform unbend(MatrixStack.Entry at) {
		CrashDeform bent = CarMesh.deform();
		if (bent != null && at == this.toolAt) {
			CarMesh.setDeform(null);
		}
		return bent;
	}

	private void fit(String part, int option, MatrixStack.Entry at) {
		if (option != 0) {
			this.fitted.add(part + option);
			this.fittedAt.add(at);
		}
	}

	/** The paint shop's work over the colour coat: metallic flake, pearl, a flat or a chromed finish, and liveries. */
	private void drawPaintwork(long mods, MatrixStack.Entry body, MatrixStack.Entry[] at, boolean[] stock, VertexConsumerProvider vertexConsumers, int light,
			float red, float green, float blue) {
		switch (Tuning.Slot.FINISH.of(mods)) {
			case 1 -> overlay(FLAKE, CarMesh.OVER_FLAKE, 1f, 1f, 1f, 0.42f, body, at, stock, vertexConsumers, light);
			case 2 -> {
				// Pearl throws back another colour where the light falls across it
				overlay(WHITE, CarMesh.OVER_PEARL, 0.35f + 0.65f * green, 0.35f + 0.65f * blue, 0.35f + 0.65f * red, 0.42f, body, at, stock, vertexConsumers, light);
				overlay(FLAKE, CarMesh.OVER_FLAKE, 1f, 1f, 1f, 0.22f, body, at, stock, vertexConsumers, light);
			}
			case 3 -> overlay(WHITE, CarMesh.OVER_FLAT, red * 0.8f, green * 0.8f, blue * 0.8f, 0.75f, body, at, stock, vertexConsumers, light);
			case 4 -> overlay(CHROME, CarMesh.OVER_CHROME, 0.5f + 0.5f * red, 0.5f + 0.5f * green, 0.5f + 0.5f * blue, 0.9f, body, at, stock, vertexConsumers, light);
			default -> {
			}
		}
		int livery = Tuning.Slot.LIVERY.of(mods);
		if (livery != 0 && !CarMesh.has("mod_livery_" + livery)) {
			// White on a dark car, black on a pale one; the flames keep their own colours
			float ink = livery == 4 || 0.3f * red + 0.59f * green + 0.11f * blue < 0.62f ? 0.96f : 0.07f;
			overlay(LIVERIES[livery], LIVERY_KINDS[livery], ink, ink, ink, 1f, body, at, stock, vertexConsumers, light);
		}
	}

	private void overlay(Identifier texture, int kind, float r, float g, float b, float a, MatrixStack.Entry body, MatrixStack.Entry[] at, boolean[] stock,
			VertexConsumerProvider vertexConsumers, int light) {
		VertexConsumer consumer = vertexConsumers.getBuffer(RenderLayer.getEntityTranslucentCull(texture));
		CarMesh.drawOverlay("body_paint", body, consumer, light, NO_OVERLAY, kind, r, g, b, a);
		if (this.pods != null && kind <= CarMesh.OVER_PEARL) {
			CarMesh.drawOverlay("pod_paint", this.pods, consumer, light, NO_OVERLAY, kind, r, g, b, a);
		}
		if (this.toolAt != null && kind <= CarMesh.OVER_PEARL) {
			// The finish covers a tipper's body and a blade's back as it does the cab
			CrashDeform bent = unbend(this.toolAt);
			CarMesh.drawOverlay("tool_paint", this.toolAt, consumer, light, NO_OVERLAY, kind, r, g, b, a);
			CarMesh.setDeform(bent);
		}
		for (int i = 0; i < PANELS.length; i++) {
			// Artwork on the flanks stops short of the bumpers
			if (stock[i] && (kind != CarMesh.OVER_SIDE || i != 1 && i != 2)) {
				CarMesh.drawOverlay(PANELS[i] + "_paint", at[i], consumer, light, NO_OVERLAY, kind, r, g, b, a);
			}
		}
		if (!this.fitted.isEmpty() && kind <= CarMesh.OVER_PEARL) {
			consumer = vertexConsumers.getBuffer(RenderLayer.getEntityTranslucent(texture));
			for (int i = 0; i < this.fitted.size(); i++) {
				CrashDeform bent = unbend(this.fittedAt.get(i));
				CarMesh.drawOverlay(this.fitted.get(i) + "_paint", this.fittedAt.get(i), consumer, light, NO_OVERLAY, kind, r, g, b, a);
				CarMesh.setDeform(bent);
			}
		}
	}

	/** Light the workshop's fittings give off: rally lamps on main beam, and neon tubes with their pool of colour on the road. */
	private void drawGlows(GolfEntity car, long mods, int frontBumper, MatrixStack.Entry body, MatrixStack.Entry bumper, VertexConsumerProvider vertexConsumers, float road) {
		if (frontBumper == 3 && car.isHighBeamOn()) {
			CarMesh.draw("mod_bumper_front_3_glow", bumper, vertexConsumers.getBuffer(RenderLayer.getEyes(CarMesh.CUSTOMS)), FULL_BRIGHT, NO_OVERLAY, 1f, 1f, 1f, 1f);
		}
		int neon = Tuning.NEON_COLORS[Tuning.Slot.NEON.of(mods)];
		if (neon == 0) {
			return;
		}
		float r = (neon >> 16 & 255) / 255f;
		float g = (neon >> 8 & 255) / 255f;
		float b = (neon & 255) / 255f;
		CarMesh.draw("mod_neon", body, vertexConsumers.getBuffer(RenderLayer.getEyes(CarMesh.CUSTOMS)), FULL_BRIGHT, NO_OVERLAY, r, g, b, 1f);
		if (car.isOnGround() && !car.isOverturned()) {
			VertexConsumer pool = vertexConsumers.getBuffer(RenderLayer.getEyes(GLOW));
			float y = road + 0.03f;
			float[][] corners = {{-1.8f, -3.1f, 0f, 1f}, {-1.8f, 3.1f, 0f, 0f}, {1.8f, 3.1f, 1f, 0f}, {1.8f, -3.1f, 1f, 1f}};
			for (float[] corner : corners) {
				pool.vertex(body.getPositionMatrix(), corner[0], y, corner[1]).color((int) (r * 200f), (int) (g * 200f), (int) (b * 200f), 255)
						.texture(corner[2], corner[3]).overlay(NO_OVERLAY).light(FULL_BRIGHT).normal(body, 0f, 1f, 0f);
			}
		}
	}

	private static void drawGlass(MatrixStack.Entry body, MatrixStack.Entry[] at, VertexConsumer consumer, int light, boolean[] attached, int panes, boolean cracks,
			float shade, float alpha) {
		if (panes == 0) {
			return;
		}
		CarMesh.drawGlass("glass", body, consumer, light, NO_OVERLAY, shade, alpha, panes, cracks);
		for (int i = 0; i < PANELS.length; i++) {
			if (attached[i]) {
				CarMesh.drawGlass(PANELS[i] + "_glass", at[i], consumer, light, NO_OVERLAY, shade, alpha, panes, cracks);
			}
		}
	}

	/**
	 * @param fittedPass draws only the wheels that wear the workshop's alloys, which have another atlas; otherwise all
	 *                   the rest
	 */
	private void drawWheels(GolfEntity car, float tickDelta, MatrixStack matrices, VertexConsumer consumer, int light, float dull, float heave, long mods, boolean fittedPass) {
		int rims = Tuning.Slot.WHEELS.of(mods);
		int rimColor = Tuning.RIM_COLORS[Tuning.Slot.RIM_COLOR.of(mods)];
		float rimR = (rimColor >> 16 & 255) / 255f * dull;
		float rimG = (rimColor >> 8 & 255) / 255f * dull;
		float rimB = (rimColor & 255) / 255f * dull;
		float spin = (float) Math.toDegrees(MathHelper.lerp(tickDelta, car.prevWheelRot, car.wheelRot));
		float steer = car.getWheelAngle(tickDelta);
		// The tyres burn away in a fire
		boolean bare = car.getChar() > 0.6f && CarMesh.has("wheel_bare");
		if (!CarMesh.has("wheel")) {
			if (!fittedPass) {
				drawTracks(car, tickDelta, matrices, consumer, light, dull);
			}
			return;
		}
		int count = 4;
		while (CarMesh.hasAnchor("wheels." + count)) {
			count++;
		}
		for (int axle = 0; axle < count; axle++) {
			// The wheels of a second rear axle share the fate of the ones in front of them
			int i = axle < 4 ? axle : 2 + axle % 2;
			String whole = axle >= 2 && CarMesh.has("wheel_rear") ? "wheel_rear" : "wheel";
			if (car.isBroken(axle < 2 ? GolfEntity.P_FRONT_CLIP : GolfEntity.P_REAR_CLIP) && (axle < 2 ? car.frontWheelsGo() : car.rearWheelsGo())) {
				// The hubs went with that end of the car
				continue;
			}
			float[] at = CarMesh.anchor("wheels." + axle);
			boolean left = at[0] > 0;
			boolean flat = !bare && car.isTyreFlat(i) && !car.isWheelLost(i) && CarMesh.has("tyre");
			boolean alloy = rims != 0 && !bare && !flat && !car.isWheelLost(i);
			if (alloy != fittedPass) {
				continue;
			}
			float sag = flat ? 0.075f : 0f;
			// Each wheel rides the ground under it while the body moves on its springs
			float travel = MathHelper.lerp(tickDelta, car.prevWheelTravel[i], car.wheelTravel[i]) - heave;
			matrices.push();
			matrices.translate(at[0], at[1] * this.wheelScale + travel - sag, at[2]);
			if (this.wheelScale != 1f) {
				matrices.scale(this.wheelScale, this.wheelScale, this.wheelScale);
			}
			if (axle < 2) {
				matrices.multiply(RotationAxis.POSITIVE_Y.rotationDegrees(steer));
			}
			if (!left) {
				// The mesh has its outer face on +X; turn it round for the right-hand side
				matrices.multiply(RotationAxis.POSITIVE_Y.rotationDegrees(180f));
			}
			float turn = left ? spin : -spin;
			if (alloy) {
				// The brake stays put behind the spokes while the wheel turns
				CarMesh.draw("mod_brake_" + Tuning.Slot.BRAKES.of(mods), matrices.peek(), consumer, light, NO_OVERLAY, dull, dull, dull, 1f);
				matrices.multiply(RotationAxis.POSITIVE_X.rotationDegrees(turn));
				// Twin rear wheels, and those of a second rear axle, have a pair of their own: the outer one dished, the inner beside it
				String pair = axle >= 2 && CarMesh.has("wheel_rear") && CarMesh.has("mod_tyre_rear") ? "_rear" : "";
				CarMesh.draw("mod_rim_" + rims + pair, matrices.peek(), consumer, light, NO_OVERLAY, rimR, rimG, rimB, 1f);
				CarMesh.draw("mod_tyre" + pair, matrices.peek(), consumer, light, NO_OVERLAY, dull, dull, dull, 1f);
			} else if (car.isWheelLost(i)) {
				// Only the brake disc is left on the hub
				CarMesh.draw("brake", matrices.peek(), consumer, light, NO_OVERLAY, dull, dull, dull, 1f);
			} else if (flat) {
				// The rim turns inside a tyre that stays squashed against the road
				CarMesh.drawFlatTyre(matrices.peek(), consumer, light, NO_OVERLAY, turn * MathHelper.RADIANS_PER_DEGREE, sag, dull);
				matrices.multiply(RotationAxis.POSITIVE_X.rotationDegrees(turn));
				CarMesh.draw("wheel_bare", matrices.peek(), consumer, light, NO_OVERLAY, dull, dull, dull, 1f);
			} else {
				matrices.multiply(RotationAxis.POSITIVE_X.rotationDegrees(turn));
				if (!bare && rimColor != 0xFFFFFF && whole.equals("wheel") && CarMesh.has("tyre")) {
					// Standard wheels resprayed: the rim takes the colour, the tyre does not
					CarMesh.draw("wheel_bare", matrices.peek(), consumer, light, NO_OVERLAY, rimR, rimG, rimB, 1f);
					CarMesh.draw("tyre", matrices.peek(), consumer, light, NO_OVERLAY, dull, dull, dull, 1f);
				} else {
					CarMesh.draw(bare ? "wheel_bare" : whole, matrices.peek(), consumer, light, NO_OVERLAY, dull, dull, dull, 1f);
				}
			}
			matrices.pop();
		}
	}

	/** Crawler tracks: the pads are carried round the sprockets as the machine moves. */
	private void drawTracks(GolfEntity car, float tickDelta, MatrixStack matrices, VertexConsumer consumer, int light, float dull) {
		if (!CarMesh.has("track_pad") || !CarMesh.hasAnchor("track")) {
			return;
		}
		// Across, height of the sprocket centres, front and rear centres, radius
		float[] track = CarMesh.anchor("track");
		float radius = track[4];
		float run = track[2] - track[3];
		float arc = MathHelper.PI * radius;
		float loop = 2f * (run + arc);
		int pads = Math.max(1, Math.round(loop / CarMesh.anchor("track_pitch")[0]));
		for (int side = 0; side < 2; side++) {
			float moved = side == 0 ? MathHelper.lerp(tickDelta, car.machinery.prevTrackL, car.machinery.trackL) : MathHelper.lerp(tickDelta, car.machinery.prevTrackR, car.machinery.trackR);
			float x = side == 0 ? track[0] : -track[0];
			for (int pad = 0; pad < pads; pad++) {
				// On the ground a pad stays where it is, so against the machine it travels backwards
				float s = MathHelper.floorMod(pad * loop / pads + moved, loop);
				float y;
				float z;
				float turn;
				if (s < run) {
					y = track[1] - radius;
					z = track[2] - s;
					turn = 0f;
				} else if (s < run + arc) {
					turn = (s - run) / radius;
					y = track[1] - radius * MathHelper.cos(turn);
					z = track[3] - radius * MathHelper.sin(turn);
				} else if (s < 2f * run + arc) {
					y = track[1] + radius;
					z = track[3] + (s - run - arc);
					turn = MathHelper.PI;
				} else {
					float round = (s - 2f * run - arc) / radius;
					turn = MathHelper.PI + round;
					y = track[1] + radius * MathHelper.cos(round);
					z = track[2] + radius * MathHelper.sin(round);
				}
				matrices.push();
				matrices.translate(x, y, z);
				matrices.multiply(RotationAxis.POSITIVE_X.rotation(turn));
				CarMesh.draw("track_pad", matrices.peek(), consumer, light, NO_OVERLAY, dull, dull, dull, 1f);
				matrices.pop();
			}
		}
	}

	private void drawCabinParts(GolfEntity car, float tickDelta, MatrixStack matrices, VertexConsumer consumer, int light) {
		Cabin cabin = this.cabins.computeIfAbsent(car, key -> new Cabin());
		advance(cabin, car, tickDelta);

		float[] column = CarMesh.anchor("steering");
		matrices.push();
		matrices.translate(column[0], column[1], column[2]);
		matrices.multiply(RotationAxis.POSITIVE_X.rotationDegrees(CarMesh.anchor("steering_tilt")[0]));
		matrices.multiply(RotationAxis.POSITIVE_Z.rotationDegrees(car.spec.bike ? -car.getWheelAngle(tickDelta) : -MathHelper.lerp(tickDelta, car.prevSteer, car.getSteer()) * 130f));
		CarMesh.draw("steering", matrices.peek(), consumer, light, NO_OVERLAY, 1f, 1f, 1f, 1f);
		matrices.pop();

		drawNeedles(cabin, matrices, consumer, light);
		drawGearLever(car, cabin, matrices, consumer, light);
		hinge("handbrake", "handbrake_pivot", -(HANDBRAKE_REST + HANDBRAKE_TRAVEL * cabin.handbrake), matrices, consumer, light);
		hinge("pedal_throttle", "pedal_throttle_pivot", THROTTLE_PEDAL_TRAVEL * cabin.throttle, matrices, consumer, light);
		hinge("pedal_brake", "pedal_brake_pivot", -BRAKE_PEDAL_TRAVEL * cabin.brake, matrices, consumer, light);
		hinge("pedal_clutch", "pedal_clutch_pivot", -BRAKE_PEDAL_TRAVEL * 1.4f * (1f - car.clutch), matrices, consumer, light);
		needle("needle_temp", "dial_temp", CarMesh.anchor("dial_tilt")[0], -50f + 100f * car.getTemp(), matrices, consumer, light);

		// Parked flat along the scuttle; one sweep goes up and back
		float phase = MathHelper.lerp(tickDelta, car.prevWiperPhase, car.wiperPhase);
		float angle = WindscreenRain.wiperAngle(phase);
		for (int i = 0; i < 2 && !car.isBroken(GolfEntity.P_FRONT_CLIP | GolfEntity.P_ROOF); i++) {
			float[] pivot = CarMesh.anchor("wipers." + i);
			matrices.push();
			matrices.translate(pivot[0], pivot[1], pivot[2]);
			matrices.multiply(RotationAxis.POSITIVE_X.rotationDegrees(CarMesh.anchor("wiper_tilt")[0]));
			matrices.multiply(RotationAxis.POSITIVE_Z.rotationDegrees(angle));
			CarMesh.draw("wiper", matrices.peek(), consumer, light, NO_OVERLAY, 1f, 1f, 1f, 1f);
			matrices.pop();
		}
	}

	/** Eases the cockpit state towards the car's current state and returns the elapsed ticks since the last frame. */
	private static float advance(Cabin cabin, GolfEntity car, float tickDelta) {
		float now = car.age + tickDelta;
		boolean fresh = Float.isNaN(cabin.time);
		float dt = fresh ? 0f : MathHelper.clamp(now - cabin.time, 0f, 4f);
		cabin.time = now;

		// The dials read against their own scales where the mesh gives them
		float kmh = Math.abs(car.getSpeed()) * 3.6f * (CarMesh.hasAnchor("kmh_max") ? KMH_MAX / CarMesh.anchor("kmh_max")[0] : 1f);
		float rpm = MathHelper.lerp(tickDelta, car.prevRpm, car.getRpm()) * RPM_MAX / (CarMesh.hasAnchor("rpm_max") ? CarMesh.anchor("rpm_max")[0] : RPM_MAX * (float) car.spec.rev);
		float fuel = MathHelper.clamp(car.getFuel() / car.spec.tank, 0f, 1f);
		float hand = car.hasSwitch(GolfEntity.F_HANDBRAKE) ? 1f : 0f;
		float brake = car.hasDriveFlag(GolfEntity.D_BRAKE) ? 1f : 0f;
		float throttle = MathHelper.clamp(car.getThrottle(), 0f, 1f);
		// A bus opens its doors when it is at rest and shuts them as it sets off, in about a second
		boolean doorsOpen = car.spec.passengerDoors && Math.abs(car.getSpeed()) < 0.6f;
		cabin.door = fresh ? (doorsOpen ? 1f : 0f) : MathHelper.clamp(cabin.door + (doorsOpen ? dt : -dt) / 22f, 0f, 1f);
		if (fresh) {
			cabin.kmh = kmh;
			cabin.rpm = rpm;
			cabin.fuel = fuel;
			cabin.handbrake = hand;
			cabin.brake = brake;
			cabin.throttle = throttle;
			cabin.windowL = car.hasSwitch(GolfEntity.F_WINDOW_L) ? 1f : 0f;
			cabin.windowR = car.hasSwitch(GolfEntity.F_WINDOW_R) ? 1f : 0f;
			cabin.tool = car.hasSwitch(GolfEntity.F_TOOL) ? 1f : 0f;
			cabin.bladeTilt = car.hasSwitch(GolfEntity.F_TOOL) ? car.machinery.tilt() : 0f;
			cabin.pods = car.getLights() == GolfEntity.LIGHTS_LOW ? 1f : 0f;
			int[] cell = GEAR_CELLS[MathHelper.clamp(car.getGear() + 1, 0, GEAR_CELLS.length - 1)];
			cabin.leverX = cell[0] * CarMesh.anchor("gear_pattern")[0];
			cabin.leverZ = cell[1] * CarMesh.anchor("gear_pattern")[1];
			return dt;
		}
		cabin.kmh = approach(cabin.kmh, kmh, 0.45f, dt);
		cabin.rpm = approach(cabin.rpm, rpm, 0.55f, dt);
		cabin.fuel = approach(cabin.fuel, fuel, 0.06f, dt);
		cabin.handbrake = approach(cabin.handbrake, hand, 0.30f, dt);
		cabin.brake = approach(cabin.brake, brake, 0.55f, dt);
		cabin.throttle = approach(cabin.throttle, throttle, 0.45f, dt);
		// Pop-up lamps rise in well under a second
		cabin.pods = MathHelper.clamp(cabin.pods + (car.getLights() == GolfEntity.LIGHTS_LOW ? dt : -dt) / 12f, 0f, 1f);
		// Hydraulics take a couple of seconds
		cabin.tool = MathHelper.clamp(cabin.tool + (car.hasSwitch(GolfEntity.F_TOOL) ? dt : -dt) / 45f, 0f, 1f);
		cabin.bladeTilt = approach(cabin.bladeTilt, car.hasSwitch(GolfEntity.F_TOOL) ? car.machinery.tilt() : 0f, 0.05f, dt);
		// About two seconds on the winder
		cabin.windowL = MathHelper.clamp(cabin.windowL + (car.hasSwitch(GolfEntity.F_WINDOW_L) ? dt : -dt) / 40f, 0f, 1f);
		cabin.windowR = MathHelper.clamp(cabin.windowR + (car.hasSwitch(GolfEntity.F_WINDOW_R) ? dt : -dt) / 40f, 0f, 1f);

		float[] pattern = CarMesh.anchor("gear_pattern");
		if (GearLever.isHeld(car)) {
			cabin.leverX = GearLever.x() * pattern[0];
			cabin.leverZ = GearLever.z() * pattern[1];
			return dt;
		}
		// Gear lever travels through the neutral gate when it changes column
		int[] cell = GEAR_CELLS[MathHelper.clamp(car.getGear() + 1, 0, GEAR_CELLS.length - 1)];
		float targetX = cell[0] * pattern[0];
		float targetZ = cell[1] * pattern[1];
		if (Math.abs(cabin.leverX - targetX) > 0.0005f) {
			cabin.leverZ = approach(cabin.leverZ, 0f, 0.6f, dt);
			if (Math.abs(cabin.leverZ) < 0.12f * pattern[1]) {
				cabin.leverX = approach(cabin.leverX, targetX, 0.5f, dt);
			}
		} else {
			cabin.leverX = targetX;
			cabin.leverZ = approach(cabin.leverZ, targetZ, 0.6f, dt);
		}
		return dt;
	}

	private static float smoothDoor(float t) {
		return t * t * (3f - 2f * t);
	}

	private static float approach(float current, float target, float rate, float dt) {
		return current + (target - current) * (1f - (float) Math.exp(-rate * dt));
	}

	private void drawNeedles(Cabin cabin, MatrixStack matrices, VertexConsumer consumer, int light) {
		float tilt = CarMesh.anchor("dial_tilt")[0];
		needle("needle_rpm", "dial_rpm", tilt, DIAL_START + DIAL_SWEEP * MathHelper.clamp(cabin.rpm / RPM_MAX, 0f, 1f), matrices, consumer, light);
		needle("needle_speed", "dial_speed", tilt, DIAL_START + DIAL_SWEEP * MathHelper.clamp(cabin.kmh / KMH_MAX, 0f, 1f), matrices, consumer, light);
		needle("needle_fuel", "dial_fuel", tilt, FUEL_START + FUEL_SWEEP * cabin.fuel, matrices, consumer, light);
	}

	/** Needles are modelled in the dial plane pointing up; positive angles sweep clockwise as the driver sees it. */
	private void needle(String part, String anchor, float tilt, float angle, MatrixStack matrices, VertexConsumer consumer, int light) {
		float[] pivot = CarMesh.anchor(anchor);
		matrices.push();
		matrices.translate(pivot[0], pivot[1], pivot[2]);
		matrices.multiply(RotationAxis.POSITIVE_X.rotationDegrees(tilt));
		matrices.multiply(RotationAxis.POSITIVE_Z.rotationDegrees(angle));
		CarMesh.draw(part, matrices.peek(), consumer, light, NO_OVERLAY, 1f, 1f, 1f, 1f);
		matrices.pop();
	}

	private void drawGearLever(GolfEntity car, Cabin cabin, MatrixStack matrices, VertexConsumer consumer, int light) {
		float[] pivot = CarMesh.anchor("gear_pivot");
		float length = CarMesh.anchor("gear_len")[0];
		matrices.push();
		matrices.translate(pivot[0], pivot[1], pivot[2]);
		boolean lit = GearLever.look(car, matrices.peek(), cabin.leverX, length, cabin.leverZ);
		matrices.multiply(RotationAxis.POSITIVE_Z.rotationDegrees((float) Math.toDegrees(Math.atan2(-cabin.leverX, length))));
		matrices.multiply(RotationAxis.POSITIVE_X.rotationDegrees((float) Math.toDegrees(Math.atan2(cabin.leverZ, length))));
		// Under the driver's eye the lever stands out from the dark of the cabin
		CarMesh.draw("gear_lever", matrices.peek(), consumer, lit ? LightmapTextureManager.MAX_LIGHT_COORDINATE : light, NO_OVERLAY, 1f, 1f, 1f, 1f);
		matrices.pop();
	}

	/** Parts hinged about a horizontal axis across the car: handbrake and pedals. */
	private void hinge(String part, String anchor, float degrees, MatrixStack matrices, VertexConsumer consumer, int light) {
		float[] pivot = CarMesh.anchor(anchor);
		matrices.push();
		matrices.translate(pivot[0], pivot[1], pivot[2]);
		matrices.multiply(RotationAxis.POSITIVE_X.rotationDegrees(degrees));
		CarMesh.draw(part, matrices.peek(), consumer, light, NO_OVERLAY, 1f, 1f, 1f, 1f);
		matrices.pop();
	}

	/** Additive overlays for every lamp that is lit, plus the headlight beams. */
	private void drawLamps(GolfEntity car, MatrixStack.Entry body, VertexConsumer glow, int light) {
		int lights = car.getLights();
		boolean blink = car.isBlinkLit();
		int bulb = Tuning.LAMP_COLORS[Tuning.Slot.HEADLIGHTS.of(car.getMods())];
		this.frontBumperLost = car.isBroken(GolfEntity.P_BUMPER_F) || car.isLoose(GolfEntity.L_BUMPER_F);
		// A smashed lamp cluster stays dark
		int intact = (car.isBroken(GolfEntity.P_HEAD_L) ? 0 : CarMesh.FRONT_LEFT) | (car.isBroken(GolfEntity.P_HEAD_R) ? 0 : CarMesh.FRONT_RIGHT)
				| (car.isBroken(GolfEntity.P_TAIL_L) ? 0 : CarMesh.REAR_LEFT) | (car.isBroken(GolfEntity.P_TAIL_R) ? 0 : CarMesh.REAR_RIGHT);
		if (lights >= GolfEntity.LIGHTS_PARKING) {
			lamp("lt_park", body, glow, 0.75f, intact);
			lamp("lt_dash", body, glow, 0.55f, CarMesh.ALL);
		}
		if (lights == GolfEntity.LIGHTS_LOW) {
			lamp("lt_low", body, glow, 1f, intact, bulb);
			if (this.pods != null) {
				lamp("pod_lt", this.pods, glow, 1f, intact, bulb);
			}
		}
		if (car.isHighBeamOn()) {
			lamp("lt_high", body, glow, 1f, intact, bulb);
		}
		if (car.hasDriveFlag(GolfEntity.D_BRAKE)) {
			lamp("lt_brake", body, glow, 1f, intact);
		}
		if (car.isReverseLightOn()) {
			lamp("lt_rev", body, glow, 1f, intact);
		}
		if (blink && car.isSignalling(true)) {
			lamp("lt_left", body, glow, 1f, intact);
		}
		if (blink && car.isSignalling(false)) {
			lamp("lt_right", body, glow, 1f, intact);
		}
		if (lights == GolfEntity.LIGHTS_LOW) {
			// Beams are faint in daylight and strong in the dark
			float sky = LightmapTextureManager.getSkyLightCoordinates(light) / 15f;
			float day = car.getWorld() instanceof ClientWorld world ? world.getSkyBrightness(1f) : 1f;
			float strength = 0.10f + 0.34f * (1f - sky * day);
			lamp("beam_low", body, glow, strength, intact, bulb);
			if (car.isHighBeamOn()) {
				lamp("beam_high", body, glow, strength, intact, bulb);
			}
		}
	}

	private void lamp(String part, MatrixStack.Entry body, VertexConsumer glow, float strength, int quadrants, int bulb) {
		CarMesh.drawLamps(part, body, glow, FULL_BRIGHT, NO_OVERLAY, strength * (bulb >> 16 & 255) / 255f, strength * (bulb >> 8 & 255) / 255f, strength * (bulb & 255) / 255f,
				quadrants, this.frontBumperLost);
	}

	private void lamp(String part, MatrixStack.Entry body, VertexConsumer glow, float strength, int quadrants) {
		CarMesh.drawLamps(part, body, glow, FULL_BRIGHT, NO_OVERLAY, strength, quadrants, this.frontBumperLost);
	}
}
