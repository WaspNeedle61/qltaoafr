package dev.golfgti.client;

import dev.golfgti.GolfGti;
import dev.golfgti.client.render.CarMesh;
import dev.golfgti.client.render.GolfRenderer;
import dev.golfgti.client.render.SmokeParticle;
import dev.golfgti.entity.GolfEntity;
import dev.golfgti.entity.VehicleSpec;
import dev.golfgti.net.CarImpactPayload;
import dev.golfgti.net.CarStatePayload;
import dev.golfgti.net.CrashFxPayload;
import dev.golfgti.net.OpenCustomsPayload;
import dev.golfgti.net.SmashPayload;
import dev.golfgti.net.CarActionPayload;
import dev.golfgti.client.render.SkidMarks;
import dev.golfgti.client.radio.RadioPlayer;
import dev.golfgti.client.render.CrashFx;
import dev.golfgti.client.render.DebrisRenderer;
import dev.golfgti.client.render.ShardParticle;
import net.fabricmc.api.ClientModInitializer;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;
import net.fabricmc.fabric.api.event.client.player.ClientPreAttackCallback;
import net.fabricmc.fabric.api.client.networking.v1.ClientPlayNetworking;
import net.fabricmc.fabric.api.client.particle.v1.ParticleFactoryRegistry;
import net.fabricmc.fabric.api.client.rendering.v1.EntityRendererRegistry;
import net.fabricmc.fabric.api.client.rendering.v1.HudRenderCallback;
import net.fabricmc.fabric.api.resource.ResourceManagerHelper;
import net.fabricmc.fabric.api.resource.SimpleSynchronousResourceReloadListener;
import net.minecraft.resource.ResourceManager;
import net.minecraft.resource.ResourceType;
import net.minecraft.util.Identifier;

public class GolfGtiClient implements ClientModInitializer {
	@Override
	public void onInitializeClient() {
		for (VehicleSpec spec : VehicleSpec.all()) {
			EntityRendererRegistry.register(spec.type(), GolfRenderer::new);
		}
		EntityRendererRegistry.register(GolfGti.DEBRIS, DebrisRenderer::new);
		EntityRendererRegistry.register(GolfGti.HIT_PART, dev.golfgti.client.render.HitPartRenderer::new);
		EntityRendererRegistry.register(dev.golfgti.entity.MachineryRegistry.CAR_TRAILER, dev.golfgti.client.render.TrailerRenderer::new);
		ParticleFactoryRegistry.getInstance().register(GolfGti.SHARD, ShardParticle.Factory::new);
		ClientPlayNetworking.registerGlobalReceiver(CrashFxPayload.ID, (payload, context) -> CrashFx.spawn(context.client().world, payload));
		ClientPlayNetworking.registerGlobalReceiver(OpenCustomsPayload.ID, (payload, context) -> {
			if (context.client().world != null && context.client().world.getEntityById(payload.car()) instanceof GolfEntity car) {
				context.client().setScreen(new CustomsScreen(car));
			}
		});
		GolfEntity.clientScrape = CrashFx::scrape;
		GolfEntity.clientActionSender = action -> ClientPlayNetworking.send(new CarActionPayload(action));
		GolfEntity.clientSmashSender = pos -> ClientPlayNetworking.send(new SmashPayload(pos));
		GolfEntity.clientSkid = SkidMarks::mark;
		SkidMarks.register();
		ParticleFactoryRegistry.getInstance().register(GolfGti.EXHAUST, SmokeParticle.Exhaust::new);
		ParticleFactoryRegistry.getInstance().register(GolfGti.TIRE_SMOKE, SmokeParticle.TireSmoke::new);

		ResourceManagerHelper.get(ResourceType.CLIENT_RESOURCES).registerReloadListener(new SimpleSynchronousResourceReloadListener() {
			@Override
			public Identifier getFabricId() {
				return GolfGti.id("car_mesh");
			}

			@Override
			public void reload(ResourceManager manager) {
				CarMesh.load(manager);
			}
		});

		GolfEntity.clientStateSender = car -> {
			int flags = (car.hasDriveFlag(GolfEntity.D_BRAKE) ? GolfEntity.D_BRAKE : 0)
					| (car.hasDriveFlag(GolfEntity.D_SKID) ? GolfEntity.D_SKID : 0)
					| (car.hasDriveFlag(GolfEntity.D_WHEELSPIN) ? GolfEntity.D_WHEELSPIN : 0);
			ClientPlayNetworking.send(new CarStatePayload(car.getGear(), car.getRpm(), car.getSpeed(), car.getSteer(), car.getThrottle(), flags, car.getRoll(), car.getTumblePitch()));
		};

		GolfEntity.clientImpactSender = (forward, lateral, vertical, roof) -> ClientPlayNetworking.send(new CarImpactPayload(forward, lateral, vertical, roof));
		DriverControls.register();
		QualityClient.register();
		RadioPlayer.register();
		ClientTickEvents.START_CLIENT_TICK.register(GearLever::tick);
		ClientPreAttackCallback.EVENT.register((client, player, clickCount) -> GearLever.claimsAttack());
		ClientTickEvents.START_CLIENT_TICK.register(DriverControls::tick);
		ClientTickEvents.END_CLIENT_TICK.register(CarSounds::tick);
		ClientTickEvents.END_CLIENT_TICK.register(CabinAcoustics::listen);
		HudRenderCallback.EVENT.register(DashHud::render);
	}
}
