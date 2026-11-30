package dev.golfgti.net;

import dev.golfgti.GolfGti;
import dev.golfgti.entity.GolfEntity;
import net.minecraft.network.RegistryByteBuf;
import net.minecraft.network.codec.PacketCodec;
import net.minecraft.network.codec.PacketCodecs;
import net.minecraft.network.packet.CustomPayload;

/**
 * An occupant operating the head unit: the file name of the track to play (empty to stop), the volume step,
 * whether to start the track again from the beginning if it is already the one playing, and the position to move
 * to in it, in ticks from its start (negative to leave it playing where it is).
 */
public record RadioPayload(String track, int volume, boolean restart, int position) implements CustomPayload {
	public static final CustomPayload.Id<RadioPayload> ID = new CustomPayload.Id<>(GolfGti.id("radio"));
	public static final PacketCodec<RegistryByteBuf, RadioPayload> CODEC = PacketCodec.tuple(
			PacketCodecs.string(GolfEntity.RADIO_NAME_LENGTH), RadioPayload::track,
			PacketCodecs.VAR_INT, RadioPayload::volume,
			PacketCodecs.BOOL, RadioPayload::restart,
			PacketCodecs.INTEGER, RadioPayload::position,
			RadioPayload::new);

	@Override
	public Id<? extends CustomPayload> getId() {
		return ID;
	}
}
