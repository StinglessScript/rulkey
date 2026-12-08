#!/usr/bin/env python3
"""Draws the RulKey app icon and writes assets/AppIcon.png (1024 px) and assets/AppIcon.icns.

The mark is an R/K ligature: one stem, R's bowl, and K's upper arm (amber) slicing up through
the bowl with a negative-space gap; R's leg doubles as K's lower arm. Pure geometry, no fonts.
    python3 assets/make_icon.py        (needs Pillow; iconutil ships with macOS)"""
import math, os, shutil, subprocess, sys, tempfile
from PIL import Image, ImageDraw, ImageFilter

SS = 4                      # supersampling
N = 1024 * SS
HERE = os.path.dirname(os.path.abspath(__file__))


def s(v):
    return v * SS


def lerp(a, b, t): return tuple(round(x + (y - x) * t) for x, y in zip(a, b))

def bg(c1, c2):
    img = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    body = (s(100), s(100), s(924), s(924))
    sh = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle((body[0], body[1] + s(12), body[2], body[3] + s(12)), s(185), fill=(0, 0, 0, 110))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(s(16))))
    g = Image.new("RGB", (64, 64))
    for y in range(64):
        for x in range(64):
            g.putpixel((x, y), lerp(c1, c2, (x * 0.35 + y) / 85))
    m = Image.new("L", (N, N), 0); ImageDraw.Draw(m).rounded_rectangle(body, s(185), fill=255)
    img.paste(g.resize((N, N), Image.BICUBIC).convert("RGBA"), (0, 0), m)
    # hairline inner border for a crafted edge
    e = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    ImageDraw.Draw(e).rounded_rectangle(body, s(185), outline=(255, 255, 255, 22), width=s(3))
    img.alpha_composite(e)
    return img

def para(p0, p1, w):
    """parallelogram band of width w (horizontal thickness) along p0->p1, flat horizontal cuts"""
    return [(p0[0] - w / 2, p0[1]), (p0[0] + w / 2, p0[1]), (p1[0] + w / 2, p1[1]), (p1[0] - w / 2, p1[1])]

def band(p0, p1, t):
    """band of perpendicular thickness t along p0->p1, square ends"""
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]; L = math.hypot(dx, dy); nx, ny = -dy / L * t / 2, dx / L * t / 2
    return [(p0[0] + nx, p0[1] + ny), (p1[0] + nx, p1[1] + ny), (p1[0] - nx, p1[1] - ny), (p0[0] - nx, p0[1] - ny)]

def mark(ox, oy, h, gap_k=1.0):
    """returns (R mask, K-arm mask) for the ligature at origin (ox, oy), cap height h"""
    t = h * 0.18                       # stroke thickness
    bh = h * 0.56                      # bowl height
    rb = bh / 2                        # bowl radius
    bx = ox + h * 0.26                 # where the bowl's half-disc starts
    R = Image.new("L", (N, N), 0); d = ImageDraw.Draw(R)
    d.rectangle((ox, oy, ox + t, oy + h), fill=255)                                   # stem
    d.rectangle((ox, oy, bx, oy + bh), fill=255)                                      # bowl body
    d.pieslice((bx - rb, oy, bx + rb, oy + bh), -90, 90, fill=255)
    ri = rb - t
    d.rectangle((ox + t, oy + t, bx, oy + bh - t), fill=0)                            # counter
    d.pieslice((bx - ri, oy + t, bx + ri, oy + bh - t), -90, 90, fill=0)
    # shared leg (R leg = K lower arm), flat cuts
    d.polygon(para((ox + h * 0.30, oy + bh - t * 0.2), (ox + h * 0.70, oy + h), t * 1.22), fill=255)
    # K upper arm: from the stem at the waist, slicing up-right through the bowl
    J = (ox + t * 0.6, oy + bh + t * 0.55)
    T = (ox + h * 0.66, oy - h * 0.06)
    ext = lambda p, q, k: (q[0] + (q[0] - p[0]) * k, q[1] + (q[1] - p[1]) * k)
    J2, T2 = ext(T, J, 0.3), ext(J, T, 0.3)                  # long band, clipped flat below
    aw = t * 0.82
    K = Image.new("L", (N, N), 0); ImageDraw.Draw(K).polygon(band(J2, T2, aw), fill=255)
    clip = Image.new("L", (N, N), 0); ImageDraw.Draw(clip).rectangle((ox + t, oy, N, oy + h), fill=255)
    K = Image.composite(K, Image.new("L", (N, N), 0), clip)  # flat top at cap height, vertical cut at stem
    gw = aw + h * 0.07 * gap_k
    gap = Image.new("L", (N, N), 0); gd = ImageDraw.Draw(gap)
    gd.polygon(band(J2, T2, gw), fill=255)
    # everything of the bowl left of / below the arm near the waist goes too (no slivers)
    dx, dy = T[0] - J[0], T[1] - J[1]; L = math.hypot(dx, dy)
    off = gw / 2 * L / abs(dy)                                # horizontal half-width of the gap
    xl = lambda y: J[0] + dx * (y - J[1]) / dy - off
    y0 = oy + bh - t * 1.05
    gd.polygon([(ox + t, y0), (xl(y0), y0), (xl(oy + bh + t), oy + bh + t), (ox + t, oy + bh + t)], fill=255)
    stem_keep = Image.new("L", (N, N), 0); ImageDraw.Draw(stem_keep).rectangle((ox, oy, ox + t, oy + h), fill=255)
    R = Image.composite(Image.new("L", (N, N), 0), R, gap)
    R = Image.composite(Image.new("L", (N, N), 255), R, stem_keep)
    return R, K

def compose(c_bg1, c_bg2, c_r, c_k, h=s(440), shadow=120, k_grad=None):
    img = bg(c_bg1, c_bg2)
    ox = s(512) - h * 0.40; oy = s(512) - h / 2 - h * 0.01
    R, K = mark(ox, oy, h)
    both = Image.composite(Image.new("L", (N, N), 255), R, K)
    sh = Image.new("RGBA", (N, N), (0, 0, 0, 0)); sh.putalpha(both.point(lambda v: v * shadow // 255))
    img.alpha_composite(sh.transform((N, N), Image.AFFINE, (1, 0, 0, 0, 1, -s(14))).filter(ImageFilter.GaussianBlur(s(18))))
    img.paste(Image.new("RGBA", (N, N), c_r), (0, 0), R)
    if k_grad:
        g = Image.new("RGBA", (N, N)); gd = ImageDraw.Draw(g)
        for y in range(0, N, SS):
            gd.rectangle((0, y, N, y + SS), fill=lerp(k_grad[0], k_grad[1], min(1, max(0, (y - oy) / (h * 0.6)))) + (255,))
        img.paste(g, (0, 0), K)
    else:
        img.paste(Image.new("RGBA", (N, N), c_k), (0, 0), K)
    return img.resize((1024, 1024), Image.LANCZOS)


WHITE = (255, 255, 255, 255)
AMBER = (255, 176, 32, 255)


def main():
    icon = compose((40, 40, 46), (12, 12, 15), WHITE, AMBER)
    icon.save(os.path.join(HERE, "AppIcon.png"))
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
