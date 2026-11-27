"""Backend de control de aforo: Arduino + Flask + CSV + Supabase opcional."""
import csv
import os
import re
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
from plate_detector import CAPTURES_DIR, plate_detector

try:
    import serial
    from serial.tools import list_ports
except (ImportError, AttributeError):
    print("Falta pyserial. Instala: python -m pip install pyserial")
    sys.exit(1)

try:
    from supabase import create_client
except ImportError:
    create_client = None

BASE_DIR = Path(__file__).resolve().parent
CSV_PATH = BASE_DIR / "registro_aforo.csv"
PUERTO = os.getenv("ARDUINO_PORT")  # Ejemplo Windows: COM3; Linux: /dev/ttyACM0
BAUDIOS = int(os.getenv("ARDUINO_BAUD", "9600"))
SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "")
HARDWARE_ENABLED = os.getenv("HARDWARE_ENABLED", "true").lower() in ("1", "true", "yes")
FRONTEND_DIR = BASE_DIR / "dist" / "vehicle-iot" / "browser"

supabase = None
if SUPABASE_URL and SUPABASE_KEY:
    if create_client is None:
        print("Supabase configurado pero falta instalar: python -m pip install supabase")
    else:
        supabase = create_client(SUPABASE_URL, SUPABASE_KEY)

app = Flask(__name__)
CORS(app, resources={r"/api/*": {"origins": ["http://localhost:4200", "http://127.0.0.1:4200"]}})

_lock = threading.RLock()
estado_aforo = {"Entradas": 0, "Salidas": 0, "AforoActual": 0}
historial_movimientos = []
CABECERA = ["FechaHora", "Evento", "Entradas", "Salidas", "AforoActual"]


def ahora():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def crear_csv():
    if not CSV_PATH.exists():
        with CSV_PATH.open("w", newline="", encoding="utf-8-sig") as f:
            csv.writer(f).writerow(CABECERA)


def guardar(filas):
    if not filas:
        return True
    try:
        crear_csv()
        with CSV_PATH.open("a", newline="", encoding="utf-8-sig") as f:
            csv.writer(f).writerows(filas)
        return True
    except PermissionError:
        print("No se puede escribir el CSV. Ciérralo si está abierto en Excel.")
        return False
    except OSError as exc:
        print(f"Error al guardar CSV: {exc}")
        return False


def cargar_historial_previo():
    if not CSV_PATH.exists():
        crear_csv()
        return
    try:
        with CSV_PATH.open("r", newline="", encoding="utf-8-sig") as f:
            filas = list(csv.DictReader(f))
        if not filas:
            return
        ultimo = filas[-1]
        with _lock:
            for clave in ("Entradas", "Salidas", "AforoActual"):
                estado_aforo[clave] = int(ultimo.get(clave) or 0)
            historial_movimientos.extend({
                "FechaHora": fila.get("FechaHora", ""),
                "Evento": fila.get("Evento", ""),
                "AforoActual": int(fila.get("AforoActual") or 0),
            } for fila in filas)
    except (OSError, ValueError, KeyError) as exc:
        print(f"No se pudo cargar el historial CSV: {exc}")


def buscar_puerto():
    disponibles = list(list_ports.comports())
    if not disponibles:
        print("No se detectaron puertos seriales. Revisa el USB/Arduino.")
        return None
    for p in disponibles:
        print(f"Puerto detectado: {p.device} — {p.description}")
    if PUERTO:
        if any(p.device == PUERTO for p in disponibles):
            return PUERTO
        print(f"El puerto configurado {PUERTO} no está disponible.")
        return None
    for p in disponibles:
        descripcion = (p.description or "").lower()
        if any(k in descripcion for k in ("arduino", "mega", "ch340", "usb serial")):
            return p.device
    return disponibles[0].device


@app.get("/")
def home():
    if (FRONTEND_DIR / "index.html").is_file():
        return send_from_directory(FRONTEND_DIR, "index.html")
    # Angular debe ejecutarse con `npm start` en su propio servidor (puerto 4200).
    return jsonify({
        "mensaje": "API de control de aforo activa",
        "endpoints": [
            "/api/aforo",
            "/api/historial",
            "/api/roles",
            "/api/placas/estado",
            "/api/placas/iniciar",
            "/api/placas/detener",
            "/api/placas/capturas",
            "/api/placas/video",
        ],
    })


@app.get("/healthz")
def health_check():
    return jsonify({"status": "ok"})


@app.get("/<path:asset_path>")
def frontend_asset(asset_path):
    if asset_path.startswith("api/"):
        return jsonify({"error": "No encontrado"}), 404
    if not FRONTEND_DIR.is_dir():
        return jsonify({"error": "No encontrado"}), 404
    if (FRONTEND_DIR / asset_path).is_file():
        return send_from_directory(FRONTEND_DIR, asset_path)
    return send_from_directory(FRONTEND_DIR, "index.html")


@app.get("/api/placas/estado")
def estado_placas():
    return jsonify(plate_detector.status())


@app.post("/api/placas/iniciar")
def iniciar_placas():
    if not HARDWARE_ENABLED:
        return jsonify({
            "error": "La cámara y el modelo no están disponibles en Render. "
                     "Ejecuta el backend en un equipo conectado a la cámara."
        }), 503
    if not plate_detector.start():
        return jsonify({"error": "El detector de placas ya está activo o iniciando."}), 409
    return jsonify(plate_detector.status()), 202


@app.post("/api/placas/detener")
def detener_placas():
    return jsonify(plate_detector.stop()), 202


@app.get("/api/placas/capturas")
def obtener_capturas_placas():
    return jsonify(plate_detector.captures())


@app.get("/api/placas/capturas/<path:nombre_archivo>")
def obtener_imagen_placa(nombre_archivo):
    return send_from_directory(CAPTURES_DIR, nombre_archivo)


@app.get("/api/placas/video")
def video_placas():
    def transmitir():
        while True:
            frame = plate_detector.frame()
            if frame is not None:
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + frame + b"\r\n"
            elif plate_detector.status()["estado"] in ("stopped", "error"):
                break
            time.sleep(0.05)

    return app.response_class(
        transmitir(),
        mimetype="multipart/x-mixed-replace; boundary=frame",
    )


@app.get("/api/aforo")
def obtener_aforo():
    with _lock:
        return jsonify(dict(estado_aforo))


@app.get("/api/historial")
def obtener_historial():
    with _lock:
        completo = request.args.get("completo", "").lower() in ("1", "true", "si")
        historial = historial_movimientos if completo else historial_movimientos[-50:]
        return jsonify(list(historial))


@app.get("/api/roles")
def obtener_roles():
    if supabase is None:
        return jsonify([
            {"id": 1, "nombre": "Administrador (Modo Local)"},
            {"id": 2, "nombre": "Operador"},
        ])
    try:
        response = supabase.table("roles").select("*").execute()
        return jsonify(response.data)
    except Exception as exc:
        app.logger.exception("Error consultando roles")
        return jsonify({"error": str(exc)}), 500


def procesar_linea(linea, pendientes):
    """Interpreta una línea del monitor serial y actualiza estado/historial."""
    if "contador reiniciado" in linea.lower():
        with _lock:
            estado_aforo.update(Entradas=0, Salidas=0, AforoActual=0)
            historial_movimientos.append({"FechaHora": ahora(), "Evento": "RESET", "AforoActual": 0})
        pendientes.append([ahora(), "RESET", 0, 0, 0])
        print("Contador reiniciado a cero.")
        return

    match = re.search(r"\b(ENTRADA|SALIDA)\s*\|\s*Personas\s*:\s*(\d+)\b", linea, re.IGNORECASE)
    if not match:
        return
    evento, aforo = match.group(1).upper(), int(match.group(2))
    marca = ahora()
    with _lock:
        if evento == "ENTRADA":
            estado_aforo["Entradas"] += 1
        else:
            estado_aforo["Salidas"] += 1
        estado_aforo["AforoActual"] = max(0, aforo)
        entrada, salida = estado_aforo["Entradas"], estado_aforo["Salidas"]
        historial_movimientos.append({"FechaHora": marca, "Evento": evento, "AforoActual": max(0, aforo)})
    pendientes.append([marca, evento, entrada, salida, max(0, aforo)])
    print(f"{marca} | {evento} | Entradas: {entrada} | Salidas: {salida} | Aforo: {max(0, aforo)}")


def leer_arduino():
    crear_csv()
    cargar_historial_previo()
    puerto = buscar_puerto()
    if not puerto:
        print("Lector serial detenido: no hay puerto Arduino disponible.")
        return
    pendientes = []
    try:
        print(f"Conectando a {puerto} a {BAUDIOS} baudios...")
        with serial.Serial(puerto, BAUDIOS, timeout=1) as arduino:
            time.sleep(2.5)
            arduino.reset_input_buffer()
            print("Arduino conectado; esperando eventos.")
            while True:
                linea = arduino.readline().decode("utf-8", errors="ignore").strip()
                if linea:
                    procesar_linea(linea, pendientes)
                if pendientes and guardar(pendientes):
                    pendientes.clear()
    except serial.SerialException as exc:
        print(f"Error de puerto serial ({puerto}): {exc}")
    except Exception as exc:
        app.logger.exception("Error inesperado en lector Arduino: %s", exc)
    finally:
        guardar(pendientes)


if __name__ == "__main__":
    if HARDWARE_ENABLED:
        hilo = threading.Thread(target=leer_arduino, daemon=True, name="lector-arduino")
        hilo.start()
    port = int(os.getenv("PORT", "5000"))
    print(f"Flask API disponible en el puerto {port}")
    app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False, threaded=True)
