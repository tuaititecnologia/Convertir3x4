"""Ayuda para operadores nuevos: un panel al costado, no una ventana que interrumpe.

Se abre solo la primera vez que se usa la app en esa PC y después con el botón
"Ayuda" de la barra lateral. Muestra la ayuda del módulo en el que se está.
Frases cortas, con lo que hay que hacer, en el idioma de los operadores.
"""

import sys

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from .. import icons
from ..style import T

_MOD = "⌘" if sys.platform == "darwin" else "Ctrl"

# (título, [(subtítulo, texto)])
HELP = [
    ("Buscar", [
        ("Buscar", "Escribe parte del nombre, de la carpeta o una etiqueta. Con «Fotos» o "
                   "«Videos» se muestra solo ese tipo. Puedes ordenar por la fecha de la "
                   "toma, si la foto o el video la tiene."),
        ("Lugar y eventos", "En los detalles, elige el lugar donde se tomó lo "
                            "seleccionado (uno por elemento: si eliges otro, reemplaza al "
                            "anterior) y agrega los eventos (campamento, bautismo…; puede "
                            "tener varios). Se buscan con lugar:blessedland y "
                            "evento:campamento. Haz clic con el botón derecho en una "
                            "etiqueta para convertirla en lugar o en evento en todo el "
                            "catálogo. Un mismo nombre no puede ser a la vez etiqueta y "
                            "lugar o evento."),
        ("Búsqueda avanzada", "El botón a la derecha del campo (o la flecha abajo) abre "
                              "un formulario para buscar por etiqueta, tipo, carpeta, "
                              "texto de la foto, notas o fecha de la toma. También puedes "
                              "escribirlo directamente: etiqueta:placa, tipo:video, "
                              "carpeta:Reuniones, desde:01/09/2025, hasta:09/2025 (las dos "
                              "incluyen esa fecha), antes:2025, después:09/2025 (sin "
                              "incluirla), "
                              "tiene:notas, sin:etiquetas, sin:lugar, tiene:ubicación (coordenadas "
                              "del archivo). Con un guion delante se "
                              "excluye: -etiqueta:retiro. Para varias palabras, usa "
                              "comillas: etiqueta:\"santa cena\". Desde la tercera letra, se "
                              "sugieren los filtros y las etiquetas. Si algo no se "
                              "entiende (una fecha mal escrita), el campo se pone en rojo "
                              "y no se busca hasta corregirlo."),
        ("Escribir para buscar", "En Buscar, lo que escribes va directamente al campo de "
                                 "búsqueda, aunque estés en la cuadrícula: no hace "
                                 "falta hacer clic en el campo."),
        ("Detalles", f"Usa {_MOD}+I (o el botón de detalles, a la derecha del campo de búsqueda) para abrir o cerrar los "
                     "detalles de lo seleccionado, junto a la cuadrícula: fecha de la toma, "
                     "medidas, etiquetas, el texto que aparece en la foto y dónde está "
                     "guardado el archivo. Si seleccionas varios, muestra un resumen y la "
                     "lista. Se actualiza mientras recorres la cuadrícula y queda abierto o "
                     "cerrado como lo dejes. Para cambiar el ancho, arrastra la división."),
        ("Texto en las fotos", "También se encuentran las fotos por el texto que aparece "
                               "en ellas (carteles, flyers, pantallas). Ese texto se ve "
                               f"en los detalles ({_MOD}+I)."),
        ("Vista previa de videos", "Deja el puntero sobre un video para ver cuadros de "
                                   "todo el video sin abrirlo."),
        ("Usar en ProPresenter", "Arrastra la foto o el video directamente a ProPresenter. "
                                 "ProPresenter usa el archivo original; no crea una copia."),
        ("Ver el original", "Con doble clic, el video se abre en el reproductor de la PC y "
                            "la foto en el visor de imágenes."),
        ("Enviar a Convertir", "Selecciona uno o varios elementos y elige «Enviar a "
                               "Convertir» (o usa el menú del botón derecho). Se agregan a "
                               "la cuadrícula de Convertir ya seleccionados."),
        ("Agregar persona", "Selecciona de 3 a 5 fotos de una persona y elige «Agregar "
                            "persona» (o usa el menú del botón derecho). Elige a alguien de "
                            "la lista o escribe un nombre nuevo. Se usa el rostro más grande "
                            "de cada foto: elige fotos en las que la persona aparezca sola o "
                            "en primer plano."),
        ("Etiquetas", "Selecciona uno o varios elementos (con Shift o " + _MOD + ") y "
                      "escribe la etiqueta en los detalles. Si no existe, se crea. Si hay "
                      "otras fotos de la misma carpeta y del mismo día, se ofrece ponerles "
                      "la misma etiqueta (por ejemplo, el nombre del evento)."),
        ("Sugerencias de la IA", "Las etiquetas violetas son sugerencias de la IA. Haz "
                                 "clic en la etiqueta para confirmarla o en la ✕ para "
                                 "descartarla: no se volverá a sugerir."),
    ]),
    ("Catalogar", [
        ("Agregar al catálogo", "El servidor revisa las carpetas todas las noches. Para no "
                                "esperar, haz clic en «Catalogar»: solo se agrega "
                                "lo que todavía no estaba. Con la flecha ▾ puedes elegir "
                                "una sola carpeta o qué hacer (por ejemplo, solo "
                                "buscar a las personas)."),
        ("Análisis con IA", "Al catalogar, el servidor sugiere etiquetas y reconoce a las "
                            "personas de la lista. Todo queda como sugerencia hasta que se "
                            "confirma en Buscar. También lee el texto que aparece en las "
                            "fotos, para poder buscarlo."),
        ("Personas", "Solo se reconoce a las personas de la lista. Agrega de 3 a 5 fotos "
                     "por persona en las que el rostro se vea con claridad y sea el más "
                     "grande de la foto. También puedes elegirlas en Buscar, con «Agregar "
                     "persona»."),
    ]),
    ("Convertir", [
        ("Agregar", "Agrega fotos o videos de la PC o del servidor, o pega el enlace de un "
                    "video de YouTube o Facebook para descargarlo."),
        ("Convertir", "Selecciona los elementos en la cuadrícula y elige cuántos van en "
                      "cada pantalla: uno o dos. En «Resultado» se ve cada pantalla que se "
                      "creará, y el botón indica cuántas fotos y videos se generan."),
        ("Dos por pantalla", "Se colocan en el orden de la cuadrícula: el primero arriba (o "
                             "a la izquierda en una pantalla horizontal). Para cambiar el "
                             "orden, arrastra los elementos en la cuadrícula. Si uno de los "
                             "dos es un video, el resultado es un video."),
        ("Fondo", "«Automático» genera el fondo con los colores de los elementos. "
                  "«Imagen propia» usa la imagen que elijas, con uno o dos elementos por "
                  "pantalla; con uno, deja espacio abajo (o a la derecha) para texto."),
        ("Nueva lista", "La lista se guarda automáticamente y se recupera al abrir la "
                        "aplicación. Para empezar una nueva, usa «Vaciar»: los archivos no "
                        "se eliminan."),
        ("Audio", "Los videos se generan con el volumen nivelado: en la consola, el fader "
                  "queda siempre en 0 dB."),
        ("Vista previa de videos", "Deja el puntero sobre un video para ver su contenido. "
                                   "Con doble clic se abre en el reproductor de la PC."),
        ("Errores", "Deja el puntero sobre el elemento marcado para ver qué pasó. «No "
                    "disponible» suele indicar que el servidor o un disco está desconectado."),
        ("Opciones avanzadas", "El botón ⚙ tiene opciones que casi nunca hace falta "
                               "cambiar. Los cambios se pierden al cerrar la aplicación."),
    ]),
    ("Grabadora", [
        ("Función", "Guarda en el servidor lo grabado con la grabadora y deja el disco vacío "
                    "para la próxima grabación."),
        ("Reconocimiento del disco", "El servidor reconoce automáticamente los discos que "
                                     "solo tienen grabaciones de la grabadora. Si un disco "
                                     "tiene otros archivos, aparece como «Otro disco» y no "
                                     "se copia automáticamente."),
        ("Copiar el disco", "Conecta el disco de la grabadora al servidor. Cuando aparezca en la "
                            "lista, haz clic en «Copiar…» y elige la carpeta."),
        ("Seguridad", "La copia nunca modifica el disco ni reemplaza archivos que ya "
                      "estén en el servidor."),
        ("Formatear", "Borra todo el contenido del disco para que la grabadora pueda "
                      "volver a usarlo. Solo está disponible cuando la copia está completa y "
                      "verificada."),
        ("Copia automática", "Si está activada, los discos de la grabadora se copian, se "
                             "verifican y se vacían en cuanto se conectan al servidor."),
    ]),
]
SHORTCUTS = [(f"{_MOD}+1 a 4", "Cambiar de módulo"), ("F1", "Abrir o cerrar la ayuda"),
             ("Supr", "Quitar de Convertir"),
             (f"{_MOD}+Enter", "Enviar a Convertir (en Buscar)"),
             (f"{_MOD}+I", "Abrir o cerrar los detalles (en Buscar)")]


class _Parrafo(QLabel):
    """Texto de varias líneas que pide el alto que necesita para su ancho real.
    Dentro de un panel con desplazamiento, Qt calcula el alto con otro ancho y
    los párrafos se cortaban en tres líneas."""

    def resizeEvent(self, event):
        super().resizeEvent(event)
        alto = self.heightForWidth(self.width())
        if alto > 0 and alto != self.minimumHeight():
            self.setMinimumHeight(alto)


class HelpPanel(QFrame):
    closed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("help_panel")
        self.setFixedWidth(300)
        self.setAccessibleName("Ayuda")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 12, 16)
        lay.setSpacing(10)

        head = QHBoxLayout()
        self.lbl_title = QLabel("Ayuda")
        self.lbl_title.setObjectName("help_title")
        head.addWidget(self.lbl_title, 1)
        close = QPushButton()
        close.setObjectName("btn_icon")
        icons.set_icon(close, "x", 16, "text_2")
        close.setFixedSize(28, 28)
        close.setToolTip("Cerrar la ayuda")
        close.setAccessibleName("Cerrar la ayuda")
        close.clicked.connect(self.closed.emit)
        head.addWidget(close)
        lay.addLayout(head)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)   # no es una parada de Tab
        self._body = QWidget()
        self._body_lay = QVBoxLayout(self._body)
        self._body_lay.setContentsMargins(0, 0, 6, 0)
        self._body_lay.setSpacing(4)
        scroll.setWidget(self._body)
        lay.addWidget(scroll, 1)
        self.set_module(0)

    def set_module(self, index: int):
        title, sections = HELP[index]
        self.lbl_title.setText(f"Ayuda · {title}")
        while self._body_lay.count():
            w = self._body_lay.takeAt(0).widget()
            if w is not None:
                w.setParent(None)
        for sub, text in sections:
            self._add(sub, text)
        self._body_lay.addSpacing(10)
        self._add("Atajos", "\n".join(f"{k}: {v}" for k, v in SHORTCUTS))
        self._body_lay.addStretch(1)

    def _add(self, sub: str, text: str):
        s = QLabel(sub)
        s.setObjectName("section_title")
        s.setContentsMargins(0, 8, 0, 0)
        self._body_lay.addWidget(s)
        t = _Parrafo(text)
        t.setWordWrap(True)
        t.setObjectName("help_text")
        t.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        self._body_lay.addWidget(t)
