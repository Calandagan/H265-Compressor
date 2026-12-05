"""Draw the icon of the program: the same picture as web/static/icon.svg.

usage: icon.py <out.ico>

Needs Pillow. It is only used when building the .exe; the program itself
uses nothing outside Python.
"""
import sys

from PIL import Image, ImageDraw

SIZES = (16, 24, 32, 48, 64, 128, 256)


def draw(size: int = 1024) -> Image.Image:
    scale = size / 64
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    pen = ImageDraw.Draw(image)
    pen.rounded_rectangle([0, 0, size - 1, size - 1], radius=14 * scale, fill=(17, 17, 17, 255))
    width = round(5.5 * scale)
    for arrow in ([(17, 21), (28, 32), (17, 43)], [(47, 21), (36, 32), (47, 43)]):
        points = [(x * scale, y * scale) for x, y in arrow]
        pen.line(points, fill="white", width=width, joint="curve")
        for x, y in points:  # round ends, as in the drawing
            pen.ellipse([x - width / 2, y - width / 2, x + width / 2, y + width / 2], fill="white")
    return image


if __name__ == "__main__":
    draw().save(sys.argv[1], format="ICO", sizes=[(size, size) for size in SIZES])
