package dev.golfgti.net;

import dev.golfgti.GolfGti;
import dev.golfgti.entity.GolfEntity;
import net.minecraft.network.RegistryByteBuf;
import net.minecraft.network.codec.PacketCodec;
import net.minecraft.network.codec.PacketCodecs;
import net.minecraft.network.packet.CustomPayload;

/** One piece of a track file on its way from the player who has it, through the server, to those who do not. */
public record TrackChunkPayload(String track, int index, int count, byte[] data) implements CustomPayload {
	/** Small enough for a packet sent by a client. */
	public static final int CHUNK = 30000;
	/** 16 MB: more than that is not passed around. */
	public static final int MAX_CHUNKS = 560;
	public static final CustomPayload.Id<TrackChunkPayload> ID = new CustomPayload.Id<>(GolfGti.id("track_chunk"));
	public static final PacketCodec<RegistryByteBuf, TrackChunkPayload> CODEC = PacketCodec.tuple(
			PacketCodecs.string(GolfEntity.RADIO_NAME_LENGTH), TrackChunkPayload::track,
			PacketCodecs.VAR_INT, TrackChunkPayload::index,
			PacketCodecs.VAR_INT, TrackChunkPayload::count,
			PacketCodecs.byteArray(CHUNK), TrackChunkPayload::data,
			TrackChunkPayload::new);

	@Override
	public Id<? extends CustomPayload> getId() {
		return ID;
	}
}
