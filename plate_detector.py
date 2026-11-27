"""Detección de placas con YOLO y publicación de capturas para el dashboard."""
import logging
import os
import threading
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = Path(os.getenv("PLATE_MODEL_PATH", str(BASE_DIR / "mi_modelo_placa.pt")))
CAPTURES_DIR = BASE_DIR / "capturas_placas"
MINIMUM_PLATE_WIDTH = 90
PERFECT_CONFIDENCE = 0.65
MAX_CAMERA_INDEX = 9


class PlateDetector:
    def __init__(self):
        self._lock = threading.RLock()
        self._thread = None
        self._stop_event = threading.Event()
        self._status = "stopped"
        self._error = None
        self._frame = None
        self._captures = []
        self._source = None

    def start(self):
        with self._lock:
            if self._status in ("loading", "running", "stopping"):
                return False
            if self._thread is not None and self._thread.is_alive():
                return False

            self._stop_event = threading.Event()
            self._status = "loading"
            self._error = None
            self._frame = None
            self._captures = []
            self._source = self._configured_source()
            self._thread = threading.Thread(
                target=self._run,
                args=(self._stop_event, self._source),
                daemon=True,
                name="detector-placas",
            )
            self._thread.start()
            return True

    def stop(self):
        with self._lock:
            if self._status in ("loading", "running"):
                self._status = "stopping"
                self._stop_event.set()
            return self.status()

    def status(self):
        with self._lock:
            return {
                "estado": self._status,
                "error": self._error,
                "totalCapturas": len(self._captures),
                "fuente": str(self._source) if self._source is not None else None,
            }

    def captures(self):
        with self._lock:
            return list(reversed(self._captures))

    def frame(self):
        with self._lock:
            return self._frame

    @staticmethod
    def _configured_source():
        source = os.getenv("PLATE_VIDEO_SOURCE", "auto").strip()
        if source.lower() in ("", "auto"):
            return None
        if source.isdecimal():
            return int(source)
        path = Path(source)
        return path if path.is_absolute() else BASE_DIR / path

    @staticmethod
    def _open_capture(cv2, source):
        if source is not None:
            capture = cv2.VideoCapture(str(source) if isinstance(source, Path) else source)
            if capture.isOpened():
                return capture, source
            capture.release()
            raise RuntimeError(f"No se pudo abrir la cámara o video configurado: {source}")

        for camera_index in range(MAX_CAMERA_INDEX + 1):
            capture = cv2.VideoCapture(camera_index)
            if capture.isOpened():
                read_ok, _ = capture.read()
                if read_ok:
                    return capture, camera_index
            capture.release()

        raise RuntimeError(
            f"No se encontró una cámara disponible (índices 0 a {MAX_CAMERA_INDEX}). "
            "Conecta la cámara y verifica sus permisos."
        )

    def _run(self, stop_event, source):
        capture = None
        failed = False
        try:
            if not MODEL_PATH.is_file():
                raise FileNotFoundError(f"No se encontró el modelo YOLO: {MODEL_PATH}")

            import cv2
            from ultralytics import YOLO

            CAPTURES_DIR.mkdir(parents=True, exist_ok=True)
            model = YOLO(str(MODEL_PATH))
            if stop_event.is_set():
                return
            capture, selected_source = self._open_capture(cv2, source)
            with self._lock:
                self._source = selected_source
            if stop_event.is_set():
                return

            with self._lock:
                if stop_event.is_set():
                    return
                self._status = "running"

            processed_ids = set()
            while not stop_event.is_set():
                read_ok, frame = capture.read()
                if not read_ok:
                    break

                results = model.track(frame, persist=True, verbose=False)
                result = results[0]
                boxes = result.boxes
                if boxes is not None and boxes.id is not None:
                    coordinates = boxes.xyxy.cpu().numpy()
                    identifiers = boxes.id.cpu().numpy().astype(int)
                    confidences = boxes.conf.cpu().numpy()

                    for box, vehicle_id, confidence in zip(coordinates, identifiers, confidences):
                        if vehicle_id in processed_ids or confidence < PERFECT_CONFIDENCE:
                            continue

                        height, width = frame.shape[:2]
                        x1, y1, x2, y2 = map(int, box)
                        x1, x2 = max(0, x1), min(width, x2)
                        y1, y2 = max(0, y1), min(height, y2)
                        if x2 - x1 < MINIMUM_PLATE_WIDTH or y2 <= y1:
                            continue

                        filename = (
                            f"placa_{vehicle_id}_"
                            f"{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.jpg"
                        )
                        if not cv2.imwrite(str(CAPTURES_DIR / filename), frame[y1:y2, x1:x2]):
                            raise OSError(f"No se pudo guardar la captura {filename}")
                        processed_ids.add(vehicle_id)
                        with self._lock:
                            self._captures.append({
                                "id": int(vehicle_id),
                                "confianza": round(float(confidence), 2),
                                "ancho": x2 - x1,
                                "alto": y2 - y1,
                                "fechaHora": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                                "imagen": f"/api/placas/capturas/{filename}",
                            })

                annotated = result.plot()
                encoded, image = cv2.imencode(".jpg", annotated)
                if encoded:
                    with self._lock:
                        self._frame = image.tobytes()
        except Exception as exc:
            failed = True
            logging.exception("Error en el detector de placas")
            with self._lock:
                self._error = str(exc)
                self._status = "error"
        finally:
            if capture is not None:
                capture.release()
            with self._lock:
                self._frame = None
                if not failed:
                    self._status = "stopped"


plate_detector = PlateDetector()
