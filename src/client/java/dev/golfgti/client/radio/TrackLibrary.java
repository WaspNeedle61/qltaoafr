package dev.golfgti.client.radio;

import java.io.BufferedInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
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

	/** Reads the folder again, creating it if need be, and returns the track file names in alphabetical order. */
	public static List<String> rescan() {
		List<String> found = new ArrayList<>();
		try {
			Files.createDirectories(folder());
			try (Stream<Path> files = Files.list(folder())) {
				files.filter(Files::isRegularFile).map(file -> file.getFileName().toString()).filter(TrackLibrary::isTrack).forEach(found::add);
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
		if (name.isEmpty() || !isTrack(name) || name.contains("/") || name.contains("\\") || name.contains("..")) {
			return null;
		}
		Path file = folder().resolve(name);
		return Files.isRegularFile(file) ? file : null;
	}

	/** The track after (step 1) or before (step -1) the given one, wrapping round; null if there are no tracks. */
	public static String neighbour(String current, int step) {
		if (tracks.isEmpty()) {
			return null;
		}
		int index = tracks.indexOf(current);
		if (index < 0) {
			return tracks.get(step > 0 ? 0 : tracks.size() - 1);
		}
		return tracks.get(Math.floorMod(index + step, tracks.size()));
	}

	/** File name without its extension, with underscores read as spaces. */
	public static String displayName(String track) {
		int dot = track.lastIndexOf('.');
		return (dot > 0 ? track.substring(0, dot) : track).replace('_', ' ');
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
