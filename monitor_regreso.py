import json
import os
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import cv2
import numpy as np

os.environ.setdefault("YOLO_CONFIG_DIR", "/tmp/ultralytics")

OUT_DIR = Path("cams_regreso")
OUT_DIR.mkdir(exist_ok=True)
JSON_PATH = Path("regreso.json")
MAX_REGISTROS = 672  # 7 días completos con capturas cada 15 min
MAX_ANCHO_IMG = 854
JPEG_QUALITY = 72
MOSTRAR_EXCLUSIONES = False  # Cambia a True solo si quieres ver en rojo las zonas excluidas

# Prioriza yolov8s (mejor recall en camionetas/pickups y autos lejanos) con respaldo a yolov8n
MODEL_S_PATH = Path.home() / ".cache" / "yolo" / "yolov8s.pt"
MODEL_N_PATH = Path.home() / ".cache" / "yolo" / "yolov8n.pt"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
)

# Clases COCO de vehículos: 2=auto/SUV/van, 3=moto, 5=bus/autobús, 7=pickup/camión
CLASES_VEHICULOS = [2, 3, 5, 7]
NOMBRES_CLASE = {2: "auto", 3: "moto", 5: "bus", 7: "cam"}

# Parámetros de detección y tolerancia del polígono (aplican a todas las cámaras)
CONF_DETECCION = 0.18
IOU_NMS = 0.55
IMGSZ_DETECCION = 960
MIN_FRAC_ROI = 0.20        # >= 20% del chasis/llantas dentro del polígono
MARGEN_ROI_RATIO = 0.012   # tolerancia extra ~1.2% del ancho de imagen en el borde
MAX_AREA_CAJA_RATIO = 0.45 # descarta falsos positivos gigantes que cubran casi toda la foto

# Colores BGR para OpenCV según la categoría
COLORES_ESTADO_BGR = {
    "Despejado": (255, 166, 88),  # Azul (#58a6ff)
    "Fluido":    (80, 185, 63),   # Verde (#3fb950)
    "Lento":     (96, 204, 242),  # Amarillo (#f2cc60)
    "Lleno":     (73, 81, 248),   # Rojo (#f85149)
}

# Polígonos ROI en porcentajes (0.0 a 1.0) basados en tus cuadrículas
CAMARAS = [
    {
        "clave": "zaragoza_2",
        "puente": "zaragoza",
        "nombre": "Zaragoza — Carriles puente peatonal",
        "url": "https://zoocams.elpasozoo.org/BridgeZaragoza2.m3u8",
        "detalle": "El Paso → Juárez: carriles izquierdos",
        "roi": [
            (0.19, 0.42), (0.31, 0.42), (0.43, 0.51),
            (0.56, 0.63), (0.70, 0.77), (0.81, 0.98),
            (0.35, 0.98), (0.31, 0.75), (0.25, 0.53),
        ],
    },
    {
        "clave": "zaragoza_1",
        "puente": "zaragoza",
        "nombre": "Zaragoza — Rampa hacia Juárez",
        "url": "https://zoocams.elpasozoo.org/BridgeZaragoza1.m3u8",
        "detalle": "Tráfico rumbo a Juárez",
        "roi": [
            (0.55, 0.43), (0.63, 0.43),
            (0.53, 0.98), (0.31, 0.98),
        ],
        # Zonas fijas (x1, y1, x2, y2) en porcentajes donde se ignora la detección
        "excluir": [
            (0.49, 0.39, 0.565, 0.545),  # División amarilla con malla
        ],
    },
    {
        "clave": "zaragoza_3",
        "puente": "zaragoza",
        "nombre": "Zaragoza — Caseta El Paso",
        "url": "https://zoocams.elpasozoo.org/BridgeZaragoza3.m3u8",
        "detalle": "Aproximación y casetas de salida",
        "roi": [
            (0.01, 0.03), (0.98, 0.03), (0.96, 0.34),
            (0.75, 0.41), (0.72, 0.98), (0.01, 0.98),
        ],
    },
    {
        "clave": "stanton_3",
        "puente": "lerdo",
        "nombre": "Lerdo (Stanton) — Bajada a Juárez",
        "url": "https://zoocams.elpasozoo.org/BridgeStanton3.m3u8",
        "detalle": "Vista desde El Paso hacia Juárez",
        "roi": [
            (0.46, 0.30), (0.64, 0.30), (0.66, 0.58),
            (0.79, 0.98), (0.04, 0.98), (0.04, 0.64),
            (0.20, 0.53), (0.36, 0.46), (0.43, 0.38),
        ],
    },
    {
        "clave": "pdn_1",
        "puente": "santafe",
        "nombre": "Santa Fe (Paso del Norte)",
        "url": "https://zoocams.elpasozoo.org/bridgepdn1.m3u8",
        "detalle": "Vista vehicular Puente Santa Fe",
        "roi": [
            (0.15, 0.15), (0.41, 0.17), (0.60, 0.24),
            (0.83, 0.36), (1.00, 0.48), (1.00, 0.98),
            (0.24, 0.98), (0.16, 0.60), (0.12, 0.32),
        ],
    },
]

PUENTES_META = {
    "zaragoza": "Zaragoza",
    "lerdo": "Lerdo (Stanton)",
    "santafe": "Santa Fe",
}


def ahora_juarez():
    for tz_name in ("America/Ciudad_Juarez", "America/Denver"):
        try:
            return datetime.now(ZoneInfo(tz_name)).isoformat(timespec="seconds")
        except Exception:
            pass
    return datetime.now(timezone(timedelta(hours=-7))).isoformat(timespec="seconds")


def cargar_modelo():
    try:
        from ultralytics import YOLO
        MODEL_S_PATH.parent.mkdir(parents=True, exist_ok=True)
        for path in (MODEL_S_PATH, MODEL_N_PATH):
            try:
                model = YOLO(str(path))
                print(f"[INFO] Modelo cargado: {path.name} ({path})")
                return model
            except Exception as e_mod:
                print(f"[WARN] No se pudo cargar {path.name} ({e_mod}).")
    except Exception as e:
        print(f"[WARN] No se pudo inicializar ultralytics ({e}). Se guardarán fotos sin conteo IA.")
    return None


def roi_a_poligono(roi_norm, w, h):
    pts = np.array([[int(x * w), int(y * h)] for x, y in roi_norm], dtype=np.int32)
    return pts.reshape((-1, 1, 2))


def en_zona_excluida(excluir_norm, x1, y1, x2, y2, w, h):
    """Ignora detecciones cuyo centro geométrico caiga dentro de una zona fija excluida."""
    if not excluir_norm:
        return False
    cx = ((x1 + x2) / 2.0) / w
    cy = ((y1 + y2) / 2.0) / h
    for ex1, ey1, ex2, ey2 in excluir_norm:
        if ex1 <= cx <= ex2 and ey1 <= cy <= ey2:
            return True
    return False


def caja_en_roi(poly, mask_roi, x1, y1, x2, y2, w, h, margen_px):
    """Acepta el vehículo si su chasis/llantas entran al menos 20% al ROI o rozan el borde."""
    yy1 = max(0, min(h - 1, int(y1 + (y2 - y1) * 0.35)))
    yy2 = max(yy1 + 1, min(h, int(y2)))
    xx1 = max(0, min(w - 1, int(x1)))
    xx2 = max(xx1 + 1, min(w, int(x2)))
    sub = mask_roi[yy1:yy2, xx1:xx2]
    if sub.size > 0 and (np.count_nonzero(sub) / sub.size) >= MIN_FRAC_ROI:
        return True

    cx = (x1 + x2) / 2.0
    cy = (y1 + 2.0 * y2) / 3.0
    return cv2.pointPolygonTest(poly, (cx, cy), True) >= -margen_px


def capturar_frames_clip(url: str, segundos=7):
    """Descarga un clip corto .ts del stream HLS y devuelve hasta 3 frames espaciados."""
    with tempfile.NamedTemporaryFile(suffix=".ts", delete=False) as tmp:
        clip_path = Path(tmp.name)

    intentos = [
        [
            "ffmpeg", "-y", "-nostdin", "-loglevel", "error",
            "-user_agent", USER_AGENT,
            "-headers", "Referer: https://puentesfronterizos.gob.mx/\r\n",
            "-i", url,
            "-t", str(segundos), "-c", "copy",
            str(clip_path),
        ],
        [
            "ffmpeg", "-y", "-nostdin", "-loglevel", "error",
            "-i", url,
            "-t", str(segundos), "-c", "copy",
            str(clip_path),
        ],
    ]

    try:
        ultimo_err = "Sin respuesta"
        descargado = False
        for cmd in intentos:
            try:
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=25)
                if proc.returncode == 0 and clip_path.exists() and clip_path.stat().st_size > 10000:
                    descargado = True
                    break
                lineas = (proc.stderr or "").strip().splitlines()
                ultimo_err = lineas[-1][:90] if lineas else f"code {proc.returncode}"
            except subprocess.TimeoutExpired:
                ultimo_err = "Timeout clip"
            except Exception as e:
                ultimo_err = str(e)[:90]

        if descargado:
            cap = cv2.VideoCapture(str(clip_path))
            fps = cap.get(cv2.CAP_PROP_FPS) or 15.0
            if fps < 1 or fps > 60:
                fps = 15.0
            step = max(1, int(fps * 2.2))

            muestras = []
            ultimo_frame = None
            idx = 0
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                ultimo_frame = frame
                if idx % step == 0:
                    muestras.append(frame.copy())
                idx += 1
            cap.release()

            if ultimo_frame is not None:
                if not muestras:
                    muestras = [ultimo_frame]
                elif len(muestras) == 1:
                    muestras.append(ultimo_frame)
                else:
                    if len(muestras) > 2:
                        muestras = [muestras[0], muestras[len(muestras) // 2], ultimo_frame]
                    else:
                        muestras = [muestras[0], ultimo_frame]
                return muestras, ""

        # Respaldo: 1 solo frame JPG si el clip corto falló
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp_img:
            jpg_path = Path(tmp_img.name)
        try:
            cmd_one = [
                "ffmpeg", "-y", "-nostdin", "-loglevel", "error",
                "-user_agent", USER_AGENT,
                "-headers", "Referer: https://puentesfronterizos.gob.mx/\r\n",
                "-i", url,
                "-frames:v", "1", "-q:v", "4",
                str(jpg_path),
            ]
            proc = subprocess.run(cmd_one, capture_output=True, text=True, timeout=20)
            if proc.returncode == 0 and jpg_path.exists() and jpg_path.stat().st_size > 2000:
                frame = cv2.imread(str(jpg_path))
                if frame is not None:
                    return [frame], ""
        finally:
            if jpg_path.exists():
                jpg_path.unlink(missing_ok=True)

        return [], ultimo_err
    finally:
        if clip_path.exists():
            clip_path.unlink(missing_ok=True)


def calcular_movimiento(frames, roi_norm):
    """Mide porcentaje de área en movimiento dentro del ROI, amortiguando brillo de faros."""
    if len(frames) < 2:
        return None

    h0, w0 = frames[0].shape[:2]
    escala = 640.0 / w0 if w0 > 640 else 1.0
    w_an, h_an = int(w0 * escala), int(h0 * escala)

    poly = roi_a_poligono(roi_norm, w_an, h_an)
    mask = np.zeros((h_an, w_an), dtype=np.uint8)
    cv2.fillPoly(mask, [poly], 255)
    area_roi = int(np.count_nonzero(mask))
    if area_roi == 0:
        return 0.0

    grises = []
    for f in frames:
        small = cv2.resize(f, (w_an, h_an), interpolation=cv2.INTER_AREA) if escala < 1.0 else f
        g = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        g = np.minimum(g, 220)
        g = cv2.GaussianBlur(g, (5, 5), 0)
        grises.append(g)

    porcentajes = []
    for i in range(len(grises) - 1):
        diff = cv2.absdiff(grises[i], grises[i + 1])
        diff_roi = diff[mask == 255]
        cambiados = int(np.count_nonzero(diff_roi > 22))
        porcentajes.append((cambiados / area_roi) * 100.0)

    return round(sum(porcentajes) / len(porcentajes), 2)


def detectar_vehiculos(model, frame, roi_norm, excluir_norm=None):
    if model is None:
        return None, [], {}, 0

    h, w = frame.shape[:2]
    poly = roi_a_poligono(roi_norm, w, h)
    mask_roi = np.zeros((h, w), dtype=np.uint8)
    cv2.fillPoly(mask_roi, [poly], 255)
    margen_px = max(8, int(w * MARGEN_ROI_RATIO))
    area_frame = float(w * h)

    cajas = []
    conteo_clases = {}
    excluidos = 0

    res = model.predict(
        source=frame,
        classes=CLASES_VEHICULOS,
        conf=CONF_DETECCION,
        iou=IOU_NMS,
        imgsz=IMGSZ_DETECCION,
        agnostic_nms=True,
        verbose=False,
    )
    if res and res[0].boxes is not None:
        for box in res[0].boxes:
            x1, y1, x2, y2 = [float(v) for v in box.xyxy[0].tolist()]
            conf = float(box.conf[0].item())
            cls_id = int(box.cls[0].item())

            bw = x2 - x1
            bh = y2 - y1
            if bw < 10 or bh < 10:
                continue
            if (bw * bh) / area_frame > MAX_AREA_CAJA_RATIO:
                continue

            if caja_en_roi(poly, mask_roi, x1, y1, x2, y2, w, h, margen_px):
                if en_zona_excluida(excluir_norm, x1, y1, x2, y2, w, h):
                    excluidos += 1
                    continue
                cajas.append((int(x1), int(y1), int(x2), int(y2), conf))
                nombre_cls = NOMBRES_CLASE.get(cls_id, str(cls_id))
                conteo_clases[nombre_cls] = conteo_clases.get(nombre_cls, 0) + 1

    return len(cajas), cajas, conteo_clases, excluidos


def clasificar_camara(carros, mov_pct):
    if carros is None:
        return "Activa"
    if carros == 0:
        return "Despejado"
    if mov_pct is None:
        if carros <= 2:
            return "Despejado"
        if carros <= 6:
            return "Fluido"
        return "Lento"
    if carros == 1:
        return "Fluido" if mov_pct >= 0.8 else "Despejado"
    if mov_pct >= 4.0:
        return "Fluido"
    if mov_pct >= 1.5:
        return "Lento"
    return "Lleno" if carros >= 4 else "Lento"


def anotar_y_guardar(frame, roi_norm, cajas, carros, mov_pct, estado, destino: Path, excluir_norm=None):
    vis = frame.copy()
    h, w = vis.shape[:2]
    poly = roi_a_poligono(roi_norm, w, h)
    color_estado = COLORES_ESTADO_BGR.get(estado, (243, 237, 230))

    # Borde del área medida en verde sutil y recuadros en los vehículos
    overlay = vis.copy()
    cv2.polylines(overlay, [poly], isClosed=True, color=(80, 185, 63), thickness=max(2, w // 450))
    cv2.addWeighted(overlay, 0.72, vis, 0.28, 0, vis)

    if MOSTRAR_EXCLUSIONES and excluir_norm:
        for ex1, ey1, ex2, ey2 in excluir_norm:
            cv2.rectangle(
                vis,
                (int(ex1 * w), int(ey1 * h)),
                (int(ex2 * w), int(ey2 * h)),
                (73, 81, 248),
                max(1, w // 600),
            )

    for x1, y1, x2, y2, _ in cajas:
        cv2.rectangle(vis, (x1, y1), (x2, y2), (80, 185, 63), max(2, w // 500))

    if w > MAX_ANCHO_IMG:
        nuevo_h = int(h * (MAX_ANCHO_IMG / w))
        vis = cv2.resize(vis, (MAX_ANCHO_IMG, nuevo_h), interpolation=cv2.INTER_AREA)

    # Etiqueta inferior izquierda con color según categoría (Despejado / Fluido / Lento / Lleno)
    if carros is not None:
        txt_mov = f" | mov {mov_pct:.1f}%" if mov_pct is not None else ""
        txt_autos = f"{carros} auto{'s' if carros != 1 else ''}"
        etiqueta = f"{estado} | {txt_autos}{txt_mov}"
    else:
        etiqueta = estado

    vh, vw = vis.shape[:2]
    font = cv2.FONT_HERSHEY_SIMPLEX
    scale = 0.50
    thickness = 1
    (tw, _), _ = cv2.getTextSize(etiqueta, font, scale, thickness)
    x0, y0 = 8, vh - 34
    x1 = min(vw - 8, x0 + tw + 30)
    y1 = vh - 8

    cv2.rectangle(vis, (x0, y0), (x1, y1), (13, 17, 23), -1)
    cv2.rectangle(vis, (x0, y0), (x1, y1), color_estado, 1)
    cv2.circle(vis, (x0 + 11, (y0 + y1) // 2), 5, color_estado, -1)
    cv2.putText(
        vis, etiqueta, (x0 + 22, y1 - 8),
        font, scale, (230, 237, 243), thickness, cv2.LINE_AA
    )

    cv2.imwrite(str(destino), vis, [int(cv2.IMWRITE_JPEG_QUALITY), JPEG_QUALITY])
    return destino.stat().st_size // 1024


def construir_resumen_puentes(camaras_salida):
    resumen = {}
    for p_clave, p_nombre in PUENTES_META.items():
        cams = [c for c in camaras_salida if c.get("puente") == p_clave and c.get("estado") != "Sin señal"]
        if not cams:
            resumen[p_clave] = {
                "nombre": p_nombre,
                "carros": None,
                "mov_pct": None,
                "estado": "Sin señal",
                "espera_est_min": None,
                "espera_rango": "--",
            }
            continue

        carros_vals = [c["carros"] for c in cams if c.get("carros") is not None]
        carros_total = sum(carros_vals) if carros_vals else None

        cams_con_autos = [c["mov_pct"] for c in cams if (c.get("carros") or 0) > 0 and c.get("mov_pct") is not None]
        mov_vals = cams_con_autos if cams_con_autos else [c["mov_pct"] for c in cams if c.get("mov_pct") is not None]
        mov_prom = round(sum(mov_vals) / len(mov_vals), 2) if mov_vals else None

        if carros_total is None:
            estado = "Activa"
            espera_min = None
            rango = "--"
        elif carros_total <= 2:
            estado = "Despejado"
            espera_min = 5
            rango = "3–8 min"
        elif mov_prom is not None and mov_prom >= 4.0:
            estado = "Fluido"
            espera_min = min(35, 5 + round(carros_total * 0.9))
            rango = f"{max(3, espera_min - 4)}–{espera_min + 5} min"
        elif mov_prom is not None and mov_prom >= 1.5:
            estado = "Lento"
            espera_min = min(55, 10 + round(carros_total * 1.6))
            rango = f"{max(5, espera_min - 4)}–{espera_min + 5} min"
        elif mov_prom is None:
            estado = "Fluido" if carros_total <= 8 else "Lento"
            espera_min = min(45, 6 + round(carros_total * 1.2))
            rango = f"{max(4, espera_min - 4)}–{espera_min + 5} min"
        else:
            estado = "Lleno" if carros_total >= 4 else "Lento"
            espera_min = min(75, 16 + round(carros_total * 2.2))
            rango = f"{max(10, espera_min - 5)}–{espera_min + 6} min"

        resumen[p_clave] = {
            "nombre": p_nombre,
            "carros": carros_total,
            "mov_pct": mov_prom,
            "estado": estado,
            "espera_est_min": espera_min,
            "espera_rango": rango,
        }
    return resumen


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
    model = cargar_modelo()
    camaras_salida = []

    for cam in CAMARAS:
        clave = cam["clave"]
        destino = OUT_DIR / f"{clave}.jpg"
        excluir_norm = cam.get("excluir")
        frames, err = capturar_frames_clip(cam["url"], segundos=7)

        if frames:
            ultimo = frames[-1]
            mov_pct = calcular_movimiento(frames, cam["roi"])
            carros, cajas, conteo_clases, excluidos = detectar_vehiculos(
                model, ultimo, cam["roi"], excluir_norm=excluir_norm
            )
            estado = clasificar_camara(carros, mov_pct)
            kb = anotar_y_guardar(
                ultimo, cam["roi"], cajas, carros, mov_pct, estado, destino, excluir_norm=excluir_norm
            )

            txt_clases = (
                " (" + ", ".join(f"{k}:{v}" for k, v in conteo_clases.items()) + ")"
                if conteo_clases else ""
            )
            txt_excl = f" | excl={excluidos}" if excluidos else ""
            print(f"[OK] {clave}: {estado} | carros={carros}{txt_clases}{txt_excl} | mov={mov_pct}% | {kb} KB ({len(frames)} frames)")
            camaras_salida.append({
                "clave": clave,
                "puente": cam["puente"],
                "nombre": cam["nombre"],
                "estado": estado,
                "carros": carros,
                "mov_pct": mov_pct,
                "imagen": f"cams_regreso/{clave}.jpg",
                "detalle": cam["detalle"],
                "kb": kb,
            })
        else:
            print(f"[FAIL] {clave}: {err}")
            tiene_previa = destino.exists() and destino.stat().st_size > 2000
            camaras_salida.append({
                "clave": clave,
                "puente": cam["puente"],
                "nombre": cam["nombre"],
                "estado": "Sin señal",
                "carros": None,
                "mov_pct": None,
                "imagen": f"cams_regreso/{clave}.jpg" if tiene_previa else "",
                "detalle": f"Error al capturar ({err})",
                "kb": 0,
            })

    resumen_puentes = construir_resumen_puentes(camaras_salida)
    historial = cargar_historial()
    historial.append({
        "fecha": fecha,
        "resumen_puentes": resumen_puentes,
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
