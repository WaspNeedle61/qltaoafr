package dev.golfgti.client;

import com.mojang.blaze3d.systems.RenderSystem;
import dev.golfgti.GolfGti;
import dev.golfgti.entity.GolfEntity;
import dev.golfgti.net.TunePayload;
import dev.golfgti.tuning.Tuning;
import net.fabricmc.fabric.api.client.networking.v1.ClientPlayNetworking;
import net.minecraft.client.gui.DrawContext;
import net.minecraft.client.gui.screen.Screen;
import net.minecraft.client.render.DiffuseLighting;
import net.minecraft.client.render.entity.EntityRenderDispatcher;
import net.minecraft.client.sound.MovingSoundInstance;
import net.minecraft.client.sound.PositionedSoundInstance;
import net.minecraft.client.sound.SoundInstance;
import net.minecraft.client.util.math.MatrixStack;
import net.minecraft.item.Items;
import net.minecraft.sound.SoundCategory;
import net.minecraft.sound.SoundEvent;
import net.minecraft.text.Text;
import net.minecraft.util.Identifier;
import net.minecraft.util.math.MathHelper;
import net.minecraft.util.math.RotationAxis;
import org.lwjgl.glfw.GLFW;

/**
 * The customs workshop's order sheet. A list of what can be done to the car on the left, the car itself turning on
 * the workshop floor beside it wearing whatever is picked out in the list, and how that would change what it does on
 * the road underneath. Nothing is fitted until it is bought: the server takes the emeralds and does the work.
 */
public class CustomsScreen extends Screen {
	private static final Identifier BACKDROP = GolfGti.id("textures/gui/customs_bg.png");
	private static final Identifier ICONS = GolfGti.id("textures/gui/customs_icons.png");
	private static final Identifier SKIN = GolfGti.id("textures/gui/customs_ui.png");
	private static final int ROW = 20;
	private static final int ICON_PAINT = 0;
	private static final int ICON_TICK = 23;
	private static final int ICON_EMERALD = 24;
	private static final int ICON_BACK = 25;
	private static final int ICON_REPAIR = 26;
	private static final int ICON_PRESET = 2;
	private static final int ORANGE = 0xFFFF8A1E;
	private static final int WHITE = 0xFFF2F2F2;
	private static final int GREY = 0xFF9A9CA2;

	private final GolfEntity car;
	/** The slots the workshop offers for this vehicle: a crawler's sheet has no wheels or tyres on it. */
	private final Tuning.Slot[] slots;
	/** The bundles on offer for this vehicle, as indices into {@link Tuning#PRESETS}. */
	private final int[] presetIds;
	/** The slot whose options are listed, if any; otherwise the paint chart, or the list of slots. */
	private Tuning.Slot slot;
	private boolean paints;
	private boolean presets;
	private int selected;
	private int scroll;
	private int topSelected;
	private int topScroll;
	private float spin = 215f;
	private float prevSpin = 215f;
	private boolean turning;
	private int idle;
	/** An order sent and not yet seen fitted: what the car had before it, and how long to give the server. */
	private int awaiting;
	private long awaitMods;
	private int awaitColor;
	private boolean awaitRepair;
	private int shortFlash;
	private Ambience ambience;

	public CustomsScreen(GolfEntity car) {
		super(Text.translatable("golfgti.customs.title"));
		this.car = car;
		this.slots = Tuning.slots(car.spec);
		this.presetIds = java.util.stream.IntStream.range(0, Tuning.PRESETS.size()).filter(i -> Tuning.PRESETS.get(i).offered(car.spec)).toArray();
	}

	@Override
	protected void init() {
		if (this.ambience == null && this.client != null) {
			this.ambience = new Ambience();
			this.client.getSoundManager().play(this.ambience);
			click(GolfGti.CUSTOMS_LIFT, 1f, 0.5f);
		}
		clampScroll();
		preview();
	}

	@Override
	public boolean shouldPause() {
		return false;
	}

	// ------------------------------------------------------------------ the list

	private int panelWidth() {
		return MathHelper.clamp(this.width * 36 / 100, 132, 190);
	}

	private int listTop() {
		return 8 + 40 + 4;
	}

	private int visibleRows() {
		return Math.max(1, (this.height - listTop() - 30) / ROW);
	}

	private int rows() {
		return this.paints ? Tuning.PAINTS.length : this.presets ? this.presetIds.length : this.slot != null ? Tuning.options(this.car.spec, this.slot) : lead() + this.slots.length;
	}

	/** Rows above the slots on the top list: repair, paint and, where there are bundles, those. */
	private int lead() {
		return this.presetIds.length > 0 ? 3 : 2;
	}

	private boolean atTop() {
		return !this.paints && !this.presets && this.slot == null;
	}

	private Tuning.Preset preset(int row) {
		return Tuning.PRESETS.get(this.presetIds[row]);
	}

	/** Whether the bundle is already all on the car. */
	private boolean fitted(int row) {
		return preset(row).apply(this.car.spec, this.car.getFittedMods()) == this.car.getFittedMods();
	}

	private void clampScroll() {
		this.selected = MathHelper.clamp(this.selected, 0, rows() - 1);
		int visible = visibleRows();
		if (this.selected < this.scroll) {
			this.scroll = this.selected;
		} else if (this.selected >= this.scroll + visible) {
			this.scroll = this.selected - visible + 1;
		}
		this.scroll = MathHelper.clamp(this.scroll, 0, Math.max(0, rows() - visible));
	}

	private void select(int row) {
		row = MathHelper.clamp(row, 0, rows() - 1);
		if (row != this.selected) {
			this.selected = row;
			click(GolfGti.CUSTOMS_NAV, 1f, 0.6f);
		}
		clampScroll();
		preview();
	}

	private int fittedPaint() {
		for (int i = 0; i < Tuning.PAINTS.length; i++) {
			if (Tuning.PAINTS[i] == this.car.getFittedColor()) {
				return i;
			}
		}
		return -1;
	}

	private void activate() {
		if (atTop() && this.selected == 0) {
			repair();
			return;
		}
		if (atTop()) {
			this.topSelected = this.selected;
			this.topScroll = this.scroll;
			if (this.selected == 1) {
				this.paints = true;
				this.selected = Math.max(0, fittedPaint());
			} else if (this.selected == 2 && lead() == 3) {
				this.presets = true;
				this.selected = 0;
			} else {
				this.slot = this.slots[this.selected - lead()];
				this.selected = this.slot.of(this.car.getFittedMods());
			}
			this.scroll = 0;
			click(GolfGti.CUSTOMS_SELECT, 1f, 0.7f);
			clampScroll();
			preview();
			return;
		}
		boolean owned = this.paints ? this.selected == fittedPaint() : this.presets ? fitted(this.selected) : this.slot.of(this.car.getFittedMods()) == this.selected;
		if (owned || this.awaiting > 0) {
			click(GolfGti.CUSTOMS_NAV, 0.8f, 0.6f);
			return;
		}
		int price = this.paints ? Tuning.PAINT_PRICE : this.presets ? presetPrice(this.selected) : Tuning.price(this.car.spec, this.slot, this.selected);
		if (!free() && emeralds() < price) {
			this.shortFlash = 14;
			click(GolfGti.CUSTOMS_DENY, 1f, 0.7f);
			return;
		}
		this.awaiting = 40;
		this.awaitRepair = false;
		this.awaitMods = this.car.getFittedMods();
		this.awaitColor = this.car.getFittedColor();
		ClientPlayNetworking.send(this.paints ? new TunePayload(this.car.getId(), TunePayload.PAINT, Tuning.PAINTS[this.selected])
				: this.presets ? new TunePayload(this.car.getId(), TunePayload.PRESET, this.presetIds[this.selected])
				: new TunePayload(this.car.getId(), this.slot.ordinal(), this.selected));
	}

	private int presetPrice(int row) {
		return preset(row).price(this.car.spec, this.car.getFittedMods());
	}

	/** Has everything on the car put right, for what its state makes that cost. */
	private void repair() {
		int price = this.car.repairCost();
		if (price == 0 || this.awaiting > 0) {
			click(GolfGti.CUSTOMS_NAV, 0.8f, 0.6f);
			return;
		}
		if (!free() && emeralds() < price) {
			this.shortFlash = 14;
			click(GolfGti.CUSTOMS_DENY, 1f, 0.7f);
			return;
		}
		this.awaiting = 40;
		this.awaitRepair = true;
		ClientPlayNetworking.send(new TunePayload(this.car.getId(), TunePayload.REPAIR, 0));
	}

	/** Back to the list of slots, or out of the workshop. */
	private void back() {
		if (atTop()) {
			close();
			return;
		}
		this.paints = false;
		this.presets = false;
		this.slot = null;
		this.selected = this.topSelected;
		this.scroll = this.topScroll;
		click(GolfGti.CUSTOMS_BACK, 1f, 0.7f);
		clampScroll();
		preview();
	}

	/** Dresses the car in what is picked out, bought or not. */
	private void preview() {
		this.car.previewing = true;
		this.car.previewMods = this.presets ? preset(this.selected).apply(this.car.spec, this.car.getFittedMods())
				: this.slot != null ? this.slot.with(this.car.getFittedMods(), this.selected) : this.car.getFittedMods();
		this.car.previewColor = this.paints ? Tuning.PAINTS[this.selected] : -1;
	}

	private boolean free() {
		return this.client != null && this.client.player != null && this.client.player.getAbilities().creativeMode;
	}

	private int emeralds() {
		return this.client == null || this.client.player == null ? 0 : this.client.player.getInventory().count(Items.EMERALD);
	}

	private void click(SoundEvent sound, float pitch, float volume) {
		if (this.client != null) {
			this.client.getSoundManager().play(PositionedSoundInstance.master(sound, pitch, volume));
		}
	}

	@Override
	public void tick() {
		if (this.client == null || this.client.player == null || this.car.isRemoved() || this.car.squaredDistanceTo(this.client.player) > 16 * 16) {
			close();
			return;
		}
		this.prevSpin = this.spin;
		if (!this.turning && ++this.idle > 30) {
			// Left alone, the car turns slowly on the floor
			this.spin += 0.6f;
		}
		if (this.shortFlash > 0) {
			this.shortFlash--;
		}
		if (this.awaiting > 0) {
			if (this.awaitRepair ? this.car.repairCost() == 0 : this.car.getFittedMods() != this.awaitMods || this.car.getFittedColor() != this.awaitColor) {
				this.awaiting = 0;
				click(GolfGti.CUSTOMS_BUY, 1f, 0.8f);
			} else if (--this.awaiting == 0) {
				click(GolfGti.CUSTOMS_DENY, 1f, 0.7f);
			}
		}
		preview();
	}

	@Override
	public void removed() {
		this.car.previewing = false;
		this.car.previewColor = -1;
		if (this.ambience != null) {
			this.ambience.end();
			this.ambience = null;
			click(GolfGti.CUSTOMS_CLOSE, 1f, 0.6f);
		}
	}

	// ------------------------------------------------------------------ input

	private int rowAt(double mouseX, double mouseY) {
		int x = 8;
		if (mouseX < x || mouseX >= x + panelWidth() || mouseY < listTop()) {
			return -1;
		}
		int row = (int) ((mouseY - listTop()) / ROW);
		return row < visibleRows() && this.scroll + row < rows() ? this.scroll + row : -1;
	}

	@Override
	public void mouseMoved(double mouseX, double mouseY) {
		int row = rowAt(mouseX, mouseY);
		if (row >= 0 && !this.turning) {
			select(row);
		}
	}

	@Override
	public boolean mouseClicked(double mouseX, double mouseY, int button) {
		if (button == 1) {
			back();
			return true;
		}
		int row = rowAt(mouseX, mouseY);
		if (row >= 0) {
			select(row);
			activate();
			return true;
		}
		if (mouseX >= 8 && mouseX < 8 + panelWidth() && mouseY >= 8 && mouseY < listTop() && !atTop()) {
			back();
			return true;
		}
		if (mouseX > 8 + panelWidth()) {
			this.turning = true;
			return true;
		}
		return super.mouseClicked(mouseX, mouseY, button);
	}

	@Override
	public boolean mouseReleased(double mouseX, double mouseY, int button) {
		this.turning = false;
		this.idle = 0;
		return super.mouseReleased(mouseX, mouseY, button);
	}

	@Override
	public boolean mouseDragged(double mouseX, double mouseY, int button, double deltaX, double deltaY) {
		if (this.turning) {
			this.spin += (float) deltaX * 0.9f;
			this.prevSpin = this.spin;
			return true;
		}
		return super.mouseDragged(mouseX, mouseY, button, deltaX, deltaY);
	}

	@Override
	public boolean mouseScrolled(double mouseX, double mouseY, double horizontalAmount, double verticalAmount) {
		if (mouseX < 8 + panelWidth()) {
			this.scroll = MathHelper.clamp(this.scroll - (int) Math.signum(verticalAmount), 0, Math.max(0, rows() - visibleRows()));
			int row = rowAt(mouseX, mouseY);
			if (row >= 0) {
				select(row);
			}
		} else {
			this.spin += (float) verticalAmount * 12f;
			this.idle = 0;
		}
		return true;
	}

	@Override
	public boolean keyPressed(int keyCode, int scanCode, int modifiers) {
		switch (keyCode) {
			case GLFW.GLFW_KEY_UP, GLFW.GLFW_KEY_W -> select(this.selected == 0 ? rows() - 1 : this.selected - 1);
			case GLFW.GLFW_KEY_DOWN, GLFW.GLFW_KEY_S -> select(this.selected == rows() - 1 ? 0 : this.selected + 1);
			case GLFW.GLFW_KEY_ENTER, GLFW.GLFW_KEY_KP_ENTER, GLFW.GLFW_KEY_SPACE -> activate();
			case GLFW.GLFW_KEY_ESCAPE, GLFW.GLFW_KEY_BACKSPACE -> back();
			case GLFW.GLFW_KEY_LEFT, GLFW.GLFW_KEY_A -> {
				this.spin -= 15f;
				this.idle = 0;
			}
			case GLFW.GLFW_KEY_RIGHT, GLFW.GLFW_KEY_D -> {
				this.spin += 15f;
				this.idle = 0;
			}
			default -> {
				return super.keyPressed(keyCode, scanCode, modifiers);
			}
		}
		return true;
	}

	// ------------------------------------------------------------------ drawing

	@Override
	public void renderBackground(DrawContext context, int mouseX, int mouseY, float delta) {
		// The workshop itself is the background
	}

	@Override
	public void render(DrawContext context, int mouseX, int mouseY, float delta) {
		// The backdrop is painted for 16:9; on other shapes it keeps its proportions and loses its edges
		float shape = (float) this.width / this.height;
		int regionW = shape >= 16f / 9f ? 960 : Math.round(540 * shape);
		int regionH = shape >= 16f / 9f ? Math.round(960 / shape) : 540;
		context.drawTexture(BACKDROP, 0, 0, this.width, this.height, (960 - regionW) * 0.62f, (540 - regionH) * 0.7f, regionW, regionH, 960, 540);

		int panel = panelWidth();
		float room = this.width - panel - 16;
		float scale = Math.min(room / 5.8f, this.height / 3.9f);
		drawCar(context, 8 + panel + 8 + room * 0.5f, this.height * 0.76f, scale, delta);

		MatrixStack matrices = context.getMatrices();
		matrices.push();
		// Over the car, whichever way it is turned
		matrices.translate(0f, 0f, 600f);
		drawList(context, panel);
		drawSheet(context, 8 + panel + 8);
		Text hint = Text.translatable("golfgti.customs.hint");
		if (this.width >= 560 && this.textRenderer.getWidth(hint) < room - 8) {
			context.drawCenteredTextWithShadow(this.textRenderer, hint, 8 + panel + 8 + (int) (room / 2), this.height - 48, GREY);
		}
		matrices.pop();
	}

	private void drawCar(DrawContext context, float x, float y, float scale, float delta) {
		if (this.client == null) {
			return;
		}
		MatrixStack matrices = context.getMatrices();
		matrices.push();
		matrices.translate(x, y, 300f);
		matrices.scale(scale, scale, -scale);
		matrices.multiply(RotationAxis.POSITIVE_Z.rotationDegrees(180f));
		matrices.multiply(RotationAxis.POSITIVE_X.rotationDegrees(-7f));
		// The renderer turns the car to its heading in the world; turn it back, then to where the floor has it
		float yaw = MathHelper.lerpAngleDegrees(delta, this.car.prevYaw, this.car.getYaw());
		matrices.multiply(RotationAxis.POSITIVE_Y.rotationDegrees(MathHelper.lerp(delta, this.prevSpin, this.spin) + yaw));
		DiffuseLighting.method_34742();
		EntityRenderDispatcher dispatcher = this.client.getEntityRenderDispatcher();
		dispatcher.setRenderShadows(false);
		RenderSystem.runAsFancy(() -> dispatcher.render(this.car, 0.0, 0.0, 0.0, 0f, delta, matrices, context.getVertexConsumers(), 0xF000F0));
		context.draw();
		dispatcher.setRenderShadows(true);
		matrices.pop();
		DiffuseLighting.enableGuiDepthLighting();
	}

	private void icon(DrawContext context, int index, int x, int y, int size) {
		context.drawTexture(ICONS, x, y, size, size, index % 8 * 32f, index / 8 * 32f, 32, 32, 256, 256);
	}

	private Text rowName(int row) {
		if (this.paints) {
			return Text.translatable("golfgti.customs.paint." + Tuning.PAINT_KEYS[row]);
		}
		if (this.presets) {
			return Text.translatable(preset(row).nameKey());
		}
		if (this.slot != null) {
			return Text.translatable(Tuning.optionKey(this.car.spec, this.slot, row));
		}
		return Text.translatable(row == 0 ? "golfgti.customs.slot.repair" : row == 1 ? "golfgti.customs.slot.paint" : row == 2 && lead() == 3 ? "golfgti.customs.slot.presets"
				: Tuning.nameKey(this.car.spec, this.slots[row - lead()]));
	}

	private void drawList(DrawContext context, int panel) {
		int x = 8;
		RenderSystem.enableBlend();
		// Header: the workshop's name, or the way back out of a slot
		context.drawTexture(SKIN, x, 8, panel, 40, 0f, 72f, 200, 40, 256, 256);
		if (atTop()) {
			MatrixStack matrices = context.getMatrices();
			matrices.push();
			matrices.translate(x + 8f, 14f, 0f);
			matrices.scale(1.5f, 1.5f, 1f);
			context.drawText(this.textRenderer, this.title, 0, 0, 0xFFFFFFFF, true);
			matrices.pop();
			context.drawText(this.textRenderer, this.car.getDisplayName(), x + 8, 31, 0xFF1A1A1C, false);
		} else {
			icon(context, ICON_BACK, x + 4, 14, 16);
			icon(context, this.paints ? ICON_PAINT : this.presets ? ICON_PRESET : 1 + this.slot.ordinal(), x + panel - 26, 12, 20);
			context.drawText(this.textRenderer, Text.translatable(this.paints ? "golfgti.customs.slot.paint" : this.presets ? "golfgti.customs.slot.presets"
					: Tuning.nameKey(this.car.spec, this.slot)), x + 24, 14, 0xFFFFFFFF, true);
			context.drawText(this.textRenderer, Text.translatable("golfgti.customs.back"), x + 24, 27, 0xFF1A1A1C, false);
		}

		int top = listTop();
		int visible = visibleRows();
		int fitted = this.paints ? fittedPaint() : this.slot != null ? this.slot.of(this.car.getFittedMods()) : -1;
		context.drawTexture(SKIN, x, top, panel, Math.min(visible, rows()) * ROW, 0f, 160f, 128, 96, 256, 256);
		for (int i = 0; i < visible && this.scroll + i < rows(); i++) {
			int row = this.scroll + i;
			int y = top + i * ROW;
			boolean picked = row == this.selected;
			boolean owned = this.presets ? fitted(row) : row == fitted;
			context.drawTexture(SKIN, x, y, panel, ROW, 0f, picked ? 24f : owned ? 48f : 0f, 200, 24, 256, 256);
			int ink = picked ? 0xFF141416 : WHITE;
			int textX = x + 8;
			if (atTop()) {
				icon(context, row == 0 ? ICON_REPAIR : row == 1 ? ICON_PAINT : row == 2 && lead() == 3 ? ICON_PRESET : 1 + this.slots[row - lead()].ordinal(), x + 4, y + 2, 16);
				textX = x + 25;
			} else if (this.paints) {
				context.fill(x + 6, y + 4, x + 18, y + 16, 0xFF000000 | Tuning.PAINTS[row]);
				context.drawTexture(SKIN, x + 4, y + 2, 16, 16, owned ? 16f : 0f, 144f, 16, 16, 256, 256);
				textX = x + 25;
			}
			context.drawText(this.textRenderer, rowName(row), textX, y + 6, ink, !picked);
			if (atTop() && row == 0) {
				// What it would cost to mend the car as it stands
				int price = this.car.repairCost();
				if (price == 0) {
					icon(context, ICON_TICK, x + panel - 20, y + 2, 16);
				} else {
					String label = Integer.toString(price);
					icon(context, ICON_EMERALD, x + panel - 20, y + 3, 14);
					context.drawText(this.textRenderer, label, x + panel - 22 - this.textRenderer.getWidth(label), y + 6,
							!free() && price > emeralds() ? (picked ? 0xFF7A0C0C : 0xFFFF5A4E) : ink, !picked);
				}
			} else if (atTop()) {
				context.drawText(this.textRenderer, "\u203A", x + panel - 10, y + 6, ink, !picked);
			} else if (owned) {
				icon(context, ICON_TICK, x + panel - 20, y + 2, 16);
			} else {
				int price = this.paints ? Tuning.PAINT_PRICE : this.presets ? presetPrice(row) : Tuning.price(this.car.spec, this.slot, row);
				String label = price == 0 ? "\u2014" : Integer.toString(price);
				boolean dear = !free() && price > emeralds();
				int right = x + panel - 6;
				if (price != 0) {
					icon(context, ICON_EMERALD, right - 14, y + 3, 14);
					right -= 16;
				}
				context.drawText(this.textRenderer, label, right - this.textRenderer.getWidth(label), y + 6,
						dear ? (picked ? 0xFF7A0C0C : 0xFFFF5A4E) : ink, !picked);
			}
		}
		// A rail down the side when the list runs on
		if (rows() > visible) {
			int railH = visible * ROW;
			int knob = Math.max(10, railH * visible / rows());
			int knobY = top + (railH - knob) * this.scroll / (rows() - visible);
			context.fill(x + panel, top, x + panel + 2, top + railH, 0x80101012);
			context.fill(x + panel, knobY, x + panel + 2, knobY + knob, ORANGE);
		}

		// The customer's purse
		int footY = this.height - 24;
		context.drawTexture(SKIN, x, footY, panel, 18, 0f, 0f, 200, 24, 256, 256);
		icon(context, ICON_EMERALD, x + 4, footY + 1, 16);
		boolean flash = this.shortFlash > 0 && this.shortFlash / 3 % 2 == 0;
		context.drawText(this.textRenderer, free() ? Text.translatable("golfgti.customs.free") : Text.translatable("golfgti.customs.emeralds", emeralds()),
				x + 24, footY + 5, flash ? 0xFFFF5A4E : WHITE, true);
		RenderSystem.disableBlend();
	}

	private void bar(DrawContext context, int x, int y, int width, float from, float to, float v) {
		int a = Math.round(width * from);
		int b = Math.round(width * to);
		if (b > a) {
			context.drawTexture(SKIN, x + a, y, b - a, 6, 120f * from, v, Math.max(1, Math.round(120 * (to - from))), 8, 256, 256);
		}
	}

	/** How the car would do on the road as it stands in the workshop, against how it does now: a strip along the floor. */
	private void drawSheet(DrawContext context, int left) {
		long now = this.car.getFittedMods();
		long then = this.car.previewMods;
		float[] have = Tuning.stats(this.car.spec, now);
		float[] get = Tuning.stats(this.car.spec, then);
		String[] names = {"speed", "acceleration", "braking", "handling", "offroad"};
		int w = this.width - left - 8;
		int h = 28;
		int y = this.height - h - 6;
		RenderSystem.enableBlend();
		context.drawTexture(SKIN, left, y, w, h, 0f, 160f, 128, 96, 256, 256);
		context.fill(left, y, left + w, y + 1, ORANGE);
		int cell = (w - 6) / have.length;
		for (int i = 0; i < have.length; i++) {
			int x = left + 6 + i * cell;
			int barW = cell - 6;
			// Long words in some languages are set a little smaller rather than run into the next bar
			Text name = Text.translatable("golfgti.customs.stat." + names[i]);
			float fit = Math.min(1f, (float) barW / Math.max(1, this.textRenderer.getWidth(name)));
			MatrixStack matrices = context.getMatrices();
			matrices.push();
			matrices.translate(x, y + 6 + (1f - fit) * 4f, 0f);
			matrices.scale(fit, fit, 1f);
			context.drawText(this.textRenderer, name, 0, 0, WHITE, true);
			matrices.pop();
			context.drawTexture(SKIN, x, y + 18, barW, 6, 0f, 112f, 120, 8, 256, 256);
			float low = Math.min(have[i], get[i]);
			float high = Math.max(have[i], get[i]);
			bar(context, x, y + 18, barW, 0f, low, 120f);
			if (high - low > 0.004f) {
				bar(context, x, y + 18, barW, low, high, get[i] > have[i] ? 128f : 136f);
			}
		}
		RenderSystem.disableBlend();
	}

	/** The workshop's hum, for as long as the order sheet is open. */
	private static final class Ambience extends MovingSoundInstance {
		Ambience() {
			super(GolfGti.CUSTOMS_AMBIENCE, SoundCategory.AMBIENT, SoundInstance.createRandom());
			this.repeat = true;
			this.repeatDelay = 0;
			this.volume = 0.01f;
			this.relative = true;
			this.attenuationType = SoundInstance.AttenuationType.NONE;
		}

		@Override
		public void tick() {
			this.volume = Math.min(0.5f, this.volume + 0.03f);
		}

		void end() {
			setDone();
		}
	}
}
