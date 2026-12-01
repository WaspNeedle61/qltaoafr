package dev.golfgti.net;

import dev.golfgti.GolfGti;
import net.minecraft.network.RegistryByteBuf;
import net.minecraft.network.codec.PacketCodec;
import net.minecraft.network.codec.PacketCodecs;
import net.minecraft.network.packet.CustomPayload;

/** A switch or lever operated by the driver. */
public record CarActionPayload(int action) implements CustomPayload {
	public static final int IGNITION = 0;
	public static final int LIGHTS = 1;
	public static final int HIGH_BEAM = 2;
	public static final int SIGNAL_LEFT = 3;
	public static final int SIGNAL_RIGHT = 4;
	public static final int SIGNAL_OFF = 5;
	public static final int HAZARD = 6;
	public static final int HORN_ON = 7;
	public static final int HORN_OFF = 8;
	public static final int WIPERS = 9;
	public static final int HANDBRAKE = 10;
	public static final int AUTO_SHIFT = 11;
	public static final int STALL = 12;
	public static final int BUMP_START = 13;
	public static final int MANUAL_CLUTCH = 14;
	/** The only action a passenger may send as well as the driver. */
	public static final int SEATBELT = 15;
	public static final int WINDOW = 16;
	/** Lowers a dozer blade or raises a tipper body. */
	public static final int TOOL = 17;
	/** Locks or unlocks the doors from the driver's seat. */
	public static final int LOCK = 24;
	/** Dozer blade: float, tilt left, tilt right (numbered well clear of the other switches). */
	public static final int BLADE_FLOAT = 60;
	public static final int BLADE_TILT_LEFT = 61;
	public static final int BLADE_TILT_RIGHT = 62;

	public static final CustomPayload.Id<CarActionPayload> ID = new CustomPayload.Id<>(GolfGti.id("car_action"));
	public static final PacketCodec<RegistryByteBuf, CarActionPayload> CODEC = PacketCodec.tuple(
			PacketCodecs.VAR_INT, CarActionPayload::action, CarActionPayload::new);

	@Override
	public Id<? extends CustomPayload> getId() {
		return ID;
	}
}
