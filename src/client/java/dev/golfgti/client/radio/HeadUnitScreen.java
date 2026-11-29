package dev.golfgti.client.radio;

import dev.golfgti.entity.GolfEntity;
import java.util.List;
import net.minecraft.client.gui.DrawContext;
import net.minecraft.client.gui.screen.Screen;
import net.minecraft.client.gui.widget.ButtonWidget;
import net.minecraft.text.Text;
import net.minecraft.util.Util;
import net.minecraft.util.math.MathHelper;

/**
 * The head unit's front panel: an amber display, transport and volume keys, and the list of the player's own
 * tracks. Everything it does goes through the server, so the other occupants hear the same thing.
 */
public class HeadUnitScreen extends Screen {
	private static final int WIDTH = 264;
	private static final int HEIGHT = 190;
	private static final int ROW = 12;
	private static final int ROWS = 6;
	private static final int AMBER = 0xFFFFB84A;
	private static final int AMBER_DIM = 0xFF7A5520;

	private final GolfEntity car;
	private List<String> tracks = List.of();
	private int scroll;
	private int left;
	private int top;

	public HeadUnitScreen(GolfEntity car) {
		super(Text.translatable("screen.golfgti.head_unit"));
		this.car = car;
	}

	@Override
	protected void init() {
		this.left = (this.width - WIDTH) / 2;
		this.top = (this.height - HEIGHT) / 2;
		this.tracks = TrackLibrary.rescan();
		int y = this.top + 56;
		addDrawableChild(ButtonWidget.builder(Text.literal("<<"), button -> step(-1)).dimensions(this.left + 12, y, 36, 18).build());
		addDrawableChild(ButtonWidget.builder(Text.literal("\u25B6 / \u25A0"), button -> playOrStop()).dimensions(this.left + 52, y, 52, 18).build());
		addDrawableChild(ButtonWidget.builder(Text.literal(">>"), button -> step(1)).dimensions(this.left + 108, y, 36, 18).build());
		addDrawableChild(ButtonWidget.builder(Text.literal("\u2212"), button -> volume(-1)).dimensions(this.left + 176, y, 36, 18).build());
		addDrawableChild(ButtonWidget.builder(Text.literal("+"), button -> volume(1)).dimensions(this.left + 216, y, 36, 18).build());
		int bottom = this.top + HEIGHT - 26;
		addDrawableChild(ButtonWidget.builder(Text.translatable("golfgti.radio.open_folder"), button -> Util.getOperatingSystem().open(TrackLibrary.folder().toFile()))
				.dimensions(this.left + 12, bottom, 150, 18).build());
		addDrawableChild(ButtonWidget.builder(Text.translatable("golfgti.radio.rescan"), button -> {
			this.tracks = TrackLibrary.rescan();
			this.scroll = 0;
		}).dimensions(this.left + 166, bottom, 86, 18).build());
	}

	private void play(String track) {
		RadioPlayer.send(track, this.car.getRadioVolume(), true);
	}

	private void playOrStop() {
		if (!this.car.getRadioTrack().isEmpty()) {
			RadioPlayer.send("", this.car.getRadioVolume(), false);
		} else if (!this.tracks.isEmpty()) {
			play(this.tracks.get(0));
		}
	}

	private void step(int direction) {
		String next = TrackLibrary.neighbour(this.car.getRadioTrack(), direction);
		if (next != null) {
			play(next);
		}
	}

	private void volume(int change) {
		RadioPlayer.send(this.car.getRadioTrack(), MathHelper.clamp(this.car.getRadioVolume() + change, 0, GolfEntity.RADIO_MAX_VOLUME), false);
	}

	@Override
	public void tick() {
		if (this.client == null || this.client.player == null || this.client.player.getVehicle() != this.car) {
			close();
		}
	}

	private int listTop() {
		return this.top + 82;
	}

	@Override
	public boolean mouseClicked(double mouseX, double mouseY, int button) {
		if (button == 0 && mouseX >= this.left + 12 && mouseX < this.left + WIDTH - 12 && mouseY >= listTop() && mouseY < listTop() + ROWS * ROW) {
			int index = this.scroll + (int) ((mouseY - listTop()) / ROW);
			if (index < this.tracks.size()) {
				play(this.tracks.get(index));
				return true;
			}
		}
		return super.mouseClicked(mouseX, mouseY, button);
	}

	@Override
	public boolean mouseScrolled(double mouseX, double mouseY, double horizontalAmount, double verticalAmount) {
		this.scroll = MathHelper.clamp(this.scroll - (int) Math.signum(verticalAmount), 0, Math.max(0, this.tracks.size() - ROWS));
		return true;
	}

	@Override
	public void renderBackground(DrawContext context, int mouseX, int mouseY, float delta) {
		super.renderBackground(context, mouseX, mouseY, delta);
		// Faceplate, display window and track list well
		context.fill(this.left, this.top, this.left + WIDTH, this.top + HEIGHT, 0xFF17171A);
		context.drawBorder(this.left, this.top, WIDTH, HEIGHT, 0xFF4A4A50);
		context.fill(this.left + 12, this.top + 12, this.left + WIDTH - 12, this.top + 50, 0xFF1C1206);
		context.drawBorder(this.left + 12, this.top + 12, WIDTH - 24, 38, 0xFF000000);
		context.fill(this.left + 12, listTop() - 2, this.left + WIDTH - 12, listTop() + ROWS * ROW + 2, 0xFF0C0C0E);
	}

	@Override
	public void render(DrawContext context, int mouseX, int mouseY, float delta) {
		super.render(context, mouseX, mouseY, delta);
		String playing = this.car.getRadioTrack();
		int inner = WIDTH - 32;

		// Display: what is playing, and the volume as a row of bars
		Text line;
		if (playing.isEmpty()) {
			line = Text.translatable("golfgti.radio.stopped");
		} else if (TrackLibrary.find(playing) == null) {
			line = Text.translatable("golfgti.radio.missing", TrackLibrary.displayName(playing));
		} else {
			line = Text.translatable("golfgti.radio.now_playing", TrackLibrary.displayName(playing));
		}
		context.drawText(this.textRenderer, this.textRenderer.trimToWidth(line.getString(), inner), this.left + 16, this.top + 17, AMBER, false);
		context.drawText(this.textRenderer, Text.translatable("golfgti.radio.volume"), this.left + 16, this.top + 35, AMBER, false);
		int bars = this.left + 16 + this.textRenderer.getWidth(Text.translatable("golfgti.radio.volume")) + 6;
		for (int i = 0; i < GolfEntity.RADIO_MAX_VOLUME; i++) {
			context.fill(bars + i * 6, this.top + 35, bars + i * 6 + 4, this.top + 43, i < this.car.getRadioVolume() ? AMBER : AMBER_DIM);
		}
		if (!this.tracks.isEmpty()) {
			int index = this.tracks.indexOf(playing);
			String count = (index < 0 ? "--" : Integer.toString(index + 1)) + "/" + this.tracks.size();
			context.drawText(this.textRenderer, count, this.left + WIDTH - 16 - this.textRenderer.getWidth(count), this.top + 35, AMBER, false);
		}

		if (this.tracks.isEmpty()) {
			context.drawCenteredTextWithShadow(this.textRenderer, Text.translatable("golfgti.radio.no_tracks"), this.left + WIDTH / 2, listTop() + 14, 0xFFB0B0B8);
			context.drawTextWrapped(this.textRenderer, Text.translatable("golfgti.radio.hint"), this.left + 18, listTop() + 30, inner, 0xFF808088);
			return;
		}
		for (int row = 0; row < ROWS && this.scroll + row < this.tracks.size(); row++) {
			String track = this.tracks.get(this.scroll + row);
			int y = listTop() + row * ROW;
			boolean hovered = mouseX >= this.left + 12 && mouseX < this.left + WIDTH - 12 && mouseY >= y && mouseY < y + ROW;
			if (hovered) {
				context.fill(this.left + 13, y, this.left + WIDTH - 13, y + ROW, 0xFF26262C);
			}
			boolean current = track.equals(playing);
			String name = this.textRenderer.trimToWidth((current ? "\u25B6 " : "") + TrackLibrary.displayName(track), inner);
			context.drawText(this.textRenderer, name, this.left + 16, y + 2, current ? AMBER : hovered ? 0xFFFFFFFF : 0xFFB0B0B8, false);
		}
		if (this.tracks.size() > ROWS) {
			// Scroll position
			int span = ROWS * ROW;
			int thumb = Math.max(8, span * ROWS / this.tracks.size());
			int offset = (span - thumb) * this.scroll / (this.tracks.size() - ROWS);
			context.fill(this.left + WIDTH - 15, listTop() + offset, this.left + WIDTH - 13, listTop() + offset + thumb, 0xFF6A6A72);
		}
	}

	@Override
	public boolean shouldPause() {
		return false;
	}
}
