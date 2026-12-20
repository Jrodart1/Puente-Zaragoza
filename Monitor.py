import json
import os
import urllib.request
from datetime import datetime, timezone, timedelta

API_URL = "https://bwt.cbp.gov/api/bwtnew"
DATA_FILE = "data.json"
END_DATE = "2027-01-04"
JUAREZ_TZ = timezone(timedelta(hours=-7))

def parse_minutes(lane_dict):
    if not isinstance(lane_dict, dict):
        return None
    val = str(lane_dict.get("delay_minutes", "")).strip()
    return int(val) if val.isdigit() else None

def get_zaragoza_data():
    req = urllib.request.Request(
        API_URL,
        headers={"User-Agent": "PuenteZaragozaMonitor/1.0"}
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        ports = json.loads(resp.read().decode("utf-8"))

    for p in ports:
        port_num = str(p.get("port_number", ""))
        crossing = str(p.get("crossing_name", "")).lower()
        if port_num == "240203" or "ysleta" in crossing:
            pv = p.get("passenger_vehicle_lanes", {}) or {}
            return {
                "estado": p.get("port_status", "Desconocido"),
                "estandar_min": parse_minutes(pv.get("standard_lanes")),
                "ready_min": parse_minutes(pv.get("ready_lanes")),
                "sentri_min": parse_minutes(pv.get("NEXUS_SENTRI_lanes")),
                "carriles_estandar": (pv.get("standard_lanes") or {}).get("lanes_open", ""),
                "carriles_ready": (pv.get("ready_lanes") or {}).get("lanes_open", ""),
                "actualizacion_cbp": p.get("date", ""),
            }
    return None

def main():
    now_local = datetime.now(JUAREZ_TZ)
    if now_local.strftime("%Y-%m-%d") > END_DATE:
        print("Fecha límite alcanzada.")
        return

    history = []
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            try:
                history = json.load(f)
            except json.JSONDecodeError:
                history = []

    current = get_zaragoza_data()
    if not current:
        return

    prev = history[-1] if history else None
    delta_estandar = None
    if prev and current["estandar_min"] is not None and prev.get("estandar_min") is not None:
        delta_estandar = current["estandar_min"] - prev["estandar_min"]

    entry = {
        "timestamp": now_local.strftime("%Y-%m-%d %H:%M"),
        **current,
        "delta_estandar": delta_estandar,
    }
    history.append(entry)
    history = history[-200:]
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()
