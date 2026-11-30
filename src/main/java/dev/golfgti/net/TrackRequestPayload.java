package dev.golfgti.net;

import dev.golfgti.GolfGti;
import dev.golfgti.entity.GolfEntity;
import net.minecraft.network.RegistryByteBuf;
import net.minecraft.network.codec.PacketCodec;
import net.minecraft.network.codec.PacketCodecs;
import net.minecraft.network.packet.CustomPayload;

/**
 * A track changing hands by name. To the server: "the car with this entity id is playing a track I do not have".
 * To a client: "send the server your copy of this track".
 */
public record TrackRequestPayload(int car, String track) implements CustomPayload {
	public static final CustomPayload.Id<TrackRequestPayload> ID = new CustomPayload.Id<>(GolfGti.id("track_request"));
	public static final PacketCodec<RegistryByteBuf, TrackRequestPayload> CODEC = PacketCodec.tuple(
			PacketCodecs.VAR_INT, TrackRequestPayload::car,
			PacketCodecs.string(GolfEntity.RADIO_NAME_LENGTH), TrackRequestPayload::track,
			TrackRequestPayload::new);

	@Override
	public Id<? extends CustomPayload> getId() {
		return ID;
	}
}
