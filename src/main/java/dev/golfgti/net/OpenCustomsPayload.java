package dev.golfgti.net;

import dev.golfgti.GolfGti;
import net.minecraft.network.RegistryByteBuf;
import net.minecraft.network.codec.PacketCodec;
import net.minecraft.network.codec.PacketCodecs;
import net.minecraft.network.packet.CustomPayload;

/** The workshop has taken a car in: the player's client shows its order sheet. */
public record OpenCustomsPayload(int car) implements CustomPayload {
	public static final CustomPayload.Id<OpenCustomsPayload> ID = new CustomPayload.Id<>(GolfGti.id("open_customs"));
	public static final PacketCodec<RegistryByteBuf, OpenCustomsPayload> CODEC = PacketCodec.tuple(PacketCodecs.VAR_INT, OpenCustomsPayload::car, OpenCustomsPayload::new);

	@Override
	public Id<? extends CustomPayload> getId() {
		return ID;
	}
}
