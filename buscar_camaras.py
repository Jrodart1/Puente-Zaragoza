from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

IN_DIR = Path("cams_regreso")
OUT_DIR = Path("cams_test")
OUT_DIR.mkdir(exist_ok=True)

CLAVES = ["zaragoza_2", "zaragoza_1", "zaragoza_3", "pdn_1", "stanton_3"]

for clave in CLAVES:
    origen = IN_DIR / f"{clave}.jpg"
    if not origen.exists():
        print(f"[SKIP] No existe {origen}")
        continue

    img = Image.open(origen).convert("RGBA")
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    w, h = img.size

    tam = max(14, int(h * 0.032))
    try:
        font = ImageFont.load_default(size=tam)
    except TypeError:
        font = ImageFont.load_default()

    for pct in range(0, 101, 10):
        x = int(w * pct / 100)
        y = int(h * pct / 100)
        fuerte = (pct % 20 == 0)

        # Líneas verticales X (verde) y horizontales Y (amarillo)
        draw.line([(x, 0), (x, h)], fill=(0, 255, 160, 185 if fuerte else 95), width=2 if fuerte else 1)
        draw.line([(0, y), (w, y)], fill=(255, 220, 80, 185 if fuerte else 95), width=2 if fuerte else 1)

        if 0 < pct < 100:
            txt = f"{pct}"
            bx = draw.textbbox((0, 0), txt, font=font)
            tw, th = bx[2] - bx[0], bx[3] - bx[1]

            # Etiqueta X arriba
            draw.rectangle([x - tw // 2 - 4, 2, x + tw // 2 + 4, th + 10], fill=(0, 0, 0, 200))
            draw.text((x - tw // 2, 4), txt, fill=(0, 255, 160, 255), font=font)

            # Etiqueta Y izquierda
            draw.rectangle([2, y - th // 2 - 4, tw + 10, y + th // 2 + 4], fill=(0, 0, 0, 200))
            draw.text((6, y - th // 2 - 2), txt, fill=(255, 220, 80, 255), font=font)

    salida = Image.alpha_composite(img, overlay).convert("RGB")
    destino = OUT_DIR / f"grid_{clave}.jpg"
    salida.save(destino, quality=85)
    print(f"[OK] {destino} ({w}x{h})")
