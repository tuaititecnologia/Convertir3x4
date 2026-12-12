"""Trabajo en segundo plano de la pestaña Convertir (QThread + señales).

La lógica vive sin Qt en convert/batch.py, convert/clips.py y convert/download.py;
acá solo se corre fuera del hilo de la interfaz y se avisa el avance.
"""

import os
import threading

from PyQt6.QtCore import QSize, Qt, QThread, pyqtSignal
from PyQt6.QtGui import QImageReader

from ...convert import batch, clips, download


class _Cancellable(QThread):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._cancel = threading.Event()

    def cancel(self):
        self._cancel.set()

    def cancelled(self) -> bool:
        return self._cancel.is_set()


class ThumbWorker(_Cancellable):
    """Miniatura, tira de cuadros y duración de cada video, de a uno."""
    ready = pyqtSignal(str, object)      # ruta, clips.ClipThumbs
    failed = pyqtSignal(str, str)        # ruta, motivo

    def __init__(self, paths: list[str], cache_dir: str, parent=None):
        super().__init__(parent)
        self._paths = list(paths)
        self._cache = cache_dir

    def run(self):
        for p in self._paths:
            if self.cancelled():
                return
            try:
                self.ready.emit(p, clips.clip_thumbs(p, self._cache))
            except FileNotFoundError:
                self.failed.emit(p, "No se encuentra el archivo. Comprueba que el disco o el servidor estén conectados.")
            except Exception as e:  # noqa: BLE001 — se muestra en la grilla
                self.failed.emit(p, "No se pudo leer el video. Puede estar dañado o en un "
                                    "formato no compatible.")


def leer_foto(path: str, lado: int = 600):
    """(QImage achicada a `lado`, (ancho, alto) del original como lo muestra Qt,
    fecha de modificación). Lo mismo que daba QPixmap(path), pero se puede
    correr fuera del hilo de la interfaz. None en la imagen si no se pudo leer."""
    mtime = os.path.getmtime(path)          # FileNotFoundError si no está
    lector = QImageReader(path)
    lector.setAutoTransform(True)
    crudo = lector.size()
    if crudo.isValid() and max(crudo.width(), crudo.height()) > lado:
        # El JPEG se decodifica ya achicado: no se arma la foto entera en memoria
        lector.setScaledSize(crudo.scaled(QSize(lado, lado),
                                          Qt.AspectRatioMode.KeepAspectRatio))
    img = lector.read()
    if img.isNull():
        return None, None, mtime
    w, h = crudo.width(), crudo.height()
    if (img.width() > img.height()) != (w > h) and w != h:
        w, h = h, w                         # girada por la orientación de la cámara
    return img, (w, h), mtime


class FotoWorker(_Cancellable):
    """Lee las fotos originales (que pueden estar en el NAS, por la red) para su
    miniatura y medidas, de a una, sin trabar la interfaz."""
    ready = pyqtSignal(str, object, object, float)   # ruta, QImage, (ancho, alto), mtime
    failed = pyqtSignal(str, str)                    # ruta, motivo

    def __init__(self, paths: list[str], parent=None):
        super().__init__(parent)
        self._paths = list(paths)

    def run(self):
        for p in self._paths:
            if self.cancelled():
                return
            try:
                img, tam, mtime = leer_foto(p)
            except OSError:
                self.failed.emit(p, "No se encuentra el archivo. Comprueba que el disco o "
                                    "el servidor estén conectados.")
                continue
            if img is None:
                self.failed.emit(p, f"No se pudo abrir la imagen:\n{p}")
            else:
                self.ready.emit(p, img, tam, mtime)


class ConvertWorker(_Cancellable):
    """Corre los trabajos de un lote, en orden. Un error no corta el lote."""
    job_progress = pyqtSignal(object, float)   # batch.Job, 0..1
    job_done = pyqtSignal(object)              # batch.Result
    finished_all = pyqtSignal(list, bool)      # [batch.Result], cancelado

    def __init__(self, jobs, out_dir: str, opts: batch.Options, parent=None):
        super().__init__(parent)
        self._jobs, self._out_dir, self._opts = jobs, out_dir, opts

    def run(self):
        results = []
        for job in self._jobs:
            if self.cancelled():
                break
            try:
                r = batch.run(job, self._out_dir, self._opts,
                              lambda f, j=job: self.job_progress.emit(j, f), self.cancelled)
            except clips.Cancelled:
                break
            results.append(r)
            self.job_done.emit(r)
        self.finished_all.emit(results, self.cancelled())


class DownloadWorker(_Cancellable):
    """Baja un link con yt-dlp."""
    progress = pyqtSignal(str, float, str)   # link, 0..1, texto
    done = pyqtSignal(str, str)              # link, ruta del MP4
    failed = pyqtSignal(str, str, bool)      # link, motivo ("" si se canceló), hay versión nueva

    def __init__(self, url: str, out_dir: str, tools_dir: str, parent=None):
        super().__init__(parent)
        self.url, self._out, self._tools = url, out_dir, tools_dir

    def run(self):
        try:
            path = download.download(self.url, self._out, self._tools,
                                     lambda f, m: self.progress.emit(self.url, f, m),
                                     self.cancelled)
        except clips.Cancelled:
            self.failed.emit(self.url, "", False)
        except download.DownloadError as e:
            # Si el error puede ser del programa, fijarse si salió una versión nueva
            # (pasa en medio de un servicio: YouTube cambia y el video hace falta ya).
            nueva = (e.por_el_programa and not self.cancelled()
                     and download.hay_version_nueva(self._tools, self.cancelled))
            self.failed.emit(self.url, str(e), nueva)
        except Exception as e:  # noqa: BLE001
            self.failed.emit(self.url, "No se pudo descargar el video. Vuelve a intentarlo en unos minutos.", False)
        else:
            self.done.emit(self.url, path)


class ToolsWorker(_Cancellable):
    """Prepara o actualiza el programa para bajar videos (al abrir la app)."""
    progress = pyqtSignal(float)
    done = pyqtSignal()
    failed = pyqtSignal(str)        # motivo ("" si se canceló)

    def __init__(self, tools_dir: str, parent=None, actualizar: bool = False):
        super().__init__(parent)
        self._tools = tools_dir
        self._actualizar = actualizar

    def run(self):
        try:
            if self._actualizar:
                download.actualizar(self._tools, self.progress.emit, self.cancelled)
            else:
                download.preparar(self._tools, self.progress.emit, self.cancelled)
        except clips.Cancelled:
            self.failed.emit("")
        except download.DownloadError as e:
            self.failed.emit(str(e))
        except Exception:  # noqa: BLE001
            self.failed.emit("No se pudo instalar el componente de descarga. Vuelve a intentarlo más tarde.")
        else:
            self.done.emit()
