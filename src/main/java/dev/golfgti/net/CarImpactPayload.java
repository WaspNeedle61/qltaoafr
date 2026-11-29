package dev.golfgti.net;

import dev.golfgti.GolfGti;
import net.minecraft.network.RegistryByteBuf;
import net.minecraft.network.codec.PacketCodec;
import net.minecraft.network.codec.PacketCodecs;
import net.minecraft.network.packet.CustomPayload;

/**
 * A crash detected by the driver's client: the velocity the collision took out of the car, in m/s along the
 * car's forward and left axes, and the downward speed of a hard landing in blocks per tick.
 */
public record CarImpactPayload(float forward, float lateral, float vertical) implements CustomPayload {
	public static final CustomPayload.Id<CarImpactPayload> ID = new CustomPayload.Id<>(GolfGti.id("car_impact"));
	public static final PacketCodec<RegistryByteBuf, CarImpactPayload> CODEC = PacketCodec.tuple(
			PacketCodecs.FLOAT, CarImpactPayload::forward,
			PacketCodecs.FLOAT, CarImpactPayload::lateral,
			PacketCodecs.FLOAT, CarImpactPayload::vertical,
			CarImpactPayload::new);

	@Override
	public Id<? extends CustomPayload> getId() {
		return ID;
	}
}
