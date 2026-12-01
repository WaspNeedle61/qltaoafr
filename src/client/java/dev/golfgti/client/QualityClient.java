package dev.golfgti.client;

import dev.golfgti.client.config.GolfGtiConfig;
import dev.golfgti.client.config.GolfGtiSettingsScreen;
import dev.golfgti.client.manual.ManualScreen;
import dev.golfgti.entity.GolfEntity;
import dev.golfgti.entity.VehicleSpec;
import dev.golfgti.item.ManualItem;
import java.util.ArrayList;
import java.util.List;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;
import net.fabricmc.fabric.api.client.keybinding.v1.KeyBindingHelper;
import net.fabricmc.fabric.api.client.rendering.v1.HudRenderCallback;
import net.minecraft.client.MinecraftClient;
import net.minecraft.client.font.TextRenderer;
import net.minecraft.client.gui.DrawContext;
import net.minecraft.client.option.KeyBinding;
import net.minecraft.client.render.RenderTickCounter;
import net.minecraft.client.util.InputUtil;
import net.minecraft.text.Text;
import org.lwjgl.glfw.GLFW;

/**
 * Settings screen, owner's manual and the key help overlay: their key bindings, the overlay itself and the hint shown
 * on the first drives. Everything here is read live from the key bindings, so a rebound or newly added key shows up.
 */
public final class QualityClient {
	private static final String CATEGORY = "key.categories.golfgti";
	private static final String PREFIX = "key.golfgti.";
	private static final int HINT_DELAY = 100;
	private static final int HINT_LIMIT = 3;

	private static KeyBinding help;
	private static KeyBinding manual;
	private static KeyBinding settings;

	private static boolean helpShown;
	private static boolean wasRiding;
	private static int ridingTicks;

	private QualityClient() {
	}

	public static void register() {
		help = KeyBindingHelper.registerKeyBinding(new KeyBinding(PREFIX + "key_help", InputUtil.Type.KEYSYM, GLFW.GLFW_KEY_F6, CATEGORY));
		manual = KeyBindingHelper.registerKeyBinding(new KeyBinding(PREFIX + "manual", InputUtil.Type.KEYSYM, GLFW.GLFW_KEY_F7, CATEGORY));
		settings = KeyBindingHelper.registerKeyBinding(new KeyBinding(PREFIX + "settings", InputUtil.Type.KEYSYM, GLFW.GLFW_KEY_F8, CATEGORY));
		ManualItem.clientOpen = () -> MinecraftClient.getInstance().setScreen(new ManualScreen(null));
		ClientTickEvents.END_CLIENT_TICK.register(QualityClient::tick);
		HudRenderCallback.EVENT.register(QualityClient::renderHelp);
	}

	private static void tick(MinecraftClient client) {
		GolfGtiConfig config = GolfGtiConfig.get();
		while (manual.wasPressed()) {
			if (client.currentScreen == null) {
				client.setScreen(new ManualScreen(null));
			}
		}
		while (settings.wasPressed()) {
			if (client.currentScreen == null) {
				client.setScreen(new GolfGtiSettingsScreen(null));
			}
		}
		switch (config.keyHelp) {
			case HOLD -> {
				helpShown = client.currentScreen == null && help.isPressed();
				while (help.wasPressed()) {
				}
			}
			case TOGGLE -> {
				while (help.wasPressed()) {
					helpShown = !helpShown;
				}
				helpShown &= client.currentScreen == null;
			}
			default -> {
				helpShown = false;
				while (help.wasPressed()) {
				}
			}
		}
		firstDriveHint(client, config);
	}

	/** On the first few drives, a few seconds in, says where the help is; the cluster's own hint comes first. */
	private static void firstDriveHint(MinecraftClient client, GolfGtiConfig config) {
		boolean riding = client.player != null && client.player.getVehicle() instanceof GolfEntity;
		if (!riding) {
			wasRiding = false;
			ridingTicks = 0;
			return;
		}
		if (!wasRiding) {
			wasRiding = true;
			ridingTicks = 0;
		}
		if (++ridingTicks == HINT_DELAY && config.hints && config.hintsShown < HINT_LIMIT && config.keyHelp != GolfGtiConfig.KeyHelp.OFF) {
			config.hintsShown++;
			config.save();
			client.inGameHud.setOverlayMessage(Text.translatable("golfgti.hint.key_help", help.getBoundKeyLocalizedText(), manual.getBoundKeyLocalizedText()), false);
		}
	}

	private record Row(Text label, Text key) {
	}

	private static void renderHelp(DrawContext context, RenderTickCounter tickCounter) {
		MinecraftClient client = MinecraftClient.getInstance();
		if (!helpShown || client.player == null || client.options.hudHidden) {
			return;
		}
		GolfEntity car = client.player.getVehicle() instanceof GolfEntity c ? c : null;
		List<Row> rows = rows(client, car);
		TextRenderer font = client.textRenderer;
		int lineHeight = font.fontHeight + 3;
		int available = Math.max(4, (context.getScaledWindowHeight() - 40) / lineHeight);
		int columns = (rows.size() + available - 1) / available;
		int perColumn = (rows.size() + columns - 1) / columns;
		int labelWidth = 0;
		int keyWidth = 0;
		for (Row row : rows) {
			labelWidth = Math.max(labelWidth, font.getWidth(row.label()));
			keyWidth = Math.max(keyWidth, font.getWidth(row.key()));
		}
		int columnWidth = labelWidth + keyWidth + 18;
		Text title = car != null ? Text.translatable("golfgti.help.title_in", car.getType().getName()) : Text.translatable("golfgti.help.title");
		int width = Math.max(columns * columnWidth + 8, font.getWidth(title) + 16);
		int height = perColumn * lineHeight + font.fontHeight + 16;
		int x = (context.getScaledWindowWidth() - width) / 2;
		int y = Math.max(4, (context.getScaledWindowHeight() - height) / 2);
		context.fill(x, y, x + width, y + height, 0xC0101012);
		context.drawBorder(x, y, width, height, 0xFF4A4A50);
		context.drawCenteredTextWithShadow(font, title, x + width / 2, y + 5, 0xFFFFB84A);
		for (int i = 0; i < rows.size(); i++) {
			int column = i / perColumn;
			int cx = x + 8 + column * columnWidth;
			int cy = y + font.fontHeight + 12 + (i % perColumn) * lineHeight;
			context.drawTextWithShadow(font, rows.get(i).label(), cx, cy, 0xFFE8E8E0);
			context.drawTextWithShadow(font, rows.get(i).key(), cx + columnWidth - 10 - font.getWidth(rows.get(i).key()), cy, 0xFFFFB84A);
		}
	}

	private static List<Row> rows(MinecraftClient client, GolfEntity car) {
		List<Row> rows = new ArrayList<>();
		if (car != null) {
			rows.add(new Row(Text.translatable("golfgti.help.throttle"), client.options.forwardKey.getBoundKeyLocalizedText()));
			rows.add(new Row(Text.translatable("golfgti.help.brake"), client.options.backKey.getBoundKeyLocalizedText()));
			rows.add(new Row(Text.translatable("golfgti.help.steer_left"), client.options.leftKey.getBoundKeyLocalizedText()));
			rows.add(new Row(Text.translatable("golfgti.help.steer_right"), client.options.rightKey.getBoundKeyLocalizedText()));
			rows.add(new Row(Text.translatable("golfgti.help.handbrake"), client.options.jumpKey.getBoundKeyLocalizedText()));
		}
		for (KeyBinding binding : client.options.allKeys) {
			String name = binding.getTranslationKey();
			if (!name.startsWith(PREFIX) || car != null && !fits(name.substring(PREFIX.length()), car.spec)) {
				continue;
			}
			rows.add(new Row(label(name, car), binding.getBoundKeyLocalizedText()));
		}
		return rows;
	}

	/** Keys that only make sense on some vehicles; every other key, including any added later, is always listed. */
	private static boolean fits(String name, VehicleSpec spec) {
		return !name.equals("tool") || spec.tool != VehicleSpec.TOOL_NONE;
	}

	private static Text label(String translationKey, GolfEntity car) {
		if (car != null && translationKey.equals(PREFIX + "tool")) {
			return Text.translatable(car.spec.tool == VehicleSpec.TOOL_BLADE ? "golfgti.help.tool_blade" : "golfgti.help.tool_tipper");
		}
		return Text.translatable(translationKey);
	}
}
