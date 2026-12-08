#!/usr/bin/env python3
"""Draws the Sắc app icon (a keycap carrying the acute tone mark, dấu sắc) and writes
assets/AppIcon.png (1024 px) and assets/AppIcon.icns. Pure geometry: no fonts.
    python3 assets/make_icon.py        (needs Pillow; iconutil ships with macOS)"""
import math, os, shutil, subprocess, sys, tempfile
from PIL import Image, ImageDraw, ImageFilter

SS = 4                      # supersampling
N = 1024 * SS
HERE = os.path.dirname(os.path.abspath(__file__))


def lerp(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def vgradient(size, top, bottom):
    w, h = size
    g = Image.new("RGB", (1, h))
    for y in range(h):
        g.putpixel((0, y), lerp(top, bottom, y / (h - 1)))
    return g.resize((w, h))


def rrect_mask(size, box, r):
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).rounded_rectangle(box, r, fill=255)
    return m


def s(v):
    return int(v * SS)


def draw():
    img = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    # macOS icon grid: 824 px body centred on 1024, with a soft drop shadow
    body = (s(100), s(100), s(924), s(924))
    shadow = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((body[0], body[1] + s(14), body[2], body[3] + s(14)),
                                             s(185), fill=(0, 0, 0, 110))
    img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(s(18))))
    bg = vgradient((N, N), (226, 66, 52), (150, 24, 36)).convert("RGBA")
    img.paste(bg, (0, 0), rrect_mask((N, N), body, s(185)))

    # keycap: darker skirt, lighter top face
    cap = (s(232), s(248), s(792), s(800))
    sk = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    ImageDraw.Draw(sk).rounded_rectangle((cap[0], cap[1] + s(30), cap[2], cap[3] + s(30)),
                                         s(110), fill=(0, 0, 0, 90))
    img.alpha_composite(sk.filter(ImageFilter.GaussianBlur(s(14))))
    img.paste(vgradient((N, N), (226, 205, 170), (196, 170, 130)).convert("RGBA"), (0, 0),
              rrect_mask((N, N), cap, s(110)))
    face = (cap[0] + s(42), cap[1] + s(26), cap[2] - s(42), cap[3] - s(70))
    img.paste(vgradient((N, N), (255, 249, 236), (240, 226, 200)).convert("RGBA"), (0, 0),
              rrect_mask((N, N), face, s(80)))

    # dấu sắc: a tapered stroke rising to the right with a rounded head
    cx, cy = (face[0] + face[2]) / 2, (face[1] + face[3]) / 2
    ang = math.radians(-55)                       # direction bottom-left -> top-right
    L = s(300)
    dx, dy = math.cos(ang), math.sin(ang)
    p0 = (cx - dx * L / 2, cy - dy * L / 2)       # thin tail
    p1 = (cx + dx * L / 2, cy + dy * L / 2)       # thick head
    w0, w1 = s(9), s(46)
    mark = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    d = ImageDraw.Draw(mark)
    col = (178, 30, 40, 255)
    steps = 400                                   # stamp discs of growing radius: smooth taper
    for i in range(steps + 1):
        t = i / steps
        w = w0 + (w1 - w0) * t
        x, y = p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t
        d.ellipse((x - w, y - w, x + w, y + w), fill=col)
    img.alpha_composite(mark)
    return img.resize((1024, 1024), Image.LANCZOS)


def main():
    icon = draw()
    png = os.path.join(HERE, "AppIcon.png")
    icon.save(png)
    tmp = tempfile.mkdtemp()
    iconset = os.path.join(tmp, "AppIcon.iconset")
    os.makedirs(iconset)
    for px in (16, 32, 128, 256, 512):
        icon.resize((px, px), Image.LANCZOS).save(os.path.join(iconset, f"icon_{px}x{px}.png"))
        icon.resize((px * 2, px * 2), Image.LANCZOS).save(os.path.join(iconset, f"icon_{px}x{px}@2x.png"))
    subprocess.run(["iconutil", "-c", "icns", iconset, "-o", os.path.join(HERE, "AppIcon.icns")], check=True)
    shutil.rmtree(tmp)
    print("wrote assets/AppIcon.png, assets/AppIcon.icns")


if __name__ == "__main__":
    sys.exit(main())
