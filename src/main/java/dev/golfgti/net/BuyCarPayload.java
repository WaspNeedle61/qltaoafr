package dev.golfgti.net;

import dev.golfgti.GolfGti;
import net.minecraft.network.RegistryByteBuf;
import net.minecraft.network.codec.PacketCodec;
import net.minecraft.network.codec.PacketCodecs;
import net.minecraft.network.packet.CustomPayload;

/** A player asks to buy a vehicle from a dealer; the server checks everything again. */
public record BuyCarPayload(int dealer, String vehicle) implements CustomPayload {
	public static final CustomPayload.Id<BuyCarPayload> ID = new CustomPayload.Id<>(GolfGti.id("buy_car"));
	public static final PacketCodec<RegistryByteBuf, BuyCarPayload> CODEC = PacketCodec.tuple(
			PacketCodecs.VAR_INT, BuyCarPayload::dealer, PacketCodecs.string(64), BuyCarPayload::vehicle, BuyCarPayload::new);

	@Override
	public Id<? extends CustomPayload> getId() {
		return ID;
	}
}
