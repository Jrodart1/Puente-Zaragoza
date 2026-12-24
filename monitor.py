import json
import os
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from zoneinfo import ZoneInfo

DATA_FILE = "data.json"
CBP_URL = "https://bwt.cbp.gov/xml/bwt.xml"

# Puentes de Ciudad Juárez / El Paso (códigos de puerto en CBP)
PUERTOS = {
    "zaragoza": "240201",  # Ysleta / Zaragoza
    "libre": "240202",     # Bridge of the Americas / Libre
    "santafe": "240203",   # Paso del Norte / Santa Fe
    "stanton": "240204",   # Stanton / Lerdo (DCL SENTRI)
}


def parse_carril(nodo):
    if nodo is None:
        return {"minutos": None, "estado": "N/A"}

    estado = (nodo.findtext("operational_status") or "").strip()
    delay_str = (nodo.findtext("delay_minutes") or "").strip()

    if delay_str.isdigit():
        return {"minutos": int(delay_str), "estado": estado or "Abierto"}

    if "closed" in estado.lower() or "no delay" in estado.lower():
        if "no delay" in estado.lower():
            return {"minutos": 0, "estado": "Sin demora"}
        return {"minutos": None, "estado": "Cerrado"}

    return {"minutos": None, "estado": estado or "N/A"}


def obtener_datos_cbp():
    req = urllib.request.Request(CBP_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        xml_data = resp.read()

    root = ET.fromstring(xml_data)
    tz_juarez = ZoneInfo("America/Ciudad_Juarez")
    fecha_actual = datetime.now(tz_juarez).isoformat(timespec="minutes")

    resultado = {"fecha": fecha_actual, "puentes": {}}

    for port in root.findall("port"):
        port_number = (port.findtext("port_number") or "").strip()
        for clave, codigo in PUERTOS.items():
            if port_number == codigo:
                passenger = port.find("passenger_vehicle_lanes")
                pedestrian = port.find("pedestrian_lanes")

                # Libre no tiene carril SENTRI
                if clave == "libre":
                    datos_sentri = {"minutos": None, "estado": "No aplica"}
                else:
                    datos_sentri = parse_carril(
                        passenger.find("NEXUS_SENTRI_lanes") if passenger is not None else None
                    )

                resultado["puentes"][clave] = {
                    "standard": parse_carril(
                        passenger.find("standard_lanes") if passenger is not None else None
                    ),
                    "ready": parse_carril(
                        passenger.find("ready_lanes") if passenger is not None else None
                    ),
                    "sentri": datos_sentri,
                    "peatonal": parse_carril(
                        pedestrian.find("standard_lanes") if pedestrian is not None else None
                    ),
                }

    # Pasar el carril SENTRI de Stanton hacia Santa Fe
    puentes = resultado["puentes"]
    if "stanton" in puentes and "santafe" in puentes:
        sentri_stanton = puentes["stanton"]["sentri"]
        if sentri_stanton["minutos"] is not None or sentri_stanton["estado"] != "N/A":
            puentes["santafe"]["sentri"] = sentri_stanton

    return resultado


def main():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            try:
                historial = json.load(f)
            except json.JSONDecodeError:
                historial = []
    else:
        historial = []

    nuevo_registro = obtener_datos_cbp()
    if nuevo_registro["puentes"]:
        historial.append(nuevo_registro)
        # Mantener los últimos 500 registros para que el archivo no crezca demasiado
        historial = historial[-500:]
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(historial, f, ensure_ascii=False, indent=2)
        print(f"Registro guardado: {nuevo_registro['fecha']}")
    else:
        print("No se encontraron datos de los puentes de Juárez.")


if __name__ == "__main__":
    main()
