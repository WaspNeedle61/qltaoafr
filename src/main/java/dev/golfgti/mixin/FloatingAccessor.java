package dev.golfgti.mixin;

import net.minecraft.server.network.ServerPlayNetworkHandler;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.gen.Accessor;

/** A player riding on a vehicle's deck stands on no block, and must not be taken for one who flies. */
@Mixin(ServerPlayNetworkHandler.class)
public interface FloatingAccessor {
	@Accessor("floatingTicks")
	void golfgti$setFloatingTicks(int ticks);
}
