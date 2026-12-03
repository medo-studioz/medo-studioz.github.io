#!/usr/bin/env python3
"""
بيرفكت سبلمنت — تجهيز صور المنتجات:
ينزّل صورة المنتج، يشيل الخلفية (rembg)، ويحطه في النص على نفس خلفية الموقع
(الخلفية السوداء بالإضاءة الذهبية) مع ظل وانعكاس خفيف، ويحفظها في perfect/img/products/.
القائمة في product_images.json
"""
import io, json, os, sys, urllib.request
from PIL import Image, ImageFilter, ImageOps
from rembg import remove, new_session

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
OUT = os.path.join(ROOT, "perfect", "img", "products")
BG = Image.open(os.path.join(HERE, "assets", "perfect_bg.png")).convert("RGBA").resize((1000, 1000))
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}
session = new_session(os.environ.get("REMBG_MODEL", "birefnet-general"))

def fetch(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        im = Image.open(io.BytesIO(r.read())).convert("RGBA")
    white = Image.new("RGBA", im.size, (255, 255, 255, 255))
    return Image.alpha_composite(white, im).convert("RGB")

def solid(cut):
    """يسد أي فراغات داخل المنتج (عشان ما يطلع جزء منه شفاف)"""
    import numpy as np
    from scipy import ndimage
    a = np.asarray(cut.getchannel("A")).copy()
    m = a > 40
    m = ndimage.binary_closing(m, structure=np.ones((5, 5)), iterations=2)
    m = ndimage.binary_fill_holes(m)
    a[m] = 255
    cut.putalpha(Image.fromarray(a))
    return cut

def compose(cut):
    bbox = cut.getchannel("A").point(lambda a: 255 if a > 20 else 0).getbbox()
    cut = cut.crop(bbox)
    w, h = cut.size
    wide = w / h > 1.4
    maxw, maxh = (760, 420) if wide else ((420, 660) if w / h < 0.5 else (560, 600))
    s = min(maxw / w, maxh / h)
    cut = cut.resize((max(1, int(w * s)), max(1, int(h * s))), Image.LANCZOS)
    w, h = cut.size
    base = 800
    x, y = (1000 - w) // 2, base - h
    canvas = BG.copy()
    # انعكاس خفيف على الأرض
    ref = ImageOps.flip(cut)
    fade = Image.linear_gradient("L").resize((w, h))  # 0 فوق → 255 تحت
    fade = ImageOps.invert(fade).point(lambda v: int(v * 0.16))
    ra = Image.composite(ref.getchannel("A"), Image.new("L", (w, h), 0), fade)
    ref.putalpha(Image.eval(ra, lambda v: v))
    ref_a = Image.new("RGBA", (1000, 1000), (0, 0, 0, 0)); ref_a.paste(ref, (x, base + 8))
    canvas = Image.alpha_composite(canvas, ref_a.filter(ImageFilter.GaussianBlur(1.5)))
    # ظل تحت المنتج
    sh = Image.new("RGBA", (1000, 1000), (0, 0, 0, 0))
    from PIL import ImageDraw
    d = ImageDraw.Draw(sh)
    sw = int(w * 0.95); sh_h = max(18, int(w * 0.07))
    d.ellipse([500 - sw // 2, base - sh_h // 2, 500 + sw // 2, base + sh_h // 2], fill=(0, 0, 0, 170))
    canvas = Image.alpha_composite(canvas, sh.filter(ImageFilter.GaussianBlur(18)))
    lay = Image.new("RGBA", (1000, 1000), (0, 0, 0, 0)); lay.paste(cut, (x, y))
    canvas = Image.alpha_composite(canvas, lay)
    return canvas.convert("RGB")

def main():
    os.makedirs(OUT, exist_ok=True)
    jobs = json.load(open(os.path.join(HERE, "product_images.json"), encoding="utf8"))
    for j in jobs:
        dst = os.path.join(OUT, j["name"] + ".webp")
        if os.path.exists(dst) and not j.get("redo"):
            continue
        try:
            im = fetch(j["url"])
            if j.get("crop"):
                cx, cy, cw, ch = j["crop"]; im = im.crop((cx, cy, cx + cw, cy + ch))
            cut = remove(im, session=session).convert("RGBA")
            cut = solid(cut)
            compose(cut).save(dst, "WEBP", quality=90, method=6)
            print("OK", j["name"])
        except Exception as e:
            print("FAIL", j["name"], e, file=sys.stderr)

if __name__ == "__main__":
    main()
