package dev.golfgti.net;

import dev.golfgti.GolfGti;
import net.minecraft.network.RegistryByteBuf;
import net.minecraft.network.codec.PacketCodec;
import net.minecraft.network.codec.PacketCodecs;
import net.minecraft.network.packet.CustomPayload;

/** Per-tick drivetrain state simulated by the driver's client. */
public record CarStatePayload(int gear, float rpm, float speed, float steer, float throttle, int flags) implements CustomPayload {
	public static final CustomPayload.Id<CarStatePayload> ID = new CustomPayload.Id<>(GolfGti.id("car_state"));
	public static final PacketCodec<RegistryByteBuf, CarStatePayload> CODEC = PacketCodec.tuple(
			PacketCodecs.INTEGER, CarStatePayload::gear,
			PacketCodecs.FLOAT, CarStatePayload::rpm,
			PacketCodecs.FLOAT, CarStatePayload::speed,
			PacketCodecs.FLOAT, CarStatePayload::steer,
			PacketCodecs.FLOAT, CarStatePayload::throttle,
			PacketCodecs.INTEGER, CarStatePayload::flags,
			CarStatePayload::new);

	@Override
	public Id<? extends CustomPayload> getId() {
		return ID;
	}
}
