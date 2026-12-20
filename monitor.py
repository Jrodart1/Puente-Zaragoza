import json, os
import urllib.request
from datetime import datetime, timezone, timedelta

API_URL = "https://bwt.cbp.gov/api/bwtnew"
DATA_FILE = "data.json"
JUAREZ_TZ = timezone(timedelta(hours=-7))

def parse_minutes(lane_dict):
    if not isinstance(lane_dict, dict):
        return None
    val = str(lane_dict.get("delay_minutes", ""))
    return int(val) if val.isdigit() else None

def get_zaragoza_data():
    req = urllib.request.Request(
        API_URL,
        headers={"User-Agent": "PuenteZaragozaMonitor/1.0"}
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        ports = json.loads(resp.read().decode('utf-8'))
    
    for p in ports:
        port_num = str(p.get("port_number", ""))
        if port_num == "240203":
            lanes = p.get("passenger_vehicles", {}).get("standard_lanes", [])
            for l in lanes:
                if l.get("lane_name") == "Ready Lane":
                    return parse_minutes(l)
    return None

def main():
    minutos = get_zaragoza_data()
    if minutos is None:
        print("No se pudo obtener el tiempo de espera.")
        return

    ahora = datetime.now(JUAREZ_TZ).isoformat(timespec='minutes')
    
    historial = []
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, 'r', encoding='utf-8') as f:
            try:
                historial = json.load(f)
                if not isinstance(historial, list):
                    historial = []
            except json.JSONDecodeError:
                historial = []

    historial.append({
        "fecha": ahora,
        "minutos": minutos,
        "carriles": 4
    })

    historial = historial[-1500:]

    with open(DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(historial, f, indent=2)
    
    print(f"Guardado: {ahora} - {minutos} min")

if __name__ == "__main__":
    main()
