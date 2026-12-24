import json
import os
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from zoneinfo import ZoneInfo

DATA_FILE = "data.json"
CBP_JSON_URL = "https://bwt.cbp.gov/api/bwtnew"
CBP_XML_URL = "https://bwt.cbp.gov/xml/bwt.xml"

# Puentes de Ciudad Juárez / El Paso (códigos de puerto en CBP)
PUERTOS = {
    "santafe": "240201",   # Paso del Norte / Santa Fe
    "libre": "240202",     # Bridge of the Americas / Libre
    "zaragoza": "240203",  # Ysleta / Zaragoza
    "stanton": "240204",   # Stanton / Lerdo (DCL SENTRI)
}


def parse_carril_dict(datos):
    if not isinstance(datos, dict):
        return {"minutos": None, "estado": "N/A"}

    estado = str(datos.get("operational_status") or "").strip()
    raw_delay = datos.get("delay_minutes")
    delay_str = "" if raw_delay is None else str(raw_delay).strip()

    if delay_str.isdigit():
        return {"minutos": int(delay_str), "estado": estado or "Abierto"}

    if "closed" in estado.lower() or "no delay" in estado.lower():
        if "no delay" in estado.lower():
            return {"minutos": 0, "estado": "Sin demora"}
        return {"minutos": None, "estado": "Cerrado"}

    return {"minutos": None, "estado": estado or "N/A"}


def parse_carril_xml(nodo):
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


def aplicar_reglas_locales(puentes):
    # Asegurar que Libre nunca guarde SENTRI
    if "libre" in puentes:
        puentes["libre"]["sentri"] = {"minutos": None, "estado": "No aplica"}

    # Pasar el carril SENTRI de Stanton hacia Santa Fe
    if "stanton" in puentes and "santafe" in puentes:
        sentri_stanton = puentes["stanton"]["sentri"]
        if sentri_stanton["minutos"] is not None or sentri_stanton["estado"] not in ("N/A", "Update Pending"):
            puentes["santafe"]["sentri"] = dict(sentri_stanton)

    return puentes


def obtener_datos_cbp_json():
    req = urllib.request.Request(CBP_JSON_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    puentes = {}
    for port in data:
        port_number = str(port.get("port_number") or "").strip()
        for clave, codigo in PUERTOS.items():
            if port_number == codigo:
                passenger = port.get("passenger_vehicle_lanes") or {}
                pedestrian = port.get("pedestrian_lanes") or {}

                if clave == "zaragoza":
                    print("DEBUG ZARAGOZA JSON:", json.dumps(passenger, ensure_ascii=False))

                # Buscar NEXUS_SENTRI_lanes (con respaldo por si cambia el nombre)
                sentri_raw = (
                    passenger.get("NEXUS_SENTRI_lanes")
                    or passenger.get("NEXUS_SENTRI")
                    or passenger.get("sentri_lanes")
                )

                puentes[clave] = {
                    "standard": parse_carril_dict(passenger.get("standard_lanes")),
                    "ready": parse_carril_dict(passenger.get("ready_lanes")),
                    "sentri": (
                        {"minutos": None, "estado": "No aplica"}
                        if clave == "libre"
                        else parse_carril_dict(sentri_raw)
                    ),
                    "peatonal": parse_carril_dict(pedestrian.get("standard_lanes")),
                }

    return aplicar_reglas_locales(puentes)


def obtener_datos_cbp_xml():
    req = urllib.request.Request(CBP_XML_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        xml_data = resp.read()

    root = ET.fromstring(xml_data)
    puentes = {}

    for port in root.findall("port"):
        port_number = (port.findtext("port_number") or "").strip()
        for clave, codigo in PUERTOS.items():
            if port_number == codigo:
                passenger = port.find("passenger_vehicle_lanes")
                pedestrian = port.find("pedestrian_lanes")

                if clave == "zaragoza" and passenger is not None:
                    print("DEBUG ZARAGOZA XML:", ET.tostring(passenger, encoding="unicode"))

                if clave == "libre":
                    datos_sentri = {"minutos": None, "estado": "No aplica"}
                else:
                    datos_sentri = parse_carril_xml(
                        passenger.find("NEXUS_SENTRI_lanes") if passenger is not None else None
                    )

                puentes[clave] = {
                    "standard": parse_carril_xml(
                        passenger.find("standard_lanes") if passenger is not None else None
                    ),
                    "ready": parse_carril_xml(
                        passenger.find("ready_lanes") if passenger is not None else None
                    ),
                    "sentri": datos_sentri,
                    "peatonal": parse_carril_xml(
                        pedestrian.find("standard_lanes") if pedestrian is not None else None
                    ),
                }

    return aplicar_reglas_locales(puentes)


def obtener_datos_cbp():
    tz_juarez = ZoneInfo("America/Ciudad_Juarez")
    fecha_actual = datetime.now(tz_juarez).isoformat(timespec="minutes")

    puentes = {}
    fuente = "JSON"
    try:
        puentes = obtener_datos_cbp_json()
    except Exception as e:
        print(f"Fallo API JSON ({e}), intentando con XML...")

    if not puentes:
        fuente = "XML"
        puentes = obtener_datos_cbp_xml()

    print(f"Fuente usada: {fuente}")
    return {"fecha": fecha_actual, "puentes": puentes}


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
