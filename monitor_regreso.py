import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

OUT_DIR = Path("cams_regreso")
OUT_DIR.mkdir(exist_ok=True)
JSON_PATH = Path("regreso.json")
MAX_REGISTROS = 120  # conserva últimas ~30 h si corre cada 15 min

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
)

CAMARAS = [
    {
        "clave": "zaragoza_2",
        "nombre": "Zaragoza — Carriles puente peatonal",
        "url": "https://zoocams.elpasozoo.org/BridgeZaragoza2.m3u8",
        "detalle": "El Paso → Juárez: carriles izquierdos",
    },
    {
        "clave": "zaragoza_1",
        "nombre": "Zaragoza — Rampa hacia Juárez",
        "url": "https://zoocams.elpasozoo.org/BridgeZaragoza1.m3u8",
        "detalle": "Tráfico rumbo a Juárez",
    },
    {
        "clave": "zaragoza_3",
        "nombre": "Zaragoza — Caseta El Paso",
        "url": "https://zoocams.elpasozoo.org/BridgeZaragoza3.m3u8",
        "detalle": "Salida de caseta hacia el puente",
    },
    {
        "clave": "pdn_1",
        "nombre": "Lerdo (Stanton) — Plaza / Fila",
        "url": "https://zoocams.elpasozoo.org/bridgepdn1.m3u8",
        "detalle": "El Paso → Juárez (etiquetada PDN en servidor)",
    },
    {
        "clave": "stanton_3",
        "nombre": "Lerdo (Stanton) — Bajada a Juárez",
        "url": "https://zoocams.elpasozoo.org/BridgeStanton3.m3u8",
        "detalle": "Vista desde El Paso hacia Juárez",
    },
]


def ahora_juarez():
    for tz_name in ("America/Ciudad_Juarez", "America/Denver"):
        try:
            return datetime.now(ZoneInfo(tz_name)).isoformat(timespec="seconds")
        except Exception:
            pass
    return datetime.now(timezone(timedelta(hours=-7))).isoformat(timespec="seconds")


def capturar_frame(url: str, destino: Path):
    intentos = [
        [
            "ffmpeg", "-y", "-nostdin", "-loglevel", "error",
            "-user_agent", USER_AGENT,
            "-headers", "Referer: https://puentesfronterizos.gob.mx/\r\n",
            "-i", url,
            "-frames:v", "1", "-q:v", "4",
            str(destino),
        ],
        [
            "ffmpeg", "-y", "-nostdin", "-loglevel", "error",
            "-i", url,
            "-frames:v", "1", "-q:v", "4",
            str(destino),
        ],
    ]
    ultimo_err = ""
    for cmd in intentos:
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=25)
            if proc.returncode == 0 and destino.exists() and destino.stat().st_size > 2000:
                return True, destino.stat().st_size // 1024
            lineas = (proc.stderr or "").strip().splitlines()
            ultimo_err = lineas[-1][:100] if lineas else f"code {proc.returncode}"
        except subprocess.TimeoutExpired:
            ultimo_err = "Timeout"
        except Exception as e:
            ultimo_err = str(e)[:100]
    return False, ultimo_err


def cargar_historial():
    if not JSON_PATH.exists():
        return []
    try:
        data = json.loads(JSON_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def main():
    fecha = ahora_juarez()
    camaras_salida = []

    for cam in CAMARAS:
        clave = cam["clave"]
        destino = OUT_DIR / f"{clave}.jpg"
        ok, info = capturar_frame(cam["url"], destino)

        if ok:
            print(f"[OK] {clave}: {info} KB")
            camaras_salida.append({
                "clave": clave,
                "nombre": cam["nombre"],
                "estado": "Activa",
                "imagen": f"cams_regreso/{clave}.jpg",
                "detalle": cam["detalle"],
                "kb": info,
            })
        else:
            print(f"[FAIL] {clave}: {info}")
            tiene_previa = destino.exists() and destino.stat().st_size > 2000
            camaras_salida.append({
                "clave": clave,
                "nombre": cam["nombre"],
                "estado": "Sin señal",
                "imagen": f"cams_regreso/{clave}.jpg" if tiene_previa else "",
                "detalle": f"Error al capturar ({info})",
                "kb": 0,
            })

    historial = cargar_historial()
    historial.append({
        "fecha": fecha,
        "camaras": camaras_salida,
    })
    historial = historial[-MAX_REGISTROS:]

    JSON_PATH.write_text(
        json.dumps(historial, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Guardado {JSON_PATH} ({len(historial)} registros).")


if __name__ == "__main__":
    main()
