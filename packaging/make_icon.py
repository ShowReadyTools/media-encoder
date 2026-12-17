"""Draws the app icon (1024x1024 PNG) so no binary image has to live in git.
PyInstaller turns it into .icns / .ico.   python packaging/make_icon.py build/icon.png"""
import sys

from PIL import Image, ImageDraw

S = 1024
BG, PANEL, AMBER, TEAL = (14, 16, 19), (28, 32, 41), (240, 168, 48), (76, 201, 166)


def draw(path):
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    m = 92                                           # macOS icon grid margin
    d.rounded_rectangle([m, m, S - m, S - m], radius=190, fill=BG, outline=PANEL, width=18)
    # film strip: three frames, the middle one amber
    fw, fh, gap = 196, 300, 36
    x0 = (S - (3 * fw + 2 * gap)) // 2
    y0 = 300
    for i in range(3):
        x = x0 + i * (fw + gap)
        d.rounded_rectangle([x, y0, x + fw, y0 + fh], radius=26,
                            fill=AMBER if i == 1 else PANEL, outline=None)
    # sprocket rows
    for i in range(9):
        x = x0 + 10 + i * ((3 * fw + 2 * gap - 40) // 8)
        for y in (y0 - 62, y0 + fh + 28):
            d.rounded_rectangle([x, y, x + 34, y + 34], radius=8, fill=PANEL)
    # play triangle on the amber frame
    cx, cy = x0 + fw + gap + fw // 2, y0 + fh // 2
    d.polygon([(cx - 42, cy - 62), (cx - 42, cy + 62), (cx + 66, cy)], fill=BG)
    # teal "convert" arrow underneath
    ay = 770
    d.rounded_rectangle([300, ay - 16, 650, ay + 16], radius=16, fill=TEAL)
    d.polygon([(640, ay - 62), (724, ay), (640, ay + 62)], fill=TEAL)
    img.save(path)


if __name__ == "__main__":
    draw(sys.argv[1] if len(sys.argv) > 1 else "icon.png")
