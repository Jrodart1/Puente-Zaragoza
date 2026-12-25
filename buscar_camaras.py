import re
from urllib.parse import urljoin
import requests
import urllib3

BASE = "https://puentesfronterizos.gob.mx"
PAGINAS = [
    "/",
    "/reporte-de-puentes-fronterizos-ciudad-juarez.php",
    "/puente-internacional-zaragoza-ysleta.php",
    "/puente-internacional-paso-del-norte.php",
    "/puente-internacional-lerdo-stanton.php",
    "/puente-internacional-guadalupe-tornillo.php",
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36"
    )
}

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


def bajar(url):
    try:
        return requests.get(url, headers=HEADERS, timeout=20)
    except requests.exceptions.SSLError:
        return requests.get(url, headers=HEADERS, timeout=20, verify=False)


# 1) Los enlaces que se cortaron en la portada (después de data2025.php)
r_home = bajar(BASE + "/")
links_home = sorted(set(re.findall(
    r'href=["\']([^"\']*(?:camara|puente|vivo|live|video|stream|fila|linea|trafico)[^"\']*)["\']',
    r_home.text, re.IGNORECASE
)))
print(f"=== PORTADA: últimos enlaces ({len(links_home)} totales) ===")
for item in links_home[28:]:
    print("  ", item)

# 2) Escaneo a fondo de las páginas de reporte y de cada puente
patrones = {
    "Iframes/video/source": r'<(?:iframe|video|source|embed)[^>]+(?:data-)?src=["\']([^"\']+)["\']',
    "Streams/cams/players": r'(?:(?:rtsp|rtmp)://[^\s"\'<>\\]+|(?:https?:|//)[^\s"\'<>\\]*(?:m3u8|mp4|flv|mjpg|mjpeg|stream|live|camara|camera|youtube|youtu\.be|vimeo|twitch|snapshot|cgi-bin|hls|wowza|ipcam|angelcam)[^\s"\'<>\\]*)',
    "Enlaces internos/externos clave": r'href=["\']([^"\']*(?:cam|vivo|live|video|stream|fila|tiempo|espera|reporte|trafico|map|youtu)[^"\']*)["\']',
    "Scripts no genéricos": r'<script[^>]+src=["\']([^"\']+)["\']',
    "AJAX/API (.php/.json)": r'["\']([^"\']*(?:ajax|api|cam|reporte|fila|espera|tiempo|trafico)[^"\']*\.(?:php|json)(?:\?[^"\']*)?)["\']',
    "Imágenes (sin banners)": r'<img[^>]+(?:data-)?src=["\']([^"\']+)["\']',
}

for ruta in PAGINAS[1:]:
    print(f"\n=== {ruta} ===")
    try:
        r = bajar(urljoin(BASE, ruta))
    except Exception as e:
        print("ERROR:", e)
        continue

    print(f"STATUS: {r.status_code} | LEN: {len(r.text)}")
    html = r.text

    for nombre, patron in patrones.items():
        encontrados = sorted(set(re.findall(patron, html, re.IGNORECASE)))
        if nombre == "Imágenes (sin banners)":
            encontrados = [
                x for x in encontrados
                if not re.search(r'(?:banners|logo|icon|redes|facebook|twitter|instagram|whatsapp|btn|flecha)', x, re.I)
            ]
        if nombre == "Scripts no genéricos":
            encontrados = [
                x for x in encontrados
                if not re.search(r'(?:jquery|bootstrap|popper|fontawesome|gtag|analytics|modernizr)', x, re.I)
            ]
        if encontrados:
            print(f"-- {nombre} ({len(encontrados)}) --")
            for item in encontrados[:20]:
                print("  ", item)

    if "reporte-de-puentes" in ruta:
        menciones = re.findall(
            r'.{0,60}(?:camara|cámara|en vivo|video|fila|espera|minuto|iframe|fetch|ajax).{0,80}',
            html, re.IGNORECASE
        )
        vistos = []
        for m in menciones:
            limpio = re.sub(r'\s+', ' ', m).strip()
            if limpio not in vistos:
                vistos.append(limpio)
            if len(vistos) >= 15:
                break
        if vistos:
            print(f"-- Menciones en HTML reporte ({len(vistos)}) --")
            for v in vistos:
                print("  ", v[:180])

# 3) Vistazo rápido a data.php
print("\n=== /data.php ===")
try:
    r = bajar(BASE + "/data.php")
    print("STATUS:", r.status_code, "| TYPE:", r.headers.get("Content-Type"))
    print(r.text[:600])
except Exception as e:
    print("ERROR:", e)
