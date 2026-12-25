import re
import requests
import urllib3

URL = "https://puentesfronterizos.gob.mx/"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36"
    )
}

try:
    r = requests.get(URL, headers=HEADERS, timeout=20)
except requests.exceptions.SSLError:
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    r = requests.get(URL, headers=HEADERS, timeout=20, verify=False)

print("STATUS:", r.status_code, "| URL FINAL:", r.url)
html = r.text

patrones = {
    "Streams m3u8 / mp4": r'https?://[^\s"\'<>\\]+\.(?:m3u8|mp4)[^\s"\'<>\\]*',
    "Iframes": r'<iframe[^>]+src=["\']([^"\']+)["\']',
    "YouTube / Live": r'https?://(?:www\.)?(?:youtube\.com/(?:embed|live|watch)|youtu\.be)[^\s"\'<>\\]*',
    "Imágenes": r'https?://[^\s"\'<>\\]+\.(?:jpg|jpeg|png|webp)[^\s"\'<>\\]*',
    "Enlaces cámaras/puentes": r'href=["\']([^"\']*(?:camara|puente|vivo|live|video|stream|fila|linea|trafico)[^"\']*)["\']',
}

for nombre, patron in patrones.items():
    encontrados = sorted(set(re.findall(patron, html, re.IGNORECASE)))
    print(f"\n--- {nombre} ({len(encontrados)}) ---")
    for item in encontrados[:30]:
        print(item)
