package dev.golfgti.net;

import dev.golfgti.GolfGti;
import net.minecraft.network.RegistryByteBuf;
import net.minecraft.network.codec.PacketCodec;
import net.minecraft.network.codec.PacketCodecs;
import net.minecraft.network.packet.CustomPayload;

/** An order placed at the customs workshop: an option for one slot of a car, with slot {@link #PAINT} a respray in the colour given, or with slot {@link #REPAIR} a repair. */
public record TunePayload(int car, int slot, int option) implements CustomPayload {
	public static final int PAINT = -1;
	/** A full repair, priced by the car's state. */
	public static final int REPAIR = -2;

	public static final CustomPayload.Id<TunePayload> ID = new CustomPayload.Id<>(GolfGti.id("tune"));
	public static final PacketCodec<RegistryByteBuf, TunePayload> CODEC = PacketCodec.tuple(
			PacketCodecs.VAR_INT, TunePayload::car, PacketCodecs.VAR_INT, TunePayload::slot, PacketCodecs.INTEGER, TunePayload::option, TunePayload::new);

	@Override
	public Id<? extends CustomPayload> getId() {
		return ID;
	}
}
