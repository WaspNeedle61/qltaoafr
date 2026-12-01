package dev.golfgti.client;

import dev.golfgti.entity.VehicleSpec;
import dev.golfgti.net.BuyCarPayload;
import dev.golfgti.village.Dealership;
import java.util.List;
import net.fabricmc.fabric.api.client.networking.v1.ClientPlayNetworking;
import net.minecraft.client.gui.DrawContext;
import net.minecraft.client.gui.screen.Screen;
import net.minecraft.client.gui.widget.ButtonWidget;
import net.minecraft.item.ItemStack;
import net.minecraft.item.Items;
import net.minecraft.text.Text;
import net.minecraft.util.math.MathHelper;

/** The dealer's showroom list: each vehicle with its icon, weight and price in emeralds, and a button to buy it. */
public class DealerScreen extends Screen {
	private static final int ROW = 36;
	private static final int WIDTH = 280;
	private final int dealer;
	private final List<VehicleSpec> vehicles = Dealership.catalogue();
	private int scroll;
	private int top;
	private int rows;
	private int lastWallet = -1;

	public DealerScreen(int dealer) {
		super(Text.translatable("golfgti.dealer.title"));
		this.dealer = dealer;
	}

	@Override
	protected void init() {
		this.top = 34;
		this.rows = Math.max(1, (this.height - this.top - 14) / ROW);
		this.scroll = MathHelper.clamp(this.scroll, 0, Math.max(0, this.vehicles.size() - this.rows));
		int left = (this.width - WIDTH) / 2;
		for (int i = 0; i < this.rows && this.scroll + i < this.vehicles.size(); i++) {
			VehicleSpec spec = this.vehicles.get(this.scroll + i);
			int price = Dealership.price(spec);
			ButtonWidget buy = ButtonWidget.builder(Text.translatable("golfgti.dealer.buy"), button -> ClientPlayNetworking.send(new BuyCarPayload(this.dealer, spec.id)))
					.dimensions(left + WIDTH - 62, this.top + i * ROW + 6, 56, 20).build();
			buy.active = affordable(price);
			addDrawableChild(buy);
		}
	}

	private int wallet() {
		if (this.client == null || this.client.player == null) {
			return 0;
		}
		var inventory = this.client.player.getInventory();
		return inventory.count(Items.EMERALD) + 9 * inventory.count(Items.EMERALD_BLOCK);
	}

	private boolean affordable(int price) {
		this.lastWallet = wallet();
		return this.lastWallet >= price;
	}

	@Override
	public boolean mouseScrolled(double mouseX, double mouseY, double horizontalAmount, double verticalAmount) {
		int next = MathHelper.clamp(this.scroll - (int) Math.signum(verticalAmount), 0, Math.max(0, this.vehicles.size() - this.rows));
		if (next != this.scroll) {
			this.scroll = next;
			clearAndInit();
		}
		return true;
	}

	@Override
	public void tick() {
		// The wallet changes as emeralds are spent
		int wallet = wallet();
		if (wallet != this.lastWallet) {
			clearAndInit();
		}
	}

	@Override
	public void render(DrawContext context, int mouseX, int mouseY, float delta) {
		super.render(context, mouseX, mouseY, delta);
		int left = (this.width - WIDTH) / 2;
		context.drawCenteredTextWithShadow(this.textRenderer, this.title, this.width / 2, 14, 0xFFFFFF);
		for (int i = 0; i < this.rows && this.scroll + i < this.vehicles.size(); i++) {
			VehicleSpec spec = this.vehicles.get(this.scroll + i);
			int y = this.top + i * ROW;
			context.fill(left, y, left + WIDTH, y + ROW - 3, 0x66000000);
			var matrices = context.getMatrices();
			matrices.push();
			matrices.translate(left + 6, y + 3, 0);
			matrices.scale(1.875f, 1.875f, 1f);
			context.drawItem(new ItemStack(spec.item()), 0, 0);
			matrices.pop();
			context.drawTextWithShadow(this.textRenderer, Text.translatable("item.golfgti." + spec.id), left + 42, y + 6, 0xFFFFFF);
			context.drawText(this.textRenderer, Text.translatable("golfgti.dealer.mass", Math.round(spec.mass)), left + 42, y + 19, 0xA0A0A0, false);
			drawPrice(context, Dealership.price(spec), left + WIDTH - 70, y + 11);
		}
	}

	/** The price as emerald blocks and emeralds, right-aligned to x. */
	private void drawPrice(DrawContext context, int price, int right, int y) {
		int blocks = price / 9;
		int loose = price % 9;
		int x = right;
		if (loose > 0 || blocks == 0) {
			String text = loose + "\u00d7";
			x -= this.textRenderer.getWidth(text) + 16;
			context.drawText(this.textRenderer, text, x, y + 4, 0x55FF55, true);
			context.drawItem(new ItemStack(Items.EMERALD), x + this.textRenderer.getWidth(text) + 1, y - 1);
			x -= 6;
		}
		if (blocks > 0) {
			String text = blocks + "\u00d7";
			x -= this.textRenderer.getWidth(text) + 16;
			context.drawText(this.textRenderer, text, x, y + 4, 0x55FF55, true);
			context.drawItem(new ItemStack(Items.EMERALD_BLOCK), x + this.textRenderer.getWidth(text) + 1, y - 1);
		}
	}

	@Override
	public boolean shouldPause() {
		return false;
	}
}
