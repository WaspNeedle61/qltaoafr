package dev.golfgti.client.mixin;

import net.minecraft.client.sound.Source;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.gen.Accessor;

@Mixin(Source.class)
public interface SourceAccessor {
	@Accessor("pointer")
	int golfgti$pointer();
}
