package dev.golfgti.client.manual;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import java.io.IOException;
import java.io.Reader;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import net.minecraft.client.MinecraftClient;
import net.minecraft.client.option.KeyBinding;
import net.minecraft.resource.Resource;
import net.minecraft.resource.ResourceManager;
import net.minecraft.util.Identifier;

/**
 * The owner's manual's contents. The page order is {@code assets/golfgti/manual/pages.json}; each page is
 * {@code assets/golfgti/manual/<language>/<id>.json} with a {@code title} and a {@code text} (paragraphs separated by
 * newlines, a leading "# " makes a heading). {@code {key:ignition}} in a text becomes the key currently bound to
 * {@code key.golfgti.ignition}; {@code {key:vanilla:jump}} the one bound to {@code key.jump}. A page missing in the
 * player's language is shown in English.
 */
public final class ManualPages {
	public record Page(String id, String title, String text) {
	}

	private static final String FALLBACK = "en_us";
	private static final Pattern TOKEN = Pattern.compile("\\{key:(vanilla:)?([a-z0-9_.]+)}");

	private ManualPages() {
	}

	public static List<Page> load() {
		MinecraftClient client = MinecraftClient.getInstance();
		ResourceManager resources = client.getResourceManager();
		String language = client.options.language == null ? FALLBACK : client.options.language.toLowerCase(java.util.Locale.ROOT);
		List<Page> pages = new ArrayList<>();
		Optional<Resource> index = resources.getResource(Identifier.of("golfgti", "manual/pages.json"));
		if (index.isEmpty()) {
			return pages;
		}
		try (Reader reader = index.get().getReader()) {
			JsonArray ids = JsonParser.parseReader(reader).getAsJsonObject().getAsJsonArray("pages");
			for (JsonElement id : ids) {
				Page page = read(resources, language, id.getAsString());
				if (page != null) {
					pages.add(page);
				}
			}
		} catch (IOException | RuntimeException e) {
			// A broken index leaves the manual empty rather than crashing the screen
		}
		return pages;
	}

	private static Page read(ResourceManager resources, String language, String id) {
		Optional<Resource> file = resources.getResource(Identifier.of("golfgti", "manual/" + language + "/" + id + ".json"));
		if (file.isEmpty()) {
			file = resources.getResource(Identifier.of("golfgti", "manual/" + FALLBACK + "/" + id + ".json"));
		}
		if (file.isEmpty()) {
			return null;
		}
		try (Reader reader = file.get().getReader()) {
			JsonObject json = JsonParser.parseReader(reader).getAsJsonObject();
			return new Page(id, json.get("title").getAsString(), json.get("text").getAsString());
		} catch (IOException | RuntimeException e) {
			return null;
		}
	}

	/** Fills in the live key bindings. */
	public static String resolve(String text) {
		Matcher matcher = TOKEN.matcher(text);
		StringBuilder out = new StringBuilder();
		while (matcher.find()) {
			String translationKey = (matcher.group(1) != null ? "key." : "key.golfgti.") + matcher.group(2);
			matcher.appendReplacement(out, Matcher.quoteReplacement(boundTo(translationKey)));
		}
		matcher.appendTail(out);
		return out.toString();
	}

	private static String boundTo(String translationKey) {
		for (KeyBinding binding : MinecraftClient.getInstance().options.allKeys) {
			if (binding.getTranslationKey().equals(translationKey)) {
				return binding.getBoundKeyLocalizedText().getString();
			}
		}
		return "?";
	}
}
