#!/usr/bin/env python3
"""Draws src/ATVAutoUpdate/plugin.png (100x40, the size openATV plugin icons use).

The symbol is drawn at 8x and scaled down for smooth edges. The text is drawn
straight at the final size, so the font hinting keeps it sharp.
Needs Pillow and the DejaVu fonts. Run: python3 tools/make_icon.py
"""
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 100, 40
SCALE = 8
OUT = Path(__file__).resolve().parent.parent / "src" / "ATVAutoUpdate" / "plugin.png"
FONTS = "/usr/share/fonts/truetype/dejavu/"

TOP, BOTTOM = (34, 52, 78), (12, 20, 32)
BORDER = (70, 104, 146)
ARROWS = (226, 236, 248)
GREEN = (60, 200, 110)
TEXT = (255, 255, 255)
SUBTEXT = (180, 210, 245)

CENTER = (19, 20)  # Symbol centre in final pixels.
RADIUS = 12.5  # Ring centre line.
STROKE = 3.2  # Ring width.


def background():
	image = Image.new("RGB", (W, H))
	draw = ImageDraw.Draw(image)
	for y in range(H):
		t = y / (H - 1)
		draw.line([(0, y), (W, y)], fill=tuple(round(a + (b - a) * t) for a, b in zip(TOP, BOTTOM)))
	draw.rectangle([0, 0, W - 1, H - 1], outline=BORDER)
	return image


def point(angle, radius):
	cx, cy = CENTER
	return ((cx + radius * math.cos(angle)) * SCALE, (cy + radius * math.sin(angle)) * SCALE)


def arrow_arc(draw, start, end):
	"""A clockwise ring segment from `start` to `end` degrees: round tail, arrowhead at the end."""
	steps = 60
	outer, inner = RADIUS + STROKE / 2, RADIUS - STROKE / 2
	angles = [math.radians(start + (end - start) * i / steps) for i in range(steps + 1)]
	draw.polygon([point(a, outer) for a in angles] + [point(a, inner) for a in reversed(angles)], fill=ARROWS)
	tail_x, tail_y = point(angles[0], RADIUS)
	r = STROKE / 2 * SCALE
	draw.ellipse([tail_x - r, tail_y - r, tail_x + r, tail_y + r], fill=ARROWS)
	# Arrowhead: base across the ring at `end`, tip further along the circle.
	head = STROKE * 1.5
	tip = math.radians(end) + 6.5 / RADIUS
	draw.polygon([point(math.radians(end), RADIUS + head), point(tip, RADIUS), point(math.radians(end), RADIUS - head)], fill=ARROWS)


def symbol():
	layer = Image.new("RGBA", (W * SCALE, H * SCALE), (0, 0, 0, 0))
	draw = ImageDraw.Draw(layer)
	arrow_arc(draw, 200, 300)
	arrow_arc(draw, 20, 120)
	# Download arrow in the middle: the update coming in.
	cx, cy = (v * SCALE for v in CENTER)
	shaft, head_w, head_h = 1.9 * SCALE, 5.2 * SCALE, 5.2 * SCALE
	top, bottom = cy - 7.5 * SCALE, cy + 7 * SCALE
	draw.rectangle([cx - shaft, top, cx + shaft, bottom - head_h + 1], fill=GREEN)
	draw.polygon([(cx - head_w, bottom - head_h), (cx + head_w, bottom - head_h), (cx, bottom)], fill=GREEN)
	return layer.resize((W, H), Image.LANCZOS)


def main():
	image = background().convert("RGBA")
	image.alpha_composite(symbol())
	draw = ImageDraw.Draw(image)
	draw.text((38, 1), "ATV", font=ImageFont.truetype(FONTS + "DejaVuSans-Bold.ttf", 18), fill=TEXT)
	draw.text((38, 21), "AutoUpdate", font=ImageFont.truetype(FONTS + "DejaVuSansCondensed.ttf", 11), fill=SUBTEXT)
	image.convert("RGB").save(OUT, optimize=True)
	print(OUT)


if __name__ == "__main__":
	main()
