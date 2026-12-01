package dev.golfgti.net;

import dev.golfgti.GolfGti;
import net.minecraft.network.RegistryByteBuf;
import net.minecraft.network.codec.PacketCodec;
import net.minecraft.network.codec.PacketCodecs;
import net.minecraft.network.packet.CustomPayload;

/** The dealer has been spoken to: the player's client shows the showroom list. */
public record OpenDealerPayload(int dealer) implements CustomPayload {
	public static final CustomPayload.Id<OpenDealerPayload> ID = new CustomPayload.Id<>(GolfGti.id("open_dealer"));
	public static final PacketCodec<RegistryByteBuf, OpenDealerPayload> CODEC = PacketCodec.tuple(PacketCodecs.VAR_INT, OpenDealerPayload::dealer, OpenDealerPayload::new);

	@Override
	public Id<? extends CustomPayload> getId() {
		return ID;
	}
}
