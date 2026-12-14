#!/usr/bin/env python3
"""Draws the plugin icons in src/ATVAutoUpdate/:
plugin.png (100x40, HD skins) and plugin_fhd.png (150x60, Full HD skins).

The symbol is drawn at 8x and scaled down for smooth edges. The text is drawn
straight at the final size, so the font hinting keeps it sharp.
Needs Pillow and the DejaVu fonts. Run: python3 tools/make_icon.py
"""
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SCALE = 8
FOLDER = Path(__file__).resolve().parent.parent / "src" / "ATVAutoUpdate"
FONTS = "/usr/share/fonts/truetype/dejavu/"

TOP, BOTTOM = (34, 52, 78), (12, 20, 32)
BORDER = (70, 104, 146)
ARROWS = (226, 236, 248)
GREEN = (60, 200, 110)
TEXT = (255, 255, 255)
SUBTEXT = (180, 210, 245)

# Per size: file, factor against 100x40, title font size and position, subtitle font size and position.
SIZES = [
	("plugin.png", 1.0, 18, (38, 1), 11, (38, 21)),
	("plugin_fhd.png", 1.5, 27, (57, 1), 16, (57, 32)),
]


class Icon:
	def __init__(self, factor):
		self.factor = factor
		self.width, self.height = round(100 * factor), round(40 * factor)
		self.center = (19 * factor, 20 * factor)
		self.radius = 12.5 * factor  # Ring centre line.
		self.stroke = 3.2 * factor  # Ring width.

	def background(self):
		image = Image.new("RGB", (self.width, self.height))
		draw = ImageDraw.Draw(image)
		for y in range(self.height):
			t = y / (self.height - 1)
			draw.line([(0, y), (self.width, y)], fill=tuple(round(a + (b - a) * t) for a, b in zip(TOP, BOTTOM)))
		draw.rectangle([0, 0, self.width - 1, self.height - 1], outline=BORDER, width=round(self.factor))
		return image

	def point(self, angle, radius):
		cx, cy = self.center
		return ((cx + radius * math.cos(angle)) * SCALE, (cy + radius * math.sin(angle)) * SCALE)

	def arrow_arc(self, draw, start, end):
		"""A clockwise ring segment from `start` to `end` degrees: round tail, arrowhead at the end."""
		steps = 60
		outer, inner = self.radius + self.stroke / 2, self.radius - self.stroke / 2
		angles = [math.radians(start + (end - start) * i / steps) for i in range(steps + 1)]
		draw.polygon([self.point(a, outer) for a in angles] + [self.point(a, inner) for a in reversed(angles)], fill=ARROWS)
		tail_x, tail_y = self.point(angles[0], self.radius)
		r = self.stroke / 2 * SCALE
		draw.ellipse([tail_x - r, tail_y - r, tail_x + r, tail_y + r], fill=ARROWS)
		# Arrowhead: base across the ring at `end`, tip further along the circle.
		head = self.stroke * 1.5
		end = math.radians(end)
		tip = end + 6.5 * self.factor / self.radius
		draw.polygon([self.point(end, self.radius + head), self.point(tip, self.radius), self.point(end, self.radius - head)], fill=ARROWS)

	def symbol(self):
		layer = Image.new("RGBA", (self.width * SCALE, self.height * SCALE), (0, 0, 0, 0))
		draw = ImageDraw.Draw(layer)
		self.arrow_arc(draw, 200, 300)
		self.arrow_arc(draw, 20, 120)
		# Download arrow in the middle: the update coming in.
		unit = self.factor * SCALE
		cx, cy = (v * SCALE for v in self.center)
		shaft, head_w, head_h = 1.9 * unit, 5.2 * unit, 5.2 * unit
		top, bottom = cy - 7.5 * unit, cy + 7 * unit
		draw.rectangle([cx - shaft, top, cx + shaft, bottom - head_h + 1], fill=GREEN)
		draw.polygon([(cx - head_w, bottom - head_h), (cx + head_w, bottom - head_h), (cx, bottom)], fill=GREEN)
		return layer.resize((self.width, self.height), Image.LANCZOS)


def main():
	for name, factor, title_size, title_at, sub_size, sub_at in SIZES:
		icon = Icon(factor)
		image = icon.background().convert("RGBA")
		image.alpha_composite(icon.symbol())
		draw = ImageDraw.Draw(image)
		draw.text(title_at, "ATV", font=ImageFont.truetype(FONTS + "DejaVuSans-Bold.ttf", title_size), fill=TEXT)
		draw.text(sub_at, "AutoUpdate", font=ImageFont.truetype(FONTS + "DejaVuSansCondensed.ttf", sub_size), fill=SUBTEXT)
		out = FOLDER / name
		image.convert("RGB").save(out, optimize=True)
		print(out)


if __name__ == "__main__":
	main()
