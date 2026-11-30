package dev.golfgti.client.radio;

import java.io.IOException;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import javax.sound.sampled.AudioFormat;
import javazoom.jl.decoder.Bitstream;
import javazoom.jl.decoder.BitstreamException;
import javazoom.jl.decoder.Decoder;
import javazoom.jl.decoder.DecoderException;
import javazoom.jl.decoder.Header;
import javazoom.jl.decoder.SampleBuffer;
import net.minecraft.client.sound.AudioStream;
import org.lwjgl.BufferUtils;

/** An MP3 file decoded frame by frame, as it plays, into the 16-bit samples the sound engine takes. */
final class Mp3Stream implements AudioStream {
	/** A damaged file may have a few frames that will not decode; more than this in a row and the track ends. */
	private static final int MAX_BAD_FRAMES = 8;

	private final InputStream in;
	private final Bitstream bits;
	private final Decoder decoder = new Decoder();
	private final AudioFormat format;
	private short[] frame;
	private int frameLength;
	private int framePos;

	Mp3Stream(InputStream in) throws IOException {
		this.in = in;
		this.bits = new Bitstream(in);
		if (!nextFrame()) {
			throw new IOException("No MP3 audio in the file");
		}
		int channels = this.decoder.getOutputChannels();
		float rate = this.decoder.getOutputFrequency();
		this.format = new AudioFormat(AudioFormat.Encoding.PCM_SIGNED, rate, 16, channels, channels * 2, rate, false);
	}

	private boolean nextFrame() throws IOException {
		for (int bad = 0; bad <= MAX_BAD_FRAMES; bad++) {
			try {
				Header header = this.bits.readFrame();
				if (header == null) {
					return false;
				}
				try {
					SampleBuffer out = (SampleBuffer) this.decoder.decodeFrame(header, this.bits);
					this.frame = out.getBuffer();
					this.frameLength = out.getBufferLength();
					this.framePos = 0;
				} finally {
					this.bits.closeFrame();
				}
				if (this.frameLength > 0) {
					return true;
				}
			} catch (DecoderException | ArrayIndexOutOfBoundsException e) {
				// Skip the frame and carry on with the next one
			} catch (BitstreamException e) {
				return false;
			}
		}
		return false;
	}

	@Override
	public AudioFormat getFormat() {
		return this.format;
	}

	@Override
	public ByteBuffer read(int size) throws IOException {
		ByteBuffer buffer = BufferUtils.createByteBuffer(Math.max(2, size - size % this.format.getFrameSize())).order(ByteOrder.LITTLE_ENDIAN);
		while (buffer.remaining() >= 2) {
			if (this.framePos >= this.frameLength && !nextFrame()) {
				break;
			}
			int count = Math.min(buffer.remaining() / 2, this.frameLength - this.framePos);
			for (int i = 0; i < count; i++) {
				buffer.putShort(this.frame[this.framePos++]);
			}
		}
		if (buffer.position() == 0) {
			return null;
		}
		buffer.flip();
		return buffer;
	}

	@Override
	public void close() throws IOException {
		try {
			this.bits.close();
		} catch (BitstreamException e) {
			// The file is closed below either way
		}
		this.in.close();
	}
}
