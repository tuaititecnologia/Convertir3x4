"""Conexión y esquema del catálogo en PostgreSQL (el del NAS). Sin Qt.

Diseño: docs/catalogo-compartido.md. Lo esencial:

- Cada hilo abre su propia conexión con `conectar()` y la cierra al terminar.
- `conectar()` nunca espera más de unos segundos: si el NAS no responde, lanza
  `CatalogoNoDisponible` y la app sigue andando sin catálogo.
- El esquema se crea y se actualiza solo, con migraciones numeradas
  (`MIGRACIONES`). Dos PCs que arrancan a la vez no chocan: la migración toma un
  bloqueo de PostgreSQL. Una app más vieja que el catálogo no lo toca
  (`CatalogoIncompatible`).
- Las rutas se guardan relativas a la raíz del recurso compartido
  (`\\\\truenas\\multimedia`), con `/` como separador; cada PC arma la ruta
  completa con su `ConfigCatalogo.raiz`.

Las migraciones viven acá como texto, no como archivos .sql, para que el .exe
de PyInstaller no necesite datos extra.
"""

import configparser
import io
import os
import re
from dataclasses import dataclass

import psycopg
from psycopg.rows import dict_row

# Extensiones de medios reconocidas por el inventario.
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".gif", ".tiff", ".tif"}
# .mpg/.mts/.m2t: grabaciones de cámara del archivo histórico (decidido el 21/11/2026).
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm", ".mpg", ".mpeg", ".mts", ".m2ts", ".m2t"}

TIEMPO_CONEXION = 3          # segundos; libpq no acepta menos de 2
_LLAVE_ESQUEMA = 0x43444C4D  # "CDLM": bloqueo para migrar de a una PC por vez
LLAVE_CATALOGAR = 0x43415441  # "CATA": junto con hashtext(carpeta), una pasada por carpeta


class CatalogoNoDisponible(Exception):
    """El servidor del catálogo no responde (NAS apagado, sin red, etc.)."""

    MENSAJE = "El catálogo no está disponible: el servidor no responde."

    def __init__(self, detalle: str = ""):
        super().__init__(self.MENSAJE)
        self.detalle = detalle      # para el registro, no para el operador


class CatalogoNoConfigurado(Exception):
    """Esta PC no tiene `catalogo.ini` (ni las variables de desarrollo)."""

    MENSAJE = ("Esta PC no tiene configurada la conexión al catálogo. Configúrala con "
               "«Conexión…».")

    def __init__(self, detalle: str = ""):
        super().__init__(self.MENSAJE)
        self.detalle = detalle


class ConfiguracionInvalida(ValueError):
    """`catalogo.ini` tiene un dato que no sirve (el detalle va al registro)."""


class CatalogoIncompatible(Exception):
    """El catálogo fue actualizado por una versión más nueva de la app."""

    MENSAJE = ("Esta versión de la aplicación es anterior a la del catálogo. "
               "Instala la versión nueva para usarlo.")

    def __init__(self, version_base: int, version_app: int):
        super().__init__(self.MENSAJE)
        self.version_base = version_base
        self.version_app = version_app


@dataclass(frozen=True)
class ConfigCatalogo:
    servidor: str
    clave: str = ""
    usuario: str = "catalogo"
    base: str = "catalogo"
    puerto: int = 5432
    raiz: str = r"\\truenas\multimedia"
    # Las carpetas que se catalogan no van acá: están en la base
    # (`carpeta_catalogada`, desde la v0.8.0) y se manejan desde la app.

    @classmethod
    def desde_entorno(cls) -> "ConfigCatalogo | None":
        """Para desarrollo: CDLM_CATALOGO_SERVIDOR, _PUERTO, _BASE, _USUARIO,
        _CLAVE y _RAIZ. None si no hay servidor."""
        e = os.environ.get
        servidor = e("CDLM_CATALOGO_SERVIDOR")
        if not servidor:
            return None
        return cls(
            servidor=servidor,
            clave=e("CDLM_CATALOGO_CLAVE", ""),
            usuario=e("CDLM_CATALOGO_USUARIO", "catalogo"),
            base=e("CDLM_CATALOGO_BASE", "catalogo"),
            puerto=int(e("CDLM_CATALOGO_PUERTO", "5432")),
            raiz=e("CDLM_CATALOGO_RAIZ", r"\\truenas\multimedia"),
        )

    @classmethod
    def desde_archivo(cls, ruta: str) -> "ConfigCatalogo | None":
        """Lee `catalogo.ini` (sección [catalogo]). None si el archivo no existe.

        Lanza `ConfiguracionInvalida` si falta el servidor o hay un dato malo.
        """
        if not os.path.isfile(ruta):
            return None
        ini = configparser.ConfigParser(interpolation=None)
        try:
            ini.read(ruta, encoding="utf-8")
        except configparser.Error as e:
            raise ConfiguracionInvalida(f"{ruta}: {e}") from e
        if not ini.has_section("catalogo"):
            raise ConfiguracionInvalida(f"{ruta}: falta la sección [catalogo]")
        sec = ini["catalogo"]
        if not sec.get("servidor", "").strip():
            raise ConfiguracionInvalida(f"{ruta}: falta 'servidor'")
        try:
            puerto = int(sec.get("puerto", "5432"))
        except ValueError as e:
            raise ConfiguracionInvalida(f"{ruta}: 'puerto' no es un número") from e
        return cls(
            servidor=sec["servidor"].strip(),
            clave=sec.get("clave", ""),
            usuario=sec.get("usuario", "catalogo").strip(),
            base=sec.get("base", "catalogo").strip(),
            puerto=puerto,
            raiz=sec.get("raiz", r"\\truenas\multimedia").strip(),
        )

    def a_ini(self) -> str:
        """El texto de `catalogo.ini` con estos datos (lo escribe la pantalla
        «Conexión al catálogo»)."""
        ini = configparser.ConfigParser(interpolation=None)
        ini["catalogo"] = {
            "servidor": self.servidor, "puerto": str(self.puerto), "base": self.base,
            "usuario": self.usuario, "clave": self.clave, "raiz": self.raiz,
        }
        out = io.StringIO()
        out.write("; Configuración del catálogo de esta PC, escrita por la aplicación\n"
                  "; (Catalogar, ⚙, «Conexión al catálogo»). Tiene la clave de la base:\n"
                  "; no lo suba al repositorio ni lo comparta.\n\n")
        ini.write(out)
        return out.getvalue()


def normalizar_carpetas(carpetas) -> tuple[str, ...]:
    """Limpia la lista de carpetas a catalogar: relativas a la raíz, con "/",
    sin repetidas. Lanza `ConfiguracionInvalida` si una sale de la raíz o si
    una está dentro de otra (se recorrería dos veces)."""
    out: list[str] = []
    for c in carpetas:
        c = c.strip().replace("\\", "/").strip("/")
        if not c:
            continue
        partes = c.split("/")
        if re.match(r"^[A-Za-z]:", c) or any(p in ("", ".", "..") for p in partes):
            raise ConfiguracionInvalida(f"carpeta fuera de la raíz: {c!r}")
        if c not in out:
            out.append(c)
    for a in out:
        for b in out:
            if a != b and b.lower().startswith(a.lower() + "/"):
                raise ConfiguracionInvalida(f"{b!r} está dentro de {a!r}")
    return tuple(out)


def conectar(cfg: ConfigCatalogo, timeout: int = TIEMPO_CONEXION,
             preparar: bool = True) -> psycopg.Connection:
    """Abre una conexión (filas como dict) y deja el esquema al día.

    Lanza `CatalogoNoDisponible` si el servidor no responde en `timeout`
    segundos, y `CatalogoIncompatible` si el catálogo es de una app más nueva.
    """
    try:
        conn = psycopg.connect(
            host=cfg.servidor, port=cfg.puerto, dbname=cfg.base,
            user=cfg.usuario, password=cfg.clave,
            connect_timeout=max(2, int(timeout)),
            application_name="Convertir3x4",
            row_factory=dict_row,
            # Cada sentencia se guarda sola; lo que tiene que ir junto usa
            # `with conn.transaction()`. Sin esto, una lectura deja abierta una
            # transacción y las escrituras siguientes nunca se confirmarían.
            autocommit=True,
            # Si el NAS se cae con la conexión abierta, que se note en
            # segundos y no quede una consulta colgada para siempre.
            keepalives=1, keepalives_idle=10, keepalives_interval=5,
            keepalives_count=3,
            options="-c statement_timeout=60000 -c lock_timeout=10000",
        )
    except psycopg.OperationalError as e:
        raise CatalogoNoDisponible(str(e).strip()) from e
    if preparar:
        try:
            preparar_esquema(conn)
        except BaseException:
            conn.close()
            raise
    return conn


def version_esquema(conn: psycopg.Connection) -> int:
    """Versión del esquema en la base (0 si está vacía)."""
    existe = conn.execute("SELECT to_regclass('esquema') IS NOT NULL AS hay").fetchone()["hay"]
    if not existe:
        return 0
    return conn.execute("SELECT COALESCE(MAX(version), 0) AS v FROM esquema").fetchone()["v"]


def preparar_esquema(conn: psycopg.Connection):
    """Aplica las migraciones que falten, de a una PC por vez."""
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (_LLAVE_ESQUEMA,))
        conn.execute(
            "CREATE TABLE IF NOT EXISTS esquema ("
            " version integer PRIMARY KEY,"
            " aplicada timestamptz NOT NULL DEFAULT now())")
        actual = version_esquema(conn)
        if actual > VERSION_ESQUEMA:
            raise CatalogoIncompatible(actual, VERSION_ESQUEMA)
        for version, sql in MIGRACIONES:
            if version > actual:
                conn.execute(sql)
                conn.execute("INSERT INTO esquema (version) VALUES (%s)", (version,))


# ----------------------------------------------------------------- migraciones
_V1 = r"""
CREATE EXTENSION IF NOT EXISTS unaccent;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- unaccent() no es IMMUTABLE y los índices lo exigen. Esta versión fija el
-- diccionario, así que sí lo es.
CREATE FUNCTION sin_acentos(text) RETURNS text
    LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT
    RETURN public.unaccent('public.unaccent'::regdictionary, $1);

-- Texto donde se buscan fragmentos (ILIKE '%4782%'): nombre y carpeta, en
-- minúsculas y sin acentos. Índice pg_trgm sobre esta misma expresión.
CREATE FUNCTION texto_nombre(filename text, carpeta text) RETURNS text
    LANGUAGE sql IMMUTABLE PARALLEL SAFE
    RETURN sin_acentos(lower(COALESCE(filename, '') || ' ' || COALESCE(carpeta, '')));

-- Búsqueda por palabras: configuración `simple` (no recorta palabras a su
-- raíz, que en nombres de archivo confunde) más unaccent.
CREATE TEXT SEARCH CONFIGURATION catalogo (COPY = simple);
ALTER TEXT SEARCH CONFIGURATION catalogo
    ALTER MAPPING FOR hword, hword_part, word WITH unaccent, simple;

-- Separa "FB_IMG_2024-bautismo.jpg" en palabras antes de indexar: el parser
-- de PostgreSQL dejaría "bautismo.jpg" como un solo término.
CREATE FUNCTION palabras(text) RETURNS text
    LANGUAGE sql IMMUTABLE PARALLEL SAFE
    RETURN regexp_replace(COALESCE($1, ''), '[^[:alnum:]]+', ' ', 'g');

-- Un archivo del NAS.
CREATE TABLE media (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    rel_path      text NOT NULL UNIQUE,     -- relativa a la raíz, separador '/'
    filename      text NOT NULL,
    folder_origin text,                     -- carpeta del evento, relativa
    kind          text NOT NULL CHECK (kind IN ('image', 'video')),
    width         integer,
    height        integer,
    aspect        real,
    duration      real,                     -- video, en segundos
    codec         text,                     -- video
    size_bytes    bigint,
    file_mtime    bigint,                   -- fecha del archivo (epoch)
    sha256        text,                     -- solo si otro archivo pesa lo mismo
    phash         text,                     -- dHash, imágenes
    status        text NOT NULL DEFAULT 'library',
    quality_flag  text NOT NULL DEFAULT 'ok' CHECK (quality_flag IN ('ok', 'low_res', 'corrupt')),
    -- NULL: el archivo está. Si no, desde cuándo no aparece en su ruta. Un
    -- medio que falta no se borra: si reaparece en otra ruta, se le cambia la
    -- ruta y conserva sus tags.
    missing_since timestamptz,
    search_doc    tsvector NOT NULL DEFAULT ''::tsvector,
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX media_sha256 ON media (sha256) WHERE sha256 IS NOT NULL;
CREATE INDEX media_size   ON media (size_bytes);
CREATE INDEX media_folder ON media (folder_origin);
CREATE INDEX media_missing ON media (filename, size_bytes, file_mtime)
    WHERE missing_since IS NOT NULL;
CREATE INDEX media_search ON media USING gin (search_doc);
CREATE INDEX media_trgm   ON media USING gin (texto_nombre(filename, folder_origin) gin_trgm_ops);

-- Miniatura JPEG (unos 20 KB), en la base para que todas las PCs la vean.
-- Cada PC la guarda además en su caché local; `sello` (md5 del JPEG) dice si
-- la copia local sigue siendo la misma sin traer los bytes.
CREATE TABLE thumbnail (
    media_id bigint PRIMARY KEY REFERENCES media(id) ON DELETE CASCADE,
    jpeg     bytea NOT NULL,
    sello    text NOT NULL
);

CREATE TABLE ai_result (
    media_id    bigint PRIMARY KEY REFERENCES media(id) ON DELETE CASCADE,
    model       text,
    people_sig  text,                       -- lista de personas con que se analizó
    media_type  text,                       -- tag de escena elegido
    people      text,
    description text,
    ocr_text    text,
    synonyms    text,
    raw_json    text,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE tag (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name       text NOT NULL UNIQUE,        -- normalizado (minúsculas, espacios simples)
    kind       text NOT NULL DEFAULT 'descriptivo',
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE media_tag (
    media_id  bigint NOT NULL REFERENCES media(id) ON DELETE CASCADE,
    tag_id    bigint NOT NULL REFERENCES tag(id) ON DELETE CASCADE,
    source    text NOT NULL DEFAULT 'humano' CHECK (source IN ('humano', 'ia')),
    confirmed boolean NOT NULL DEFAULT true,
    PRIMARY KEY (media_id, tag_id)
);
CREATE INDEX media_tag_tag ON media_tag (tag_id);
CREATE INDEX media_tag_pendiente ON media_tag (media_id) WHERE NOT confirmed;

-- Tags que una persona sacó: la IA no los vuelve a proponer para ese medio.
CREATE TABLE tag_rejection (
    media_id bigint NOT NULL REFERENCES media(id) ON DELETE CASCADE,
    tag_id   bigint NOT NULL REFERENCES tag(id) ON DELETE CASCADE,
    PRIMARY KEY (media_id, tag_id)
);

-- Personas reconocibles: SOLO las cargadas manualmente (pastores, invitados).
-- Se guardan las firmas de sus fotos de referencia; de nadie más.
CREATE TABLE person (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name       text NOT NULL UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE person_reference (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    person_id   bigint NOT NULL REFERENCES person(id) ON DELETE CASCADE,
    source_path text,
    embedding   bytea NOT NULL,             -- float32 normalizado (SFace)
    created_at  timestamptz NOT NULL DEFAULT now()
);
"""

# El catalogado corre en el NAS (docs/catalogado-en-el-nas.md). Las PCs lo
# piden y lo miran a través de estas dos tablas.
_V2 = r"""
-- Un pedido de catalogar: «Catalogar» (carpeta NULL = todas las de la
-- lista) o una subcarpeta desde el ⚙. El catalogador del NAS lo toma, lo marca
-- empezado y lo cierra con el resultado (o el error).
CREATE TABLE catalogado_pedido (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    carpeta    text,
    pedido_por text,
    creado     timestamptz NOT NULL DEFAULT now(),
    empezado   timestamptz,
    terminado  timestamptz,
    resumen    jsonb,
    error      text
);
CREATE INDEX catalogado_pedido_abierto ON catalogado_pedido (id) WHERE terminado IS NULL;

-- Una sola fila: qué está haciendo el catalogador del NAS. `latido` se
-- actualiza cada pocos segundos mientras el catalogador está vivo.
CREATE TABLE catalogado_estado (
    id             boolean PRIMARY KEY DEFAULT true CHECK (id),
    version_app    text,
    carpetas       text[] NOT NULL DEFAULT '{}',
    fase           text NOT NULL DEFAULT 'esperando',
    detalle        text,
    hechos         integer,
    total          integer,
    pedido_id      bigint,
    ultima_inicio  timestamptz,
    ultima_fin     timestamptz,
    ultima_resumen jsonb,
    ultima_error   text,
    ultima_programada date,
    latido         timestamptz
);
INSERT INTO catalogado_estado DEFAULT VALUES;
"""

# Cliente-servidor: las PCs se enteran solas de lo que cambia en el catálogo
# (lo nuevo que cataloga el NAS, las etiquetas que pone la otra PC). Cada cambio
# avisa por el canal `catalogo`; varios avisos de una misma transacción llegan
# como uno solo. Un UPDATE que no cambia nada no avisa.
_V3 = r"""
CREATE FUNCTION avisar_cambio_catalogo() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    PERFORM pg_notify('catalogo', TG_TABLE_NAME);
    RETURN NULL;
END $$;

CREATE TRIGGER media_aviso AFTER INSERT OR DELETE ON media
    FOR EACH ROW EXECUTE FUNCTION avisar_cambio_catalogo();
CREATE TRIGGER media_aviso_cambio AFTER UPDATE ON media
    FOR EACH ROW WHEN (OLD.* IS DISTINCT FROM NEW.*) EXECUTE FUNCTION avisar_cambio_catalogo();
CREATE TRIGGER media_tag_aviso AFTER INSERT OR DELETE ON media_tag
    FOR EACH ROW EXECUTE FUNCTION avisar_cambio_catalogo();
CREATE TRIGGER media_tag_aviso_cambio AFTER UPDATE ON media_tag
    FOR EACH ROW WHEN (OLD.* IS DISTINCT FROM NEW.*) EXECUTE FUNCTION avisar_cambio_catalogo();
CREATE TRIGGER tag_aviso AFTER INSERT OR DELETE ON tag
    FOR EACH ROW EXECUTE FUNCTION avisar_cambio_catalogo();
"""

# Las firmas de las personas las calcula el NAS: la PC sube la foto (achicada)
# como pendiente y el catalogador la procesa. La foto queda guardada para poder
# recalcular la firma si cambia el modelo de caras, sin pedir las fotos de nuevo.
_V4 = r"""
ALTER TABLE person_reference
    ALTER COLUMN embedding DROP NOT NULL,
    ADD COLUMN foto bytea,
    ADD COLUMN estado text NOT NULL DEFAULT 'lista'
        CHECK (estado IN ('pendiente', 'lista', 'sin_cara', 'ilegible'));
CREATE INDEX person_reference_pendiente ON person_reference (id) WHERE estado = 'pendiente';

CREATE TRIGGER person_aviso AFTER INSERT OR DELETE ON person
    FOR EACH ROW EXECUTE FUNCTION avisar_cambio_catalogo();
CREATE TRIGGER person_reference_aviso AFTER INSERT OR DELETE ON person_reference
    FOR EACH ROW EXECUTE FUNCTION avisar_cambio_catalogo();
CREATE TRIGGER person_reference_aviso_cambio AFTER UPDATE ON person_reference
    FOR EACH ROW WHEN (OLD.estado IS DISTINCT FROM NEW.estado)
    EXECUTE FUNCTION avisar_cambio_catalogo();
"""

# Imágenes en negro: videos que empiezan en negro (la miniatura era el primer
# cuadro y la IA la tomaba por un «logo») y fotos negras. `en_negro` se suma a
# los estados de calidad y la IA no los etiqueta. `miniatura_version` deja que
# el NAS rehaga una vez las miniaturas hechas con la regla vieja.
_V5 = r"""
ALTER TABLE media DROP CONSTRAINT media_quality_flag_check;
ALTER TABLE media ADD CONSTRAINT media_quality_flag_check
    CHECK (quality_flag IN ('ok', 'low_res', 'corrupt', 'en_negro'));
ALTER TABLE media ADD COLUMN miniatura_version smallint NOT NULL DEFAULT 1;
"""

# Revisión de las fotos de referencia: el NAS anota qué vio en cada una (cuántas
# caras parecidas, dónde está la elegida, qué tan clara) para que Catalogar
# muestre si sirve. `caras` NULL = todavía sin revisar: el NAS completa las que
# ya estaban listas sin cambiarles el estado (así no se repasa todo el archivo).
_V6 = r"""
ALTER TABLE person_reference
    ADD COLUMN caras smallint,
    ADD COLUMN cara_caja integer[],
    ADD COLUMN confianza real;
CREATE INDEX person_reference_sin_revisar ON person_reference (id)
    WHERE caras IS NULL AND foto IS NOT NULL;

DROP TRIGGER person_reference_aviso_cambio ON person_reference;
CREATE TRIGGER person_reference_aviso_cambio AFTER UPDATE ON person_reference
    FOR EACH ROW WHEN (OLD.estado IS DISTINCT FROM NEW.estado
                       OR OLD.caras IS DISTINCT FROM NEW.caras)
    EXECUTE FUNCTION avisar_cambio_catalogo();
"""

# v0.8.0 (docs/plan-v0.8.md):
# - Catalogar por partes: el pedido dice qué pasos correr (NULL = todos) y si
#   se rehace lo ya hecho.
# - Fecha de toma y ubicación de fotos y videos. `metadatos_version` deja que
#   el NAS complete una vez lo ya catalogado (como `miniatura_version`).
# - Tira de cuadros de los videos (vista previa al pasar el puntero en
#   Buscar): la hace el NAS y va en la base, como la miniatura.
# - Fotos de referencia elegidas en Buscar: la PC manda el medio y el NAS lee
#   el archivo (`foto` queda vacía hasta que el NAS la completa).
# - La lista de carpetas que se catalogan pasa a la base (`carpeta_catalogada`).
# - Pantallas guardadas de Convertir, compartidas por las PCs (`pantalla`).
_V7 = r"""
ALTER TABLE catalogado_pedido
    ADD COLUMN pasos text[],
    ADD COLUMN rehacer boolean NOT NULL DEFAULT false;

ALTER TABLE media
    ADD COLUMN tomada timestamptz,
    ADD COLUMN lat double precision,
    ADD COLUMN lon double precision,
    ADD COLUMN metadatos_version smallint NOT NULL DEFAULT 0;
CREATE INDEX media_tomada ON media (tomada);

CREATE TABLE tira (
    media_id bigint PRIMARY KEY REFERENCES media(id) ON DELETE CASCADE,
    jpeg     bytea NOT NULL,
    sello    text NOT NULL
);

ALTER TABLE person_reference
    ADD COLUMN media_id bigint REFERENCES media(id) ON DELETE SET NULL;

-- Las carpetas que se catalogan se manejan desde la aplicación (⚙ de Catalogar), no
-- desde el compose del NAS. Se arranca con la lista que el NAS usaba hasta ahora.
CREATE TABLE carpeta_catalogada (
    ruta         text PRIMARY KEY,         -- relativa a la raíz, con "/"
    agregada     timestamptz NOT NULL DEFAULT now(),
    agregada_por text
);
INSERT INTO carpeta_catalogada (ruta)
    SELECT DISTINCT unnest(carpetas) FROM catalogado_estado ON CONFLICT DO NOTHING;
CREATE TRIGGER carpeta_catalogada_aviso AFTER INSERT OR DELETE ON carpeta_catalogada
    FOR EACH ROW EXECUTE FUNCTION avisar_cambio_catalogo();

-- Pantallas guardadas de Convertir (p. ej. «Evento de primavera · 4,5 × 1,2 m»),
-- compartidas por las PCs. La medida puede ser en metros, centímetros o píxeles:
-- lo que importa es la proporción. Las de siempre (8:9 del LED…) están en el código.
CREATE TABLE pantalla (
    id      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre  text NOT NULL,
    ancho   numeric NOT NULL CHECK (ancho > 0),
    alto    numeric NOT NULL CHECK (alto > 0),
    creada  timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX pantalla_nombre ON pantalla (lower(nombre));
"""

# Texto en las fotos (OCR, pedido del 23/11/2026): lo lee el catalogador del NAS
# (engine/ocr.py). Se busca con el resto (search_doc, peso B) y se muestra en
# Buscar. `version` = OCR_VERSION con que se leyó: si cambia, se vuelve a leer.
# Texto vacío = se leyó y no tiene texto.
_V8 = r"""
CREATE TABLE texto_foto (
    media_id bigint PRIMARY KEY REFERENCES media(id) ON DELETE CASCADE,
    texto    text NOT NULL DEFAULT '',
    version  smallint NOT NULL,
    leida    timestamptz NOT NULL DEFAULT now()
);
"""

# Texto en la foto corregido a mano y notas de cada medio (pedido del 24/11/2026),
# desde los detalles de Buscar. Lo que escribe una persona no lo pisa el NAS:
# una foto con `editado` no se vuelve a leer (ni con «rehacer» ni con otra
# OCR_VERSION). Las notas van en `media` (el aviso a las PCs y `mover()` ya las
# cubren) y se buscan con el nombre y las etiquetas (peso A).
_V9 = r"""
ALTER TABLE texto_foto
    ADD COLUMN editado     boolean NOT NULL DEFAULT false,
    ADD COLUMN editado_en  timestamptz,
    ADD COLUMN editado_por text;
CREATE TRIGGER texto_foto_aviso AFTER INSERT ON texto_foto
    FOR EACH ROW WHEN (NEW.editado) EXECUTE FUNCTION avisar_cambio_catalogo();
CREATE TRIGGER texto_foto_aviso_cambio AFTER UPDATE ON texto_foto
    FOR EACH ROW WHEN (OLD.texto IS DISTINCT FROM NEW.texto)
    EXECUTE FUNCTION avisar_cambio_catalogo();

ALTER TABLE media
    ADD COLUMN notas          text NOT NULL DEFAULT '',
    ADD COLUMN notas_en       timestamptz,
    ADD COLUMN notas_por      text;
"""

# Carpetas del NAS y exclusiones (pedido del 24/11/2026, docs/carpetas-y-conexion.md).
# - `carpeta_nas`: las carpetas de `multimedia` tal como las lee el catalogador
#   (relativas, sin la raíz). Las PCs dibujan el árbol con esto, sin mirar el disco.
# - `carpeta_catalogada` pasa a guardar marcas: solo las carpetas que difieren
#   de su madre, "" es la raíz. Las filas de antes quedan como incluidas.
_V10 = r"""
CREATE TABLE carpeta_nas (
    ruta text PRIMARY KEY
);
ALTER TABLE catalogado_estado ADD COLUMN carpetas_leidas timestamptz;
ALTER TABLE carpeta_catalogada ADD COLUMN incluir boolean NOT NULL DEFAULT true;
"""

MIGRACIONES: list[tuple[int, str]] = [
    (1, _V1),
    (2, _V2),
    (3, _V3),
    (4, _V4),
    (5, _V5),
    (6, _V6),
    (7, _V7),
    (8, _V8),
    (9, _V9),
    (10, _V10),
]
CANAL_CAMBIOS = "catalogo"
# Una PC pide al catalogador que relea las carpetas del NAS; él avisa al terminar
# por el otro canal (siempre, aunque no haya cambios). Van aparte de `catalogo`
# para que abrir el árbol no haga volver a consultar a Buscar en todas las PCs.
CANAL_PEDIR_CARPETAS = "carpetas_nas"
CANAL_CARPETAS_LEIDAS = "carpetas_nas_leidas"
VERSION_ESQUEMA = MIGRACIONES[-1][0]
