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

        print(f"Puertos recibidos de CBP: {len(ports)}")

        for p in ports:
            port_num = str(p.get("port_number", ""))
            crossing = str(p.get("crossing_name", "")).lower()
            port_name = str(p.get("port_name", "")).lower()

            if (
                port_num == "06240203"
                or "ysleta" in crossing
                or "zaragoza" in crossing
                or "ysleta" in port_name
            ):
                print("Puerto encontrado:", port_num, "|", p.get("port_name"), "|", p.get("crossing_name"))

                pv = p.get("passenger_vehicle_lanes") or p.get("passenger_vehicles") or {}
                lanes = pv.get("standard_lanes") or {}
                delay = lanes.get("delay_minutes")
                open_lanes = lanes.get("lanes_open")
                status = str(lanes.get("operational_status", "")).lower()

                print(f"Datos crudos standard_lanes: delay={delay!r}, lanes_open={open_lanes!r}, status={status!r}")

                carriles = int(open_lanes) if str(open_lanes).isdigit() else 0

                if str(delay).isdigit():
                    return int(delay), carriles
                if "no delay" in status:
                    return 0, carriles

                print("Estructura completa de pv:", pv)
                return None, None

        print("No se encontró Ysleta/Zaragoza en la lista de puertos.")
    except Exception as e:
        print(f"Error al consultar la API: {e}")
    return None, None


def main():
    minutos, carriles = get_zaragoza_data()
    if minutos is None:
        print("No se pudo obtener el tiempo de espera. No se guardará registro.")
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

    historial.append({"fecha": ahora, "minutos": minutos, "carriles": carriles})
    historial = historial[-1700:]

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(historial, f, indent=2)

    print(f"Guardado exitoso: {ahora} - {minutos} min ({carriles} carriles)")


if __name__ == "__main__":
    main()
