package dev.golfgti.net;

import dev.golfgti.GolfGti;
import net.minecraft.network.RegistryByteBuf;
import net.minecraft.network.codec.PacketCodec;
import net.minecraft.network.packet.CustomPayload;
import net.minecraft.util.math.BlockPos;

/** A light block (fence, glass, leaves, plants) that the driver's client has just driven through. */
public record SmashPayload(BlockPos pos) implements CustomPayload {
	public static final CustomPayload.Id<SmashPayload> ID = new CustomPayload.Id<>(GolfGti.id("smash"));
	public static final PacketCodec<RegistryByteBuf, SmashPayload> CODEC = PacketCodec.tuple(BlockPos.PACKET_CODEC, SmashPayload::pos, SmashPayload::new);

	@Override
	public Id<? extends CustomPayload> getId() {
		return ID;
	}
}
