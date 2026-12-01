package dev.golfgti.client.render;

import dev.golfgti.entity.HitPartEntity;
import net.minecraft.client.render.entity.EntityRenderer;
import net.minecraft.client.render.entity.EntityRendererFactory;
import net.minecraft.util.Identifier;

/** Hit cells are invisible; only the debug hitbox view (F3+B) outlines them. */
public class HitPartRenderer extends EntityRenderer<HitPartEntity> {
	private static final Identifier NONE = Identifier.of("golfgti", "textures/entity/none.png");

	public HitPartRenderer(EntityRendererFactory.Context context) {
		super(context);
	}

	@Override
	public Identifier getTexture(HitPartEntity entity) {
		return NONE;
	}
}
