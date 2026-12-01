package dev.golfgti.client.render;

import com.google.gson.*;
import java.awt.*;
import java.awt.image.BufferedImage;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.List;
import javax.imageio.ImageIO;

public class TearPreview {
	static float[] floats(JsonArray a) { float[] o = new float[a.size()]; for (int i = 0; i < o.length; i++) o[i] = a.get(i).getAsFloat(); return o; }

	// args: modelJson out.png front rear waist lining variant
	public static void main(String[] a) throws Exception {
		JsonObject root = JsonParser.parseReader(Files.newBufferedReader(Path.of(a[0]))).getAsJsonObject();
		Map<String, float[]> shell = new HashMap<>();
		for (String n : new String[] {"body_paint", "body", "glass"}) if (root.getAsJsonObject("parts").has(n)) shell.put(n, floats(root.getAsJsonObject("parts").getAsJsonArray(n)));
		float[] cuts = {Float.parseFloat(a[2]), Float.parseFloat(a[3]), Float.parseFloat(a[4]), Float.parseFloat(a[5])};
		int variant = Integer.parseInt(a[6]);
		Map<String, ShellTear.Torn> t = ShellTear.tear(shell, cuts, variant, new float[] {0.1f, 0.1f}, new float[] {0.2f, 0.2f});
		int W = 1500, H = 1100;
		BufferedImage img = new BufferedImage(W, H, BufferedImage.TYPE_INT_RGB);
		Graphics2D g = img.createGraphics();
		g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
		g.setColor(new Color(40, 44, 52)); g.fillRect(0, 0, W, H);
		// two panels: exploded 3/4 view, and exploded side
		for (int panel = 0; panel < 2; panel++) {
			List<float[]> polys = new ArrayList<>();
			for (var e : t.entrySet()) {
				float[] d = e.getValue().data(); byte[] sec = e.getValue().sections(); byte[] rup = e.getValue().ruptures();
				for (int q = 0; q * 23 + 23 <= d.length; q++) {
					int s = sec[q]; boolean lip = (s & ShellTear.LIP) != 0; int sc = s & 7;
					float dz = 0, dy = 0, dx = 0;
					int sect = lip ? (sc & 7) : sc;
					if (sect == 1) dz = 0.9f; if (sect == 2) dz = -0.9f; if (sect == 4) dy = 0.8f;
					float[] p = new float[4 * 3 + 3];
					for (int v = 0; v < 4; v++) { p[v*3] = d[q*23+v*5] + dx; p[v*3+1] = d[q*23+v*5+1] + dy; p[v*3+2] = d[q*23+v*5+2] + dz; }
					p[12] = d[q*23+20]; p[13] = d[q*23+21]; p[14] = d[q*23+22];
					int kind = e.getKey().equals("glass") ? 3 : lip || (rup[q] & 0x80) != 0 ? 1 : e.getKey().equals("body") ? 2 : 0;
					polys.add(Arrays.copyOf(p, 16)); polys.get(polys.size()-1)[15] = kind * 10 + (sect == 0 ? 0 : sect == 1 ? 1 : sect == 2 ? 2 : 3);
				}
			}
			double yaw = panel == 0 ? Math.toRadians(-35) : Math.toRadians(-90), pitch = panel == 0 ? Math.toRadians(25) : 0;
			double cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
			float sc = 90f;
			int ox = 450, oy = 800;
			// panel 0 big left; panel 1 right
			if (panel == 1) { sc = 70f; ox = 1100; oy = 650; }
			List<double[]> out = new ArrayList<>();
			for (float[] p : polys) {
				double[] sx = new double[4], sy2 = new double[4]; double depth = 0;
				for (int v = 0; v < 4; v++) {
					double x = p[v*3], y = p[v*3+1], z = p[v*3+2];
					double x1 = x * cy + z * sy, z1 = -x * sy + z * cy;
					double y2 = y * cp - z1 * sp, z2 = y * sp + z1 * cp;
					sx[v] = ox + x1 * sc; sy2[v] = oy - y2 * sc; depth += z2;
				}
				double nx = p[12], ny = p[13], nz = p[14];
				double n1x = nx * cy + nz * sy, n1z = -nx * sy + nz * cy;
				double n2y = ny * cp - n1z * sp, n2z = ny * sp + n1z * cp;
				double lum = 0.45 + 0.55 * Math.max(0, n1x * -0.3 + n2y * 0.7 + n2z * 0.6);
				int kind = (int) p[15] / 10, sect = (int) p[15] % 10;
				Color base = kind == 3 ? new Color(120, 170, 200) : kind == 1 ? new Color(230, 140, 40) : kind == 2 ? new Color(140, 140, 150) : sect == 1 ? new Color(200, 60, 60) : sect == 2 ? new Color(70, 150, 90) : sect == 3 ? new Color(80, 110, 210) : new Color(200, 200, 205);
				int rgb = new Color((int) Math.min(255, base.getRed() * lum), (int) Math.min(255, base.getGreen() * lum), (int) Math.min(255, base.getBlue() * lum)).getRGB();
				double[] o = new double[10]; for (int v = 0; v < 4; v++) { o[v] = sx[v]; o[4 + v] = sy2[v]; } o[8] = depth; o[9] = rgb;
				out.add(o);
			}
			out.sort(Comparator.comparingDouble(o -> o[8]));
			for (double[] o : out) {
				Polygon pg = new Polygon(); for (int v = 0; v < 4; v++) pg.addPoint((int) o[v], (int) o[4 + v]);
				g.setColor(new Color((int) o[9])); g.fillPolygon(pg);
			}
		}
		ImageIO.write(img, "png", new File(a[1]));
	}
}
