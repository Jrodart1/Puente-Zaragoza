import json
import urllib.request

API_URL = "https://bwt.cbp.gov/api/bwtnew"

req = urllib.request.Request(
    API_URL, headers={"User-Agent": "PuenteZaragozaMonitor"}
)
with urllib.request.urlopen(req, timeout=20) as resp:
    ports = json.loads(resp.read().decode("utf-8"))

print(f"Total de puertos recibidos: {len(ports)}")

for p in ports:
    texto = json.dumps(p).lower()
    if "ysleta" in texto or "zaragoza" in texto or "06240203" in texto:
        print("=== ENCONTRADO ===")
        print(json.dumps(p, indent=2))
