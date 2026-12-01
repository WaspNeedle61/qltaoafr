package dev.golfgti.client.config;

import com.mojang.serialization.Codec;
import java.util.List;
import java.util.function.Consumer;
import net.minecraft.client.MinecraftClient;
import net.minecraft.client.gui.screen.Screen;
import net.minecraft.client.gui.screen.option.GameOptionsScreen;
import net.minecraft.client.option.GameOptions;
import net.minecraft.client.option.SimpleOption;
import net.minecraft.text.Text;

/** The mod's settings, in the same list layout as the game's own option screens. Saved when the screen closes. */
public final class GolfGtiSettingsScreen extends GameOptionsScreen {
	public GolfGtiSettingsScreen(Screen parent) {
		super(parent, MinecraftClient.getInstance().options, Text.translatable("golfgti.settings.title"));
	}

	@Override
	protected void addOptions() {
		GolfGtiConfig c = GolfGtiConfig.get();
		this.body.addAll(
				choice("units", GolfGtiConfig.Units.values(), c.units, v -> c.units = v),
				toggle("hud", c.hud, v -> c.hud = v),
				percent("hud_scale", 50, 150, c.hudScale, v -> c.hudScale = v),
				choice("hud_corner", GolfGtiConfig.Corner.values(), c.hudCorner, v -> c.hudCorner = v),
				percent("third_person_distance", 50, 150, c.thirdPersonDistance, v -> c.thirdPersonDistance = v),
				toggle("camera_roll", c.cameraRoll, v -> c.cameraRoll = v),
				percent("vehicle_volume", 0, 100, c.vehicleVolume, v -> c.vehicleVolume = v),
				percent("cabin_volume", 0, 100, c.cabinVolume, v -> c.cabinVolume = v),
				percent("radio_volume", 0, 100, c.radioVolume, v -> c.radioVolume = v),
				choice("mirrors", GolfGtiConfig.Mirrors.values(), c.mirrors, v -> c.mirrors = v),
				choice("skid_marks", GolfGtiConfig.Density.values(), c.skidMarks, v -> c.skidMarks = v),
				choice("particles", GolfGtiConfig.Density.values(), c.particles, v -> c.particles = v),
				choice("debris", GolfGtiConfig.Density.values(), c.debris, v -> c.debris = v),
				toggle("windscreen_rain", c.windscreenRain, v -> c.windscreenRain = v),
				choice("key_help", GolfGtiConfig.KeyHelp.values(), c.keyHelp, v -> c.keyHelp = v),
				toggle("hints", c.hints, v -> c.hints = v));
	}

	@Override
	public void removed() {
		super.removed();
		GolfGtiConfig.get().save();
	}

	private static SimpleOption<Boolean> toggle(String name, boolean value, Consumer<Boolean> setter) {
		return SimpleOption.ofBoolean("golfgti.settings." + name, SimpleOption.constantTooltip(Text.translatable("golfgti.settings." + name + ".tooltip")),
				value, setter);
	}

	private static SimpleOption<Integer> percent(String name, int min, int max, int value, Consumer<Integer> setter) {
		return new SimpleOption<>("golfgti.settings." + name, SimpleOption.constantTooltip(Text.translatable("golfgti.settings." + name + ".tooltip")),
				(label, v) -> GameOptions.getGenericValueText(label, Text.literal(v + "%")),
				new SimpleOption.ValidatingIntSliderCallbacks(min, max), value, setter);
	}

	private static <E extends Enum<E>> SimpleOption<E> choice(String name, E[] values, E value, Consumer<E> setter) {
		Codec<E> codec = Codec.STRING.xmap(s -> {
			for (E candidate : values) {
				if (candidate.name().equals(s)) {
					return candidate;
				}
			}
			return values[0];
		}, Enum::name);
		return new SimpleOption<>("golfgti.settings." + name, SimpleOption.constantTooltip(Text.translatable("golfgti.settings." + name + ".tooltip")),
				(label, v) -> GameOptions.getGenericValueText(label, Text.translatable("golfgti.settings." + name + "." + v.name().toLowerCase(java.util.Locale.ROOT))),
				new SimpleOption.PotentialValuesBasedCallbacks<>(List.of(values), codec), value, setter);
	}
}
