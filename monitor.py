import json
import os
import urllib.request
from datetime import datetime, timezone, timedelta

API_URL = "https://bwt.cbp.gov/api/bwtnew"
DATA_FILE = "data.json"
JUAREZ_TZ = timezone(timedelta(hours=-7))


def get_zaragoza_data():
    req = urllib.request.Request(
        API_URL, headers={"User-Agent": "PuenteZaragozaMonitor"}
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        ports = json.loads(resp.read().decode("utf-8"))

    for p in ports:
        port_num = str(p.get("port_number", ""))
        # ID oficial para El Paso - Ysleta (Zaragoza)
        if port_num == "06240203":
            # Intentar obtener el tiempo de vehículos particulares
            comm_delays = p.get("passenger_vehicles", {}).get("standard_hours", {})
            delay = comm_delays.get("delay_minutes")
            if delay is not None:
                return delay
    return None


def main():
    minutos = get_zaragoza_data()
    if minutos is None:
        print("No se pudo obtener el tiempo de espera.")
        return

    ahora = datetime.now(JUAREZ_TZ).strftime("%Y-%m-%dT%H:%M")

    historial = []
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            try:
                historial = json.load(f)
                if not isinstance(historial, list):
                    historial = []
            except json.JSONDecodeError:
                historial = []

    # Evitar duplicados exactos consecutivos
    if historial and historial[-1].get("minutos") == minutos:
        print(f"Tiempo sin cambios ({minutos} min). No se agrega al historial.")
        return

    historial.append({"fecha": ahora, "minutos": minutos, "carriles": 4})
    # Mantener un historial manejable de registros recientes
    historial = historial[-500:]

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(historial, f, indent=2)

    print(f"Guardado exitoso: {ahora} - {minutos} min")


if __name__ == "__main__":
    main()
