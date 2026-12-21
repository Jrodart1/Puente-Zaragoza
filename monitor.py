import json
import os
import urllib.request
from datetime import datetime, timezone, timedelta

API_URL = "https://bwt.cbp.gov/api/bwtnew"
DATA_FILE = "data.json"
JUAREZ_TZ = timezone(timedelta(hours=-7))


def get_zaragoza_data():
    try:
        req = urllib.request.Request(
            API_URL, headers={"User-Agent": "PuenteZaragozaMonitor"}
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            ports = json.loads(resp.read().decode("utf-8"))

        for p in ports:
            port_num = str(p.get("port_number", ""))
            # ID oficial para El Paso - Ysleta (Zaragoza)
            if port_num == "06240203":
                comm_delays = p.get("passenger_vehicles", {}).get("standard_hours", {})
                delay = comm_delays.get("delay_minutes")
                if delay is not None:
                    return delay
    except Exception as e:
        print(f"Error al consultar la API: {e}")
    return None


def main():
    minutos = get_zaragoza_data()
    # Si falla la consulta, usamos -1 para indicar que no hay datos disponibles pero crear el archivo
    if minutos is None:
        minutos = -1
        print("No se pudo obtener el tiempo de espera. Se registrará valor de respaldo.")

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

    historial.append({"fecha": ahora, "minutos": minutos, "carriles": 4})
    historial = historial[-1700:]

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(historial, f, indent=2)

    print(f"Guardado exitoso: {ahora} - {minutos} min")


if __name__ == "__main__":
    main()
