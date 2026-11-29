package dev.golfgti.net;

import dev.golfgti.GolfGti;
import net.minecraft.network.RegistryByteBuf;
import net.minecraft.network.codec.PacketCodec;
import net.minecraft.network.packet.CustomPayload;

/**
 * Tells clients to throw crash debris: where, the velocity the wreckage carries on with (blocks per tick), how
 * hard the hit was (m/s), which kinds of debris (GolfEntity.FX_ flags) and the car's paint colour.
 */
public record CrashFxPayload(double x, double y, double z, float vx, float vy, float vz, float severity, int kinds, int color) implements CustomPayload {
	public static final CustomPayload.Id<CrashFxPayload> ID = new CustomPayload.Id<>(GolfGti.id("crash_fx"));
	public static final PacketCodec<RegistryByteBuf, CrashFxPayload> CODEC = PacketCodec.of(CrashFxPayload::write, CrashFxPayload::new);

	private CrashFxPayload(RegistryByteBuf buf) {
		this(buf.readDouble(), buf.readDouble(), buf.readDouble(), buf.readFloat(), buf.readFloat(), buf.readFloat(), buf.readFloat(), buf.readVarInt(), buf.readInt());
	}

	private void write(RegistryByteBuf buf) {
		buf.writeDouble(this.x);
		buf.writeDouble(this.y);
		buf.writeDouble(this.z);
		buf.writeFloat(this.vx);
		buf.writeFloat(this.vy);
		buf.writeFloat(this.vz);
		buf.writeFloat(this.severity);
		buf.writeVarInt(this.kinds);
		buf.writeInt(this.color);
	}

	@Override
	public Id<? extends CustomPayload> getId() {
		return ID;
	}
}
