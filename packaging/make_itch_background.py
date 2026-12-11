# itch page wallpaper: the machine icons, faint, on the app's dark ground, seamless tile.
import glob, sys
from PIL import Image
T, STEP, H, ALPHA = 960, 240, 58, 0.18
names = ["gb","c64","nes","zx-spectrum","md","a2600","amiga","gba","snes","cpc","sms","msx",
         "vic20","gg","pce","vb","ngp","ws","a7800","plus4"]
icons = []
for n in names:
    im = Image.open(f"static/icons/trim/{n}.png").convert("RGBA")
    w = round(im.width * H / im.height)
    if w > 100: w, h = 100, round(im.height * 100 / im.width)
    else: h = H
    im = im.resize((w, h), Image.LANCZOS)
    a = im.getchannel("A").point(lambda v: int(v * ALPHA)); im.putalpha(a)
    icons.append(im)
tile = Image.new("RGBA", (T, T), (14, 14, 17, 255))
k = 0
for r in range(T // STEP):
    for c in range(T // STEP):
        cx = STEP // 2 + c * STEP + (STEP // 2 if r % 2 else 0)
        cy = STEP // 2 + r * STEP
        im = icons[k % len(icons)]; k += 7          # step through the list so neighbours differ
        for dx in (-T, 0, T):
            x, y = cx - im.width // 2 + dx, cy - im.height // 2
            if x < T and x + im.width > 0: tile.alpha_composite(im, (max(x, 0), y), (max(-x, 0), 0))
tile.convert("RGB").save(sys.argv[1], optimize=True)
