"""Contrato del servicio: qué datos recibe y qué devuelve.

Los campos de entrada tienen el mismo nombre que las variables de los archivos
del ICFES, para que una secretaría de educación pueda enviar las columnas de
su propio registro sin renombrarlas. Cada campo se valida contra las categorías
con las que se entrenó el modelo: un valor mal escrito se rechaza con un
mensaje que lista las opciones, en lugar de producir una predicción silenciosa
con una categoría desconocida.

La escritura se tolera en lo que no cambia el significado: mayúsculas, tildes
y espacios sobrantes (``estrato 2``, ``MANANA`` y ``si`` se aceptan).
"""

from __future__ import annotations

import unicodedata
from typing import Callable, Dict, List, Optional, Sequence

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field
from typing_extensions import Annotated, Literal

from saber11.preprocessing import limpieza as lim

# --------------------------------------------------------------------------
# Categorías admitidas
# --------------------------------------------------------------------------
GENEROS = ["F", "M"]
DOCUMENTOS = [*lim.DOCUMENTOS_FRECUENTES, lim.OTRO]
NATURALEZAS = ["OFICIAL", "NO OFICIAL"]
AREAS = ["URBANO", "RURAL"]
GENEROS_COLEGIO = ["MIXTO", "FEMENINO", "MASCULINO"]
JORNADAS = lim.ORDEN_CATEGORIAS["cole_jornada"]
SI_NO = ["Si", "No"]


def _respuestas(variable: str) -> List[str]:
    """Respuestas válidas de una pregunta del cuestionario, sin la categoría de faltante."""
    return [opcion for opcion in lim.ORDEN_CATEGORIAS[variable] if opcion != lim.SIN_INFORMACION]


ESTRATOS = _respuestas("fami_estratovivienda")
NIVELES_EDUCACION = _respuestas("fami_educacionmadre")
PERSONAS_HOGAR = _respuestas("fami_personashogar")
CUARTOS_HOGAR = _respuestas("fami_cuartoshogar")

#: Departamento de cada código DANE (dos primeros dígitos del código de
#: municipio), con el nombre que usan los archivos del ICFES.
DEPARTAMENTOS_POR_CODIGO: Dict[str, str] = {
    "05": "ANTIOQUIA", "08": "ATLANTICO", "11": "BOGOTÁ", "13": "BOLIVAR", "15": "BOYACA",
    "17": "CALDAS", "18": "CAQUETA", "19": "CAUCA", "20": "CESAR", "23": "CORDOBA",
    "25": "CUNDINAMARCA", "27": "CHOCO", "41": "HUILA", "44": "LA GUAJIRA", "47": "MAGDALENA",
    "50": "META", "52": "NARIÑO", "54": "NORTE SANTANDER", "63": "QUINDIO", "66": "RISARALDA",
    "68": "SANTANDER", "70": "SUCRE", "73": "TOLIMA", "76": "VALLE", "81": "ARAUCA",
    "85": "CASANARE", "86": "PUTUMAYO", "88": "SAN ANDRES", "91": "AMAZONAS", "94": "GUAINIA",
    "95": "GUAVIARE", "97": "VAUPES", "99": "VICHADA",
}  # fmt: skip


# --------------------------------------------------------------------------
# Normalización de la escritura
# --------------------------------------------------------------------------
def clave(texto: str) -> str:
    """Forma comparable de un texto: sin tildes, en mayúsculas y sin espacios sobrantes."""
    sin_tildes = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    return " ".join(sin_tildes.upper().split())


_FALTANTES = {"", clave(lim.SIN_INFORMACION), "NA", "N/A", "NAN", "NULL", "NONE"}


def _canonizar(opciones: Sequence[str], otro: Optional[str] = None) -> Callable[[object], object]:
    """Devuelve la función que lleva un valor a su escritura oficial.

    Un valor vacío o equivalente a "sin información" se convierte en ``None``.
    Un texto que no corresponde a ninguna opción se deja tal cual para que la
    validación lo rechace, salvo que se indique ``otro``: entonces se agrupa
    en esa categoría, igual que hace el preprocesamiento.
    """
    oficiales = {clave(opcion): opcion for opcion in opciones}

    def canonizar(valor: object) -> object:
        if valor is None:
            return None
        if not isinstance(valor, str):
            return valor
        llave = clave(valor)
        if llave in _FALTANTES:
            return None
        return oficiales.get(llave, otro if otro is not None else valor)

    return canonizar


def _codigo_de_municipio(valor: object) -> object:
    """Acepta el código como texto o como número (``5001`` equivale a ``"05001"``)."""
    if isinstance(valor, bool):
        return valor
    if isinstance(valor, int):
        return f"{valor:05d}"
    if isinstance(valor, str):
        texto = valor.strip()
        return texto.zfill(5) if texto.isdigit() else texto
    return valor


def _departamento_conocido(codigo: str) -> str:
    if codigo[:2] not in DEPARTAMENTOS_POR_CODIGO:
        raise ValueError(f"los dos primeros dígitos ({codigo[:2]}) no corresponden a un departamento de Colombia")
    return codigo


def _categoria(opciones: Sequence[str], otro: Optional[str] = None, opcional: bool = False):
    """Tipo de un campo categórico: normaliza la escritura y valida contra ``opciones``."""
    tipo = Literal[tuple(opciones)]
    return Annotated[Optional[tipo] if opcional else tipo, BeforeValidator(_canonizar(opciones, otro))]


Genero = _categoria(GENEROS)
Documento = _categoria(DOCUMENTOS, otro=lim.OTRO)
Estrato = _categoria(ESTRATOS, opcional=True)
NivelEducativo = _categoria(NIVELES_EDUCACION, opcional=True)
PersonasHogar = _categoria(PERSONAS_HOGAR, opcional=True)
CuartosHogar = _categoria(CUARTOS_HOGAR, opcional=True)
SiNo = _categoria(SI_NO, opcional=True)
Naturaleza = _categoria(NATURALEZAS)
Area = _categoria(AREAS)
GeneroColegio = _categoria(GENEROS_COLEGIO)
Jornada = _categoria(JORNADAS)
CodigoMunicipio = Annotated[
    str,
    BeforeValidator(_codigo_de_municipio),
    Field(pattern=r"^\d{5}$"),
    AfterValidator(_departamento_conocido),
]

_SIN_RESPUESTA = "Si no se envía, se trata como una pregunta sin responder."

EJEMPLO_ESTUDIANTE = {
    "id": "fila-001",
    "estu_genero": "F",
    "estu_tipodocumento": "TI",
    "edad": 17,
    "fami_estratovivienda": "Estrato 2",
    "fami_educacionmadre": "Secundaria (Bachillerato) completa",
    "fami_educacionpadre": "Primaria completa",
    "fami_personashogar": "5 a 6",
    "fami_cuartoshogar": "Tres",
    "fami_tieneinternet": "Si",
    "fami_tienecomputador": "No",
    "fami_tienelavadora": "Si",
    "fami_tieneautomovil": "No",
    "cole_naturaleza": "OFICIAL",
    "cole_area_ubicacion": "URBANO",
    "cole_genero": "MIXTO",
    "cole_jornada": "MAÑANA",
    "cole_cod_mcpio_ubicacion": "73001",
}


# --------------------------------------------------------------------------
# Entrada
# --------------------------------------------------------------------------
class Estudiante(BaseModel):
    """Datos de un estudiante antes de presentar el examen.

    No incluye nombres ni números de documento: el modelo no los usa y el
    servicio no debe recibirlos.
    """

    model_config = ConfigDict(extra="forbid", json_schema_extra={"example": EJEMPLO_ESTUDIANTE})

    id: Optional[str] = Field(
        None,
        max_length=64,
        description="Identificador opaco para cruzar la respuesta con el registro de origen. No debe ser un dato personal.",
    )
    estu_genero: Genero = Field(description="Sexo registrado del estudiante.")
    estu_tipodocumento: Documento = Field(
        description="Tipo de documento de identidad. Los tipos poco frecuentes se agrupan en OTRO.",
    )
    edad: Optional[int] = Field(
        None,
        ge=0,
        le=120,
        description="Edad en años cumplidos en la fecha del examen. Si falta o está fuera de 14 a 70 años se usa 17, la mediana de entrenamiento.",
    )
    fami_estratovivienda: Estrato = Field(None, description="Estrato de la vivienda. " + _SIN_RESPUESTA)
    fami_educacionmadre: NivelEducativo = Field(None, description="Nivel educativo de la madre. " + _SIN_RESPUESTA)
    fami_educacionpadre: NivelEducativo = Field(None, description="Nivel educativo del padre. " + _SIN_RESPUESTA)
    fami_personashogar: PersonasHogar = Field(None, description="Personas que viven en el hogar. " + _SIN_RESPUESTA)
    fami_cuartoshogar: CuartosHogar = Field(None, description="Cuartos donde duermen las personas del hogar. " + _SIN_RESPUESTA)
    fami_tieneinternet: SiNo = Field(None, description="El hogar tiene servicio de internet. " + _SIN_RESPUESTA)
    fami_tienecomputador: SiNo = Field(None, description="El hogar tiene computador. " + _SIN_RESPUESTA)
    fami_tienelavadora: SiNo = Field(None, description="El hogar tiene lavadora. Solo se usa para contar los bienes del hogar. " + _SIN_RESPUESTA)
    fami_tieneautomovil: SiNo = Field(None, description="El hogar tiene automóvil. " + _SIN_RESPUESTA)
    cole_naturaleza: Naturaleza = Field(description="Sector del colegio.")
    cole_area_ubicacion: Area = Field(description="Zona donde está la sede del colegio.")
    cole_genero: GeneroColegio = Field(description="Población que atiende el colegio.")
    cole_jornada: Jornada = Field(description="Jornada del estudiante.")
    cole_cod_mcpio_ubicacion: CodigoMunicipio = Field(
        description="Código DANE de cinco dígitos del municipio del colegio. El departamento se deduce de los dos primeros.",
    )


class SolicitudLote(BaseModel):
    """Varios estudiantes en una sola solicitud."""

    estudiantes: List[Estudiante] = Field(min_length=1, description="Estudiantes que se van a evaluar.")


# --------------------------------------------------------------------------
# Salida
# --------------------------------------------------------------------------
class Prediccion(BaseModel):
    """Resultado del modelo para un estudiante."""

    id: Optional[str] = Field(None, description="El identificador enviado en la solicitud.")
    probabilidad: float = Field(description="Probabilidad estimada de quedar en el cuartil inferior del puntaje global.")
    alerta: bool = Field(description="Verdadero si la probabilidad alcanza el umbral de operación.")
    advertencias: List[str] = Field(default_factory=list, description="Datos que se completaron o que el modelo no conoce.")


class RespuestaIndividual(Prediccion):
    """Predicción de un estudiante, con el modelo y el umbral que la produjeron."""

    umbral: float = Field(description="Umbral de operación del modelo.")
    modelo: str = Field(description="Versión del modelo que produjo la predicción.")


class ResumenLote(BaseModel):
    """Totales de una solicitud por lotes."""

    estudiantes: int
    alertas: int
    tasa_de_alertas: float


class RespuestaLote(BaseModel):
    """Predicciones de un lote, en el mismo orden de la solicitud."""

    predicciones: List[Prediccion]
    resumen: ResumenLote
    umbral: float
    modelo: str


class Salud(BaseModel):
    """Estado del servicio."""

    estado: str
    modelo: Optional[str] = None


class Variable(BaseModel):
    """Descripción de un campo de entrada."""

    nombre: str
    obligatoria: bool
    valores: Optional[List[str]] = None
    descripcion: str


class FichaModelo(BaseModel):
    """Qué modelo está en servicio y cómo se comportó en validación."""

    nombre: str
    version: str
    sha256: str
    entrenado_utc: str
    scikit_learn: str
    objetivo: str
    umbral: float
    recall_objetivo: float
    estudiantes_entrenamiento: int
    validacion_cruzada: Dict[str, float]
    variables: List[Variable]
    reporte: str
