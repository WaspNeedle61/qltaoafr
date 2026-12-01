package dev.golfgti.mixin;

import com.mojang.datafixers.util.Pair;
import it.unimi.dsi.fastutil.objects.ObjectArrayList;
import java.util.List;
import net.minecraft.structure.pool.StructurePool;
import net.minecraft.structure.pool.StructurePoolElement;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Mutable;
import org.spongepowered.asm.mixin.gen.Accessor;

/** Lets the village buildings be added to the vanilla house pools at server start. */
@Mixin(StructurePool.class)
public interface StructurePoolAccessor {
	@Accessor("elementCounts")
	List<Pair<StructurePoolElement, Integer>> golfgti$getElementCounts();

	@Mutable
	@Accessor("elementCounts")
	void golfgti$setElementCounts(List<Pair<StructurePoolElement, Integer>> counts);

	@Accessor("elements")
	ObjectArrayList<StructurePoolElement> golfgti$getElements();
}
