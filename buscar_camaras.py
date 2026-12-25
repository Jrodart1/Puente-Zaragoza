import html
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

OUT_DIR = Path("cams_test")
OUT_DIR.mkdir(exist_ok=True)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
    ),
    "Referer": "https://puentesfronterizos.gob.mx/",
}

CAMARAS_M3U8 = [
    ("zaragoza_1", "Zaragoza 1", "https://zoocams.elpasozoo.org/BridgeZaragoza1.m3u8"),
    ("zaragoza_2", "Zaragoza 2", "https://zoocams.elpasozoo.org/BridgeZaragoza2.m3u8"),
    ("zaragoza_3", "Zaragoza 3", "https://zoocams.elpasozoo.org/BridgeZaragoza3.m3u8"),
    ("pdn_1",      "Paso del Norte 1", "https://zoocams.elpasozoo.org/bridgepdn1.m3u8"),
    ("santafe_3",  "Santa Fe 3", "https://zoocams.elpasozoo.org/bridgesantafe3.m3u8"),
    ("santafe_4",  "Santa Fe 4", "https://zoocams.elpasozoo.org/bridgesantafe4.m3u8"),
    ("stanton_1",  "Stanton 1", "https://zoocams.elpasozoo.org/BridgeStanton1.m3u8"),
    ("stanton_2",  "Stanton 2", "https://zoocams.elpasozoo.org/BridgeStanton2.m3u8"),
    ("stanton_3",  "Stanton 3", "https://zoocams.elpasozoo.org/BridgeStanton3.m3u8"),
]

CAMSTREAMER_EXTRA = [
    "https://camstreamer.com/embed/VGvwCDk2Q3llvv72dI1eSvdoBOiZZ7jnQgV1zvN7",
    "https://camstreamer.com/embed/pgoN0P9OWpB4C7mWffML3EraMCfHKjDnRGwjQO0p",
    "https://camstreamer.com/embed/uixDU3cVNl3OkKDDdEqOIkoiuBMeD2mSznGq0wUu",
]


def limpiar_texto(fragmento):
    sin_tags = re.sub(r"<[^>]+>", " ", fragmento)
    sin_espacios = re.sub(r"\s+", " ", html.unescape(sin_tags)).strip()
    return sin_espacios[-120:]


# 1) Etiquetas de cada cámara en camaras-en-vivo.php
print("=== Etiquetas en camaras-en-vivo.php ===")
try:
    r = requests.get(
        "https://www.puentesfronterizos.gob.mx/camaras-en-vivo.php",
        headers=HEADERS,
        timeout=20,
        verify=False,
    )
    pag = r.text
    patron = r"https?://(?:zoocams\.elpasozoo\.org/[^\s\"'<>]+\.m3u8|camstreamer\.com/embed/[A-Za-z0-9]+|www\.youtube\.com/embed/[A-Za-z0-9_-]+)"
    vistos = set()
    for m in re.finditer(patron, pag, re.IGNORECASE):
        url = m.group(0)
        if url in vistos:
            continue
        vistos.add(url)
        contexto = limpiar_texto(pag[max(0, m.start() - 250):m.start()])
        print(f"  {url}\n    <- {contexto}")
except Exception as e:
    print("ERROR leyendo camaras-en-vivo.php:", e)

# 2) Revisar si los 3 camstreamer extra exponen imagen o .m3u8
print("\n=== Revisando 3 camstreamer extra ===")
for url in CAMSTREAMER_EXTRA:
    try:
        rc = requests.get(url, headers=HEADERS, timeout=12)
        titulo = re.findall(r"<title[^>]*>(.*?)</title>", rc.text, re.IGNORECASE | re.DOTALL)
        titulo_txt = re.sub(r"\s+", " ", html.unescape(titulo[0])).strip() if titulo else "sin título"
        media = sorted(set(re.findall(
            r"https?://[^\s\"'<>\\]+\.(?:m3u8|jpg|jpeg|png|webp)[^\s\"'<>\\]*",
            rc.text,
            re.IGNORECASE,
        )))
        print(f"  {url} -> HTTP {rc.status_code} | {titulo_txt} | media: {len(media)}")
        for item in media[:5]:
            print(f"     {item}")
    except Exception as e:
        print(f"  {url} -> ERROR: {e}")

# 3) Capturar 1 frame de cada stream .m3u8 con ffmpeg
print("\n=== Capturando frames HLS (.m3u8) ===")
resultados = []
for clave, nombre, url in CAMARAS_M3U8:
    destino = OUT_DIR / f"{clave}.jpg"
    intentos = [
        [
            "ffmpeg", "-y", "-nostdin", "-loglevel", "error",
            "-user_agent", HEADERS["User-Agent"],
            "-headers", "Referer: https://puentesfronterizos.gob.mx/\r\n",
            "-i", url,
            "-frames:v", "1", "-q:v", "3",
            str(destino),
        ],
        [
            "ffmpeg", "-y", "-nostdin", "-loglevel", "error",
            "-i", url,
            "-frames:v", "1", "-q:v", "3",
            str(destino),
        ],
    ]

    ok = False
    detalle = ""
    for cmd in intentos:
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=25)
            if proc.returncode == 0 and destino.exists() and destino.stat().st_size > 2000:
                kb = destino.stat().st_size // 1024
                print(f"[OK] {clave}: {kb} KB")
                ok = True
                detalle = f"{kb} KB"
                break
            lineas = (proc.stderr or "").strip().splitlines()
            detalle = lineas[-1][:110] if lineas else f"code {proc.returncode}"
        except subprocess.TimeoutExpired:
            detalle = "Timeout (>25s)"
        except Exception as e:
            detalle = str(e)[:110]

    if not ok:
        print(f"[FAIL] {clave}: {detalle}")
    resultados.append((clave, nombre, url, ok, detalle))

# 4) Generar galería HTML temporal
ahora_dt = datetime.now(timezone.utc)
ahora = ahora_dt.strftime("%Y-%m-%d %H:%M UTC")
ts = int(ahora_dt.timestamp())

tarjetas = []
for clave, nombre, url, ok, info in resultados:
    cuerpo = (
        f'<img src="{clave}.jpg?t={ts}" alt="{html.escape(nombre)}" />'
        if ok else f'<div class="fail">No respondió: {html.escape(info)}</div>'
    )
    tarjetas.append(f"""
    <div class="card {'ok' if ok else 'bad'}">
      <div class="head"><strong>{html.escape(nombre)}</strong><span>{html.escape(clave)} · {html.escape(info)}</span></div>
      {cuerpo}
      <div class="url">{html.escape(url)}</div>
    </div>
    """)

galeria = f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Prueba Cámaras</title>
<style>
  body {{ background:#0d1117; color:#e6edf3; font-family:sans-serif; padding:12px; max-width:760px; margin:0 auto; }}
  h1 {{ font-size:20px; margin-bottom:4px; }}
  p {{ color:#8b949e; font-size:13px; margin-bottom:14px; }}
  .card {{ background:#161b22; border:1px solid #30363d; border-radius:10px; margin-bottom:14px; overflow:hidden; }}
  .card.ok {{ border-color:#2ea043; }}
  .head {{ display:flex; justify-content:space-between; gap:8px; padding:10px 12px; font-size:13px; flex-wrap:wrap; }}
  .head span {{ color:#8b949e; }}
  img {{ width:100%; display:block; background:#000; }}
  .fail {{ padding:20px 12px; color:#f85149; font-size:13px; }}
  .url {{ padding:6px 12px; font-size:11px; color:#8b949e; word-break:break-all; }}
</style>
</head>
<body>
  <h1>Prueba de cámaras ({ahora})</h1>
  <p>Revisa cuáles están activas y apuntan de El Paso hacia Juárez (norte → sur).</p>
  {''.join(tarjetas)}
</body>
</html>
"""
(OUT_DIR / "galeria.html").write_text(galeria, encoding="utf-8")
print("\nGalería generada en cams_test/galeria.html")
