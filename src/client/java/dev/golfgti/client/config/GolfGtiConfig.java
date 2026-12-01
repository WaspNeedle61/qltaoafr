package dev.golfgti.client.config;

import com.google.gson.Gson;
import com.google.gson.GsonBuilder;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import net.fabricmc.loader.api.FabricLoader;
import net.minecraft.util.math.MathHelper;
import net.minecraft.util.math.random.Random;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/** Client-only settings, kept in {@code config/golfgti.json}. Edited through {@link GolfGtiSettingsScreen}. */
public final class GolfGtiConfig {
	private static final Logger LOGGER = LoggerFactory.getLogger("golfgti");
	private static final Gson GSON = new GsonBuilder().setPrettyPrinting().create();
	private static GolfGtiConfig instance;

	public enum Units {
		KMH, MPH
	}

	public enum Corner {
		BOTTOM_RIGHT, BOTTOM_LEFT, TOP_RIGHT, TOP_LEFT
	}

	public enum Mirrors {
		OFF, REDUCED, FULL
	}

	public enum Density {
		OFF(0f), LOW(0.35f), NORMAL(1f);

		private final float share;

		Density(float share) {
			this.share = share;
		}

		public float share() {
			return this.share;
		}

		/** Randomly thins out effects: true when this one should be shown. */
		public boolean keep(Random random) {
			return this.share >= 1f || this.share > 0f && random.nextFloat() < this.share;
		}
	}

	public enum KeyHelp {
		OFF, HOLD, TOGGLE
	}

	public Units units = Units.KMH;
	public boolean hud = true;
	/** Percent of the default cluster size. */
	public int hudScale = 100;
	public Corner hudCorner = Corner.BOTTOM_RIGHT;
	/** Percent of the default third-person camera distance. */
	public int thirdPersonDistance = 100;
	public boolean cameraRoll = true;
	public int vehicleVolume = 100;
	public int cabinVolume = 100;
	public int radioVolume = 100;
	public Mirrors mirrors = Mirrors.FULL;
	public Density skidMarks = Density.NORMAL;
	public Density particles = Density.NORMAL;
	public Density debris = Density.NORMAL;
	public boolean windscreenRain = true;
	public KeyHelp keyHelp = KeyHelp.HOLD;
	public boolean hints = true;
	/** How many times the first-drive hint has been shown. */
	public int hintsShown = 0;

	private GolfGtiConfig() {
	}

	public static GolfGtiConfig get() {
		if (instance == null) {
			instance = load();
		}
		return instance;
	}

	private static Path file() {
		return FabricLoader.getInstance().getConfigDir().resolve("golfgti.json");
	}

	private static GolfGtiConfig load() {
		Path path = file();
		GolfGtiConfig loaded = null;
		if (Files.isRegularFile(path)) {
			try {
				loaded = GSON.fromJson(Files.readString(path), GolfGtiConfig.class);
			} catch (IOException | RuntimeException e) {
				LOGGER.warn("Could not read {}, using defaults", path, e);
			}
		}
		if (loaded == null) {
			loaded = new GolfGtiConfig();
		}
		loaded.sanitize();
		return loaded;
	}

	/** A hand-edited file may hold nonsense: put every value back in range. */
	private void sanitize() {
		if (this.units == null) {
			this.units = Units.KMH;
		}
		if (this.hudCorner == null) {
			this.hudCorner = Corner.BOTTOM_RIGHT;
		}
		if (this.mirrors == null) {
			this.mirrors = Mirrors.FULL;
		}
		if (this.skidMarks == null) {
			this.skidMarks = Density.NORMAL;
		}
		if (this.particles == null) {
			this.particles = Density.NORMAL;
		}
		if (this.debris == null) {
			this.debris = Density.NORMAL;
		}
		if (this.keyHelp == null) {
			this.keyHelp = KeyHelp.HOLD;
		}
		this.hudScale = MathHelper.clamp(this.hudScale, 50, 150);
		this.thirdPersonDistance = MathHelper.clamp(this.thirdPersonDistance, 50, 150);
		this.vehicleVolume = MathHelper.clamp(this.vehicleVolume, 0, 100);
		this.cabinVolume = MathHelper.clamp(this.cabinVolume, 0, 100);
		this.radioVolume = MathHelper.clamp(this.radioVolume, 0, 100);
		this.hintsShown = Math.max(0, this.hintsShown);
	}

	public void save() {
		sanitize();
		try {
			Files.createDirectories(file().getParent());
			Files.writeString(file(), GSON.toJson(this));
		} catch (IOException e) {
			LOGGER.warn("Could not write {}", file(), e);
		}
	}
}
