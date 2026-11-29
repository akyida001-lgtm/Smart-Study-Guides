"""After `npx cap add android`, replace the default Android icons with the SSG Admin logo.

Run from the admin-apk folder:  python make_android_icons.py
"""
import os

from PIL import Image

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, "..", "flask_app", "static", "img")
logo = Image.open(os.path.join(SRC, "logo-mark.png")).convert("RGBA")
full = Image.open(os.path.join(SRC, "admin-icon-maskable-512.png")).convert("RGBA")
res = os.path.join(ROOT, "android", "app", "src", "main", "res")

launcher = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}
foreground = {"mdpi": 108, "hdpi": 162, "xhdpi": 216, "xxhdpi": 324, "xxxhdpi": 432}

for d, px in launcher.items():
    folder = os.path.join(res, f"mipmap-{d}")
    os.makedirs(folder, exist_ok=True)
    img = full.resize((px, px), Image.LANCZOS)
    img.save(os.path.join(folder, "ic_launcher.png"))
    img.save(os.path.join(folder, "ic_launcher_round.png"))
for d, px in foreground.items():
    folder = os.path.join(res, f"mipmap-{d}")
    canvas = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    inner = int(px * 0.56)                         # keep the logo inside the safe zone of adaptive icons
    canvas.alpha_composite(logo.resize((inner, inner), Image.LANCZOS), ((px - inner) // 2, (px - inner) // 2))
    canvas.save(os.path.join(folder, "ic_launcher_foreground.png"))

values = os.path.join(res, "values")
os.makedirs(values, exist_ok=True)
with open(os.path.join(values, "ic_launcher_background.xml"), "w", encoding="utf-8") as f:
    f.write('<?xml version="1.0" encoding="utf-8"?>\n<resources>\n    <color name="ic_launcher_background">#08111F</color>\n</resources>\n')
print("Android icons written")
