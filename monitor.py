import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone, timedelta

URL = "https://bwt.cbp.gov/api/bwtnew"
ARCHIVO = "data.json"
MAX_REGISTROS = 12960

# Códigos de puerto CBP (Juárez - El Paso)
PUENTES = {
    "zaragoza": {"codigo": "240203", "nombre": "Zaragoza (Ysleta)"},
    "libre": {"codigo": "240202", "nombre": "Libre (Córdova-Américas)"},
    "santafe": {"codigo": "240201", "nombre": "Santa Fe (Paso del Norte)"},
    "stanton": {"codigo": "240204", "nombre": "Stanton (Lerdo)"},
}

# Hora local de Ciudad Juárez (UTC-7 en diciembre / MST)
TZ_LOCAL = timezone(timedelta(hours=-7))


def parsear_carril(bloque):
    """Extrae minutos de espera y carriles abiertos de un bloque JSON de CBP."""
    if not bloque or not isinstance(bloque, dict):
        return None
    estado_raw = str(bloque.get("operational_status", "")).strip()
    estado = estado_raw.lower()

    if "closed" in estado:
        return {"minutos": None, "carriles": 0, "estado": "Cerrado"}

    if "no delay" in estado:
        try:
            carriles = int(bloque.get("lanes_open"))
        except (TypeError, ValueError):
            carriles = 0
        return {"minutos": 0, "carriles": carriles, "estado": estado_raw}

    try:
        minutos = int(bloque.get("delay_minutes"))
    except (TypeError, ValueError):
        minutos = None

    try:
        carriles = int(bloque.get("lanes_open"))
    except (TypeError, ValueError):
        carriles = 0

    return {
        "minutos": minutos,
        "carriles": carriles,
        "estado": estado_raw or "N/A",
    }


def extraer_datos_puente(port_data):
    veh = port_data.get("passenger_vehicle_lanes", {}) or {}
    ped = port_data.get("pedestrian_lanes", {}) or {}

    return {
        "standard": parsear_carril(veh.get("standard_lanes")),
        "ready": parsear_carril(veh.get("ready_lanes")),
        "sentri": parsear_carril(veh.get("NEXUS_SENTRI_lanes")),
        "peatonal": parsear_carril(ped.get("standard_lanes")),
    }


def obtener_cbp(intentos=3, espera=5):
    req = urllib.request.Request(
        URL,
        headers={"User-Agent": "MonitorPuentesJuarez/1.0"},
    )
    for i in range(intentos):
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            print(f"Intento {i + 1}/{intentos} falló con HTTP {e.code}: {e.reason}")
            if e.code >= 500 and i < intentos - 1:
                time.sleep(espera)
                continue
            return None
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            print(f"Intento {i + 1}/{intentos} falló por conexión o formato: {e}")
            if i < intentos - 1:
                time.sleep(espera)
                continue
            return None


def cargar_historial():
    if not os.path.exists(ARCHIVO):
        return []
    try:
        with open(ARCHIVO, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def main():
    ahora = datetime.now(TZ_LOCAL).strftime("%Y-%m-%dT%H:%M")
    respuesta = obtener_cbp()

    if not respuesta:
        print(f"[{ahora}] CBP no respondió correctamente tras varios intentos. No se actualizó {ARCHIVO}.")
        return

    mapa_puertos = {str(item.get("port_number")): item for item in respuesta}

    registro = {"fecha": ahora, "puentes": {}}
    for clave, info in PUENTES.items():
        port_data = mapa_puertos.get(info["codigo"])
        if port_data:
            registro["puentes"][clave] = extraer_datos_puente(port_data)

    if not registro["puentes"]:
        print(f"[{ahora}] La respuesta de CBP no incluyó datos para los puentes configurados. No se actualizó {ARCHIVO}.")
        return

    historial = cargar_historial()
    historial.append(registro)
    historial = historial[-MAX_REGISTROS:]

    with open(ARCHIVO, "w", encoding="utf-8") as f:
        json.dump(historial, f, ensure_ascii=False, separators=(",", ":"))

    print(f"Guardado {ahora}. Total registros: {len(historial)}")


if __name__ == "__main__":
    main()
