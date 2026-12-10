#!/usr/bin/env python3
"""Generates the static resources of the family app (run once; the output is committed).

    python3 -I tools/make_res.py

- res/mipmap-*/ic_launcher.png: green rounded square with a white phone and a heart.
- res/drawable-nodpi/art_*.jpg: small copies of the phone's home-screen illustrations, so the
  "Su móvil" preview shows what the grandparent really sees. Uses the trimmed versions made by
  the phone app's tools/make_assets.py when they exist, else its raw ones in res_nano.
"""
from pathlib import Path
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent.parent
RES = HERE / "res"
PHONE = next((p for p in (HERE.parent / "lazarilloos", HERE.parent / "android") if p.is_dir()),
             HERE.parent / "lazarilloos")
TRIMMED = PHONE / "build" / "res-gen" / "drawable-nodpi"
RAW = PHONE / "res_nano"

GREEN = (21, 128, 61)
WHITE = (255, 255, 255)

ART = ["tile_phone", "tile_photos", "tile_camera", "tile_radio", "tile_bank", "tile_sos",
       "avatar_hijos", "avatar_nietos", "avatar_casa"]


def icon(px: int) -> Image.Image:
    s = 4  # draw big, scale down for smooth edges
    big = px * s
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, big - 1, big - 1), radius=int(big * 0.22), fill=GREEN)
    # Phone body
    w, h = big * 0.40, big * 0.62
    x0, y0 = (big - w) / 2, (big - h) / 2
    d.rounded_rectangle((x0, y0, x0 + w, y0 + h), radius=int(big * 0.07), fill=WHITE)
    # Screen
    m = big * 0.045
    d.rounded_rectangle((x0 + m, y0 + m * 1.6, x0 + w - m, y0 + h - m * 2.4),
                        radius=int(big * 0.025), fill=GREEN)
    # Home dot
    r = big * 0.022
    cx, cy = big / 2, y0 + h - m * 1.2
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=GREEN)
    # Heart on the screen
    hx, hy, hr = big / 2, y0 + h * 0.45, big * 0.055
    d.ellipse((hx - 2 * hr, hy - hr, hx, hy + hr), fill=WHITE)
    d.ellipse((hx, hy - hr, hx + 2 * hr, hy + hr), fill=WHITE)
    d.polygon([(hx - 2 * hr + hr * 0.12, hy + hr * 0.35), (hx + 2 * hr - hr * 0.12, hy + hr * 0.35),
               (hx, hy + hr * 2.4)], fill=WHITE)
    return im.resize((px, px), Image.LANCZOS)


def main() -> None:
    for folder, px in [("mdpi", 48), ("hdpi", 72), ("xhdpi", 96), ("xxhdpi", 144), ("xxxhdpi", 192)]:
        out = RES / f"mipmap-{folder}"
        out.mkdir(parents=True, exist_ok=True)
        icon(px).save(out / "ic_launcher.png")

    nodpi = RES / "drawable-nodpi"
    nodpi.mkdir(parents=True, exist_ok=True)
    for name in ART:
        src = TRIMMED / f"nb_{name}.jpg"
        if not src.exists():
            raw = sorted(RAW.glob(f"{name}_*.jpg"))
            if not raw:
                print(f"skipped art_{name}.jpg: no source image")
                continue
            src = raw[0]
        im = Image.open(src).convert("RGB")
        im.thumbnail((360, 360), Image.LANCZOS)
        im.save(nodpi / f"art_{name}.jpg", "JPEG", quality=85, optimize=True)
    print("resources written to", RES)


if __name__ == "__main__":
    main()
