package dev.golfgti.client.mixin;

import dev.golfgti.client.CabinAcoustics;
import java.util.Map;
import java.util.WeakHashMap;
import net.minecraft.client.sound.Channel;
import net.minecraft.client.sound.SoundInstance;
import net.minecraft.client.sound.SoundExecutor;
import net.minecraft.client.sound.SoundSystem;
import org.spongepowered.asm.mixin.Final;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.Unique;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/** Keeps the cabin's low-pass filter on every playing sound in step with where the listener is sitting. */
@Mixin(SoundSystem.class)
public abstract class SoundSystemMixin {
	@Shadow
	@Final
	private Map<SoundInstance, Channel.SourceManager> sources;

	@Shadow
	@Final
	private SoundExecutor taskQueue;

	@Unique
	private final Map<SoundInstance, Integer> golfgti$filtered = new WeakHashMap<>();

	@Inject(method = "tick()V", at = @At("TAIL"))
	private void golfgti$filterSounds(CallbackInfo ci) {
		int room = CabinAcoustics.roomChange();
		if (room >= 0) {
			this.taskQueue.execute(() -> CabinAcoustics.tuneRoom(room));
		}
		// Sources are handed on from one sound to the next, so a sound that has ended must be filtered afresh if it returns
		this.golfgti$filtered.keySet().retainAll(this.sources.keySet());
		for (Map.Entry<SoundInstance, Channel.SourceManager> entry : this.sources.entrySet()) {
			int step = CabinAcoustics.step(entry.getKey()) | (CabinAcoustics.echoes(entry.getKey()) ? CabinAcoustics.ECHO : 0);
			Integer before = this.golfgti$filtered.put(entry.getKey(), step);
			if (before == null || before != step) {
				entry.getValue().run(source -> CabinAcoustics.apply(((SourceAccessor) source).golfgti$pointer(), step));
			}
		}
	}

	@Inject(method = "stop()V", at = @At("HEAD"))
	private void golfgti$forgetFilters(CallbackInfo ci) {
		this.golfgti$filtered.clear();
		CabinAcoustics.reset();
	}
}
