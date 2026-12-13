#!/usr/bin/env python3
"""Draws src/ATVAutoUpdate/plugin.png (100x40, the size openATV plugin icons use).

Drawn at 4x and scaled down for smooth edges. Needs Pillow and the DejaVu fonts.
Run: python3 tools/make_icon.py
"""
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SCALE = 4
W, H = 100 * SCALE, 40 * SCALE
OUT = Path(__file__).resolve().parent.parent / "src" / "ATVAutoUpdate" / "plugin.png"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

TOP, BOTTOM = (34, 52, 78), (12, 20, 32)
BORDER = (70, 104, 146)
ARROWS = (226, 236, 248)
GREEN = (60, 200, 110)
TEXT = (255, 255, 255)
SUBTEXT = (180, 210, 245)


def gradient():
	image = Image.new("RGB", (W, H))
	draw = ImageDraw.Draw(image)
	for y in range(H):
		t = y / (H - 1)
		draw.line([(0, y), (W, y)], fill=tuple(round(a + (b - a) * t) for a, b in zip(TOP, BOTTOM)))
	return image


def arrow_arc(draw, center, radius, start, end, width, color):
	"""An arc from `start` to `end` degrees (clockwise) with an arrowhead at the end."""
	cx, cy = center
	box = [cx - radius, cy - radius, cx + radius, cy + radius]
	draw.arc(box, start, end, fill=color, width=width)
	angle = math.radians(end)
	tip_x, tip_y = cx + radius * math.cos(angle), cy + radius * math.sin(angle)
	tangent = angle + math.pi / 2  # Direction of travel for a clockwise arc.
	head = width * 1.6
	back_x, back_y = tip_x - head * math.cos(tangent), tip_y - head * math.sin(tangent)
	normal = (math.cos(angle), math.sin(angle))
	spread = width * 1.25
	draw.polygon([
		(tip_x + head * 0.9 * math.cos(tangent), tip_y + head * 0.9 * math.sin(tangent)),
		(back_x + spread * normal[0], back_y + spread * normal[1]),
		(back_x - spread * normal[0], back_y - spread * normal[1]),
	], fill=color)


def main():
	image = gradient()
	draw = ImageDraw.Draw(image)
	draw.rectangle([0, 0, W - 1, H - 1], outline=BORDER, width=SCALE)

	center, radius, stroke = (80, H // 2), 50, 12
	arrow_arc(draw, center, radius, 200, 330, stroke, ARROWS)
	arrow_arc(draw, center, radius, 20, 150, stroke, ARROWS)

	# Download arrow in the middle: the update coming in.
	cx, cy = center
	shaft = 14
	draw.rectangle([cx - shaft // 2, cy - 30, cx + shaft // 2, cy + 6], fill=GREEN)
	draw.polygon([(cx - 26, cy + 2), (cx + 26, cy + 2), (cx, cy + 30)], fill=GREEN)

	draw.text((152, 14), "ATV", font=ImageFont.truetype(FONT_BOLD, 66), fill=TEXT)
	draw.text((153, 92), "AutoUpdate", font=ImageFont.truetype(FONT, 38), fill=SUBTEXT)

	image.resize((W // SCALE, H // SCALE), Image.LANCZOS).save(OUT, optimize=True)
	print(OUT)


if __name__ == "__main__":
	main()
