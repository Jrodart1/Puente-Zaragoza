import html
import re
import subprocess
from datetime import datetime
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
    ("zaragoza_1", "Zaragoza 1 (m3u8)", "https://zoocams.elpasozoo.org/BridgeZaragoza1.m3u8"),
    ("zaragoza_2", "Zaragoza 2 (m3u8)", "https://zoocams.elpasozoo.org/BridgeZaragoza2.m3u8"),
    ("zaragoza_3", "Zaragoza 3 (m3u8)", "https://zoocams.elpasozoo.org/BridgeZaragoza3.m3u8"),
    ("pdn_1",      "Paso del Norte 1 (m3u8)", "https://zoocams.elpasozoo.org/bridgepdn1.m3u8"),
    ("santafe_3",  "Santa Fe 3 (m3u8)", "https://zoocams.elpasozoo.org/bridgesantafe3.m3u8"),
    ("santafe_4",  "Santa Fe 4 (m3u8)", "https://zoocams.elpasozoo.org/bridgesantafe4.m3u8"),
    ("stanton_1",  "Stanton 1 (m3u8)", "https://zoocams.elpasozoo.org/BridgeStanton1.m3u8"),
    ("stanton_2",  "Stanton 2 (m3u8)", "https://zoocams.elpasozoo.org/BridgeStanton2.m3u8"),
    ("stanton_3",  "Stanton 3 (m3u8)", "https://zoocams.elpasozoo.org/BridgeStanton3.m3u8"),
]

CAMARAS_JPG = [
    ("ep_zbc02", "El Paso Zaragoza zbc02 (JPG)", "http://zbc02.elpasotexas.gov/axis-cgi/jpg/image.cgi?resolution=4CIF"),
    ("ep_pdnc02", "El Paso PDN pdnc02 (JPG)", "http://pdnc02.elpasotexas.gov/axis-cgi/jpg/image.cgi?resolution=4CIF"),
]

# 1) Revisar camaras-en-vivo.php por si trae más cámaras (ej. Puente Libre) o etiquetas
print("=== Revisando camaras-en-vivo.php ===")
try:
    r = requests.get("https://www.puentesfronterizos.gob.mx/camaras-en-vivo.php", headers=HEADERS, timeout=20, verify=False)
    print("STATUS:", r.status_code, "| LEN:", len(r.text))
    extras = sorted(set(re.findall(
        r'https?://[^\s"\'<>\\]*(?:m3u8|axis-cgi|image\.cgi|camstreamer|youtube\.com/embed)[^\s"\'<>\\]*',
        r.text, re.IGNORECASE
    )))
    print(f"Enlaces encontrados en camaras-en-vivo.php ({len(extras)}):")
    for e in extras[:40]:
        print("  ", e)
except Exception as e:
    print("ERROR camaras-en-vivo:", e)

# 2) Probar fotos directas de El Paso (Axis CGI)
resultados = []
print("\n=== Capturando JPG directos ===")
for clave, nombre, url in CAMARAS_JPG:
    destino = OUT_DIR / f"{clave}.jpg"
    try:
        r = requests.get(url, headers=HEADERS, timeout=15)
        ctype = r.headers.get("Content-Type", "")
        if r.status_code == 200 and "image" in ctype.lower() and len(r.content) > 2000:
            destino.write_bytes(r.content)
            print(f"[OK] {clave}: {len(r.content)} bytes ({ctype})")
            resultados.append((clave, nombre, url, True, f"{len(r.content)//1024} KB"))
        else:
            print(f"[FAIL] {clave}: HTTP {r.status_code} | {ctype} | {len(r.content)} bytes")
            resultados.append((clave, nombre, url, False, f"HTTP {r.status_code}"))
    except Exception as e:
        print(f"[ERROR] {clave}: {e}")
        resultados.append((clave, nombre, url, False, str(e)[:80]))

# 3) Probar 1 frame de cada stream .m3u8 con ffmpeg
print("\n=== Capturando frames HLS (.m3u8) ===")
for clave, nombre, url in CAMARAS_M3U8:
    destino = OUT_DIR / f"{clave}.jpg"
    cmd = [
        "ffmpeg", "-y", "-nostdin", "-loglevel", "error",
        "-user_agent", HEADERS["User-Agent"],
        "-headers", "Referer: https://puentesfronterizos.gob.mx/\r\n",
        "-i", url,
        "-frames:v", "1",
        "-q:v", "3",
        str(destino),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=25)
        if proc.returncode == 0 and destino.exists() and destino.stat().st_size > 2000:
            kb = destino.stat().st_size // 1024
            print(f"[OK] {clave}: {kb} KB")
            resultados.append((clave, nombre, url, True, f"{kb} KB"))
        else:
            err = (proc.stderr or "Sin salida").strip().splitlines()[-1][:100] if proc.stderr else f"code {proc.returncode}"
            print(f"[FAIL] {clave}: {err}")
            resultados.append((clave, nombre, url, False, err))
    except subprocess.TimeoutExpired:
        print(f"[TIMEOUT] {clave}")
        resultados.append((clave, nombre, url, False, "Timeout (>25s)"))
    except Exception as e:
        print(f"[ERROR] {clave}: {e}")
        resultados.append((clave, nombre, url, False, str(e)[:80]))

# 4) Generar galería HTML temporal para verlas todas juntas desde el cel
ahora = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
tarjetas = []
for clave, nombre, url, ok, info in resultados:
    cuerpo = (
        f'<img src="{clave}.jpg?t={int(datetime.utcnow().timestamp())}" alt="{html.escape(nombre)}" />'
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
