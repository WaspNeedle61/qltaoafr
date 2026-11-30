package dev.golfgti.client.radio;

import java.io.BufferedInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ConcurrentHashMap;
import net.minecraft.util.Util;
import java.util.Locale;
import java.util.stream.Stream;
import javax.sound.sampled.AudioFormat;
import javax.sound.sampled.AudioInputStream;
import javax.sound.sampled.AudioSystem;
import javax.sound.sampled.UnsupportedAudioFileException;
import net.fabricmc.loader.api.FabricLoader;
import net.minecraft.client.sound.AudioStream;
import net.minecraft.client.sound.OggAudioStream;
import org.lwjgl.BufferUtils;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * The player's own music for the head unit: every .ogg (Vorbis), .mp3 and .wav file in the "golfgti/tracks" folder of
 * the game directory. Tracks are identified by file name, which is all that is shared with other players.
 */
public final class TrackLibrary {
	private static final Logger LOGGER = LoggerFactory.getLogger("golfgti");
	private static List<String> tracks = List.of();

	private TrackLibrary() {
	}

	public static Path folder() {
		return FabricLoader.getInstance().getGameDir().resolve("golfgti").resolve("tracks");
	}

	private static boolean isTrack(String name) {
		String lower = name.toLowerCase(Locale.ROOT);
		return lower.endsWith(".ogg") || lower.endsWith(".wav") || lower.endsWith(".mp3");
	}

	/** The folder that tracks received from other players are kept in; it is a playlist like any other. */
	public static final String SHARED = "shared";

	/**
	 * Reads the folder again, creating it if need be, and returns the tracks in alphabetical order: file names,
	 * and for those in a folder of their own (a playlist) the folder, a slash and the file name.
	 */
	public static List<String> rescan() {
		List<String> found = new ArrayList<>();
		try {
			Files.createDirectories(folder());
			try (Stream<Path> files = Files.walk(folder(), 2)) {
				files.filter(Files::isRegularFile).filter(file -> isTrack(file.getFileName().toString()))
						.map(file -> folder().relativize(file).toString().replace('\\', '/')).forEach(found::add);
			}
		} catch (IOException e) {
			LOGGER.warn("Could not read the tracks folder {}", folder(), e);
		}
		found.sort(String.CASE_INSENSITIVE_ORDER);
		tracks = List.copyOf(found);
		return tracks;
	}

	public static List<String> tracks() {
		return tracks;
	}

	/** The file for a track name received from the server, or null if this computer does not have it. */
	public static Path find(String name) {
		if (!isSafe(name)) {
			return null;
		}
		Path file = folder().resolve(name);
		if (Files.isRegularFile(file)) {
			return file;
		}
		// Somebody else's track, which they may keep in a playlist of their own
		file = folder().resolve(SHARED).resolve(fileName(name));
		return Files.isRegularFile(file) ? file : null;
	}

	/** Whether a track name from elsewhere can be used as a path under the tracks folder. */
	public static boolean isSafe(String name) {
		return !name.isEmpty() && isTrack(name) && name.indexOf('/') == name.lastIndexOf('/') && !name.startsWith("/") && !name.contains("\\")
				&& !name.contains("..") && !name.contains(":") && name.chars().noneMatch(Character::isISOControl);
	}

	/** The playlist a track is in: its folder, or the empty string for the tracks folder itself. */
	public static String playlist(String track) {
		int slash = track.indexOf('/');
		return slash < 0 ? "" : track.substring(0, slash);
	}

	public static String fileName(String track) {
		return track.substring(track.indexOf('/') + 1);
	}

	/** The playlists there are tracks in, the tracks folder itself (the empty string) first. */
	public static List<String> playlists() {
		List<String> lists = new ArrayList<>();
		lists.add("");
		for (String track : tracks) {
			if (!lists.contains(playlist(track))) {
				lists.add(playlist(track));
			}
		}
		return lists;
	}

	public static List<String> tracks(String playlist) {
		return tracks.stream().filter(track -> playlist(track).equals(playlist)).toList();
	}

	/**
	 * The track after (step 1) or before (step -1) the given one in its playlist, wrapping round, or any other one
	 * of them when shuffling; null if there are no tracks.
	 */
	public static String neighbour(String current, int step, boolean shuffle) {
		List<String> list = tracks(playlist(current));
		if (list.isEmpty()) {
			list = tracks;
		}
		if (list.isEmpty()) {
			return null;
		}
		int index = list.indexOf(current);
		if (shuffle && list.size() > 1) {
			int other = RANDOM.nextInt(list.size() - (index < 0 ? 0 : 1));
			return list.get(index >= 0 && other >= index ? other + 1 : other);
		}
		if (index < 0) {
			return list.get(step > 0 ? 0 : list.size() - 1);
		}
		return list.get(Math.floorMod(index + step, list.size()));
	}

	private static final java.util.Random RANDOM = new java.util.Random();

	/** File name without its folder and extension, with underscores read as spaces. */
	public static String displayName(String track) {
		String name = fileName(track);
		int dot = name.lastIndexOf('.');
		return (dot > 0 ? name.substring(0, dot) : name).replace('_', ' ');
	}

	public static AudioStream open(Path file) throws IOException {
		InputStream in = new BufferedInputStream(Files.newInputStream(file));
		try {
			String lower = file.getFileName().toString().toLowerCase(Locale.ROOT);
			if (lower.endsWith(".mp3")) {
				return new Mp3Stream(in);
			}
			if (lower.endsWith(".wav")) {
				return new WavStream(in);
			}
			return new OggAudioStream(in);
		} catch (IOException | RuntimeException e) {
			in.close();
			throw e;
		}
	}

	/** Opens a track and runs it forward to a position in seconds. Returns how much audio that passed over, in seconds. */
	public static AudioStream open(Path file, float seconds) throws IOException {
		AudioStream stream = open(file);
		skip(stream, seconds);
		return stream;
	}

	private static float skip(AudioStream stream, float seconds) throws IOException {
		AudioFormat format = stream.getFormat();
		float bytesPerSecond = format.getSampleRate() * format.getFrameSize();
		long left = (long) (seconds * bytesPerSecond);
		long passed = 0;
		while (left > 0) {
			ByteBuffer chunk = stream.read((int) Math.min(left + format.getFrameSize(), 65536));
			if (chunk == null || !chunk.hasRemaining()) {
				break;
			}
			left -= chunk.remaining();
			passed += chunk.remaining();
		}
		return passed / bytesPerSecond;
	}

	private static final Map<Path, Float> DURATIONS = new ConcurrentHashMap<>();

	/**
	 * How long a track is, in seconds. The first time it is asked for it is measured in the background, by
	 * decoding the file from end to end; until that is done, and for a file that cannot be read, the answer is 0.
	 */
	public static float duration(Path file) {
		Float known = DURATIONS.putIfAbsent(file, 0f);
		if (known == null) {
			CompletableFuture.runAsync(() -> {
				try (AudioStream stream = open(file)) {
					DURATIONS.put(file, skip(stream, 36000f));
				} catch (IOException | RuntimeException e) {
					LOGGER.warn("Could not measure {}", file, e);
				}
			}, Util.getMainWorkerExecutor());
			return 0f;
		}
		return known;
	}

	/** A file has been written or replaced: what was known about the one of that name no longer holds. */
	public static void forget(Path file) {
		DURATIONS.remove(file);
	}

	/** Uncompressed audio, converted to the 16-bit samples the sound engine takes. */
	private static final class WavStream implements AudioStream {
		private final AudioInputStream pcm;
		private final AudioFormat format;

		WavStream(InputStream in) throws IOException {
			try {
				AudioInputStream source = AudioSystem.getAudioInputStream(in);
				AudioFormat from = source.getFormat();
				this.format = new AudioFormat(AudioFormat.Encoding.PCM_SIGNED, from.getSampleRate(), 16, from.getChannels(),
						from.getChannels() * 2, from.getSampleRate(), false);
				this.pcm = AudioSystem.getAudioInputStream(this.format, source);
			} catch (UnsupportedAudioFileException | IllegalArgumentException e) {
				throw new IOException("Unsupported audio file", e);
			}
		}

		@Override
		public AudioFormat getFormat() {
			return this.format;
		}

		@Override
		public ByteBuffer read(int size) throws IOException {
			byte[] chunk = new byte[size - size % this.format.getFrameSize()];
			int filled = 0;
			while (filled < chunk.length) {
				int got = this.pcm.read(chunk, filled, chunk.length - filled);
				if (got < 0) {
					break;
				}
				filled += got;
			}
			if (filled == 0) {
				return null;
			}
			ByteBuffer buffer = BufferUtils.createByteBuffer(filled);
			buffer.put(chunk, 0, filled);
			buffer.flip();
			return buffer;
		}

		@Override
		public void close() throws IOException {
			this.pcm.close();
		}
	}
}
