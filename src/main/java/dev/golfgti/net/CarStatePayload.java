package dev.golfgti.net;

import dev.golfgti.GolfGti;
import net.minecraft.network.RegistryByteBuf;
import net.minecraft.network.codec.PacketCodec;
import net.minecraft.network.packet.CustomPayload;

/** Per-tick state simulated by the driver's client: the drivetrain, and how far the car has rolled or flipped over. */
public record CarStatePayload(int gear, float rpm, float speed, float steer, float throttle, int flags, float roll, float pitch) implements CustomPayload {
	public static final CustomPayload.Id<CarStatePayload> ID = new CustomPayload.Id<>(GolfGti.id("car_state"));
	public static final PacketCodec<RegistryByteBuf, CarStatePayload> CODEC = PacketCodec.of(CarStatePayload::write, CarStatePayload::new);

	private CarStatePayload(RegistryByteBuf buf) {
		this(buf.readInt(), buf.readFloat(), buf.readFloat(), buf.readFloat(), buf.readFloat(), buf.readInt(), buf.readFloat(), buf.readFloat());
	}

	private void write(RegistryByteBuf buf) {
		buf.writeInt(this.gear);
		buf.writeFloat(this.rpm);
		buf.writeFloat(this.speed);
		buf.writeFloat(this.steer);
		buf.writeFloat(this.throttle);
		buf.writeInt(this.flags);
		buf.writeFloat(this.roll);
		buf.writeFloat(this.pitch);
	}

	@Override
	public Id<? extends CustomPayload> getId() {
		return ID;
	}
}
