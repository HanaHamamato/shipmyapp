from pathlib import Path


def make_icon(folder, config):
    from PIL import Image, ImageDraw, ImageFont

    folder = Path(folder)
    target = folder / "icon.ico"
    source = folder / config["icon"] if config["icon"] else None
    if source and source.suffix.lower() == ".ico":
        return config["icon"]
    if not source and target.exists():
        return "icon.ico"

    if source:
        image = Image.open(source).convert("RGBA")
        side = max(image.size)
        square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        square.paste(image, ((side - image.width) // 2, (side - image.height) // 2))
    else:
        total = sum(map(ord, config["name"]))
        colors = ["#4f46e5", "#0d9488", "#db2777", "#ea580c", "#2563eb", "#7c3aed"]
        square = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
        draw = ImageDraw.Draw(square)
        draw.rounded_rectangle((0, 0, 255, 255), 56, fill=colors[total % len(colors)])
        font = ImageFont.load_default(size=160)
        draw.text((128, 128), (config["name"] or "A")[0].upper(), font=font, fill="white", anchor="mm")

    square.save(target, sizes=[(n, n) for n in (16, 32, 48, 64, 128, 256)])
    return "icon.ico"
