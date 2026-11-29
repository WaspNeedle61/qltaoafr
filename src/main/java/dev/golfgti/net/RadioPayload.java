package dev.golfgti.net;

import dev.golfgti.GolfGti;
import dev.golfgti.entity.GolfEntity;
import net.minecraft.network.RegistryByteBuf;
import net.minecraft.network.codec.PacketCodec;
import net.minecraft.network.codec.PacketCodecs;
import net.minecraft.network.packet.CustomPayload;

/**
 * An occupant operating the head unit: the file name of the track to play (empty to stop), the volume step, and
 * whether to start the track again from the beginning if it is already the one playing.
 */
public record RadioPayload(String track, int volume, boolean restart) implements CustomPayload {
	public static final CustomPayload.Id<RadioPayload> ID = new CustomPayload.Id<>(GolfGti.id("radio"));
	public static final PacketCodec<RegistryByteBuf, RadioPayload> CODEC = PacketCodec.tuple(
			PacketCodecs.string(GolfEntity.RADIO_NAME_LENGTH), RadioPayload::track,
			PacketCodecs.VAR_INT, RadioPayload::volume,
			PacketCodecs.BOOL, RadioPayload::restart,
			RadioPayload::new);

	@Override
	public Id<? extends CustomPayload> getId() {
		return ID;
	}
}
