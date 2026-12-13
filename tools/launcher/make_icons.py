from PIL import Image, ImageDraw
src = Image.open("icon_src.jpg").convert("RGB")
NAVY = src.getpixel((512, 100))          # rounded-square navy
OUTER = src.getpixel((3, 3))             # outer background
print("navy", NAVY, "outer", OUTER)

def square_crop(cx, cy, half):
    return src.crop((cx - half, cy - half, cx + half, cy + half))

# full icon: rounded square (bbox ~73,63 - 950,940) centred, small padding
full = square_crop(511, 501, 450)
# tight crop for small sizes: the hourglass (white bbox 299,161 - 725,846) with some margin
tight = square_crop(512, 503, 372)

def rounded(img, size, radius_frac=0.22):
    img = img.resize((size, size), Image.LANCZOS).convert("RGBA")
    m = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, size * 4 - 1, size * 4 - 1), radius=int(size * 4 * radius_frac), fill=255)
    img.putalpha(m.resize((size, size), Image.LANCZOS))
    return img

sizes = [16, 24, 32, 48, 64, 128, 256]
frames = []
for s in sizes:
    base = tight if s <= 32 else full
    frames.append(rounded(base, s))
frames[-1].save("../../DTXify.ico", format="ICO", sizes=[(s, s) for s in sizes], append_images=frames[:-1])

