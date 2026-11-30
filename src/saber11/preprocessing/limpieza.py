"""Preprocesamiento de los resultados Saber 11.

Convierte los datos cargados por ``saber11.database`` en la tabla con la que se
explora y se modela. Cada paso es una función pequeña y sin efectos laterales
(recibe un ``DataFrame`` y devuelve otro), y ``preprocesar`` las encadena.

Pasos
-----
1. **Limpieza**: descarta resultados no validados por el ICFES, normaliza los
   textos y anula las edades inverosímiles.
2. **Transformación**: construye la variable objetivo y las variables
   derivadas (edad, número de bienes del hogar, residencia en el municipio del
   colegio) y agrupa las categorías poco frecuentes.
3. **Partición**: asigna cada colegio a entrenamiento o prueba de forma
   determinista.
4. **Valores faltantes**: crea una categoría explícita para las variables
   categóricas e imputa las numéricas con la mediana de entrenamiento.
5. **Selección**: conserva la llave, el objetivo y las variables predictoras.

Criterio general: aquí solo se aplican transformaciones fila a fila o
parámetros estimados con la partición de entrenamiento. Las codificaciones que
aprenden de los datos (por ejemplo, promedios por colegio) pertenecen al
*pipeline* de modelamiento, para que el conjunto de prueba no las contamine.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

import pandas as pd

# --------------------------------------------------------------------------
# Parámetros del preprocesamiento
# --------------------------------------------------------------------------
LLAVE = "estu_consecutivo"
COLUMNA_COLEGIO = "cole_cod_dane_establecimiento"
COLUMNA_PUNTAJE = "punt_global"
OBJETIVO = "bajo_desempeno"
PARTICION = "particion"

#: Percentil 25 nacional del puntaje global en el periodo 2022-4, calculado
#: sobre el periodo completo (no sobre la muestra). Un estudiante tiene bajo
#: desempeño cuando su puntaje global es inferior a este valor.
UMBRAL_BAJO_DESEMPENO = 210

#: Fecha con la que se calcula la edad: mes de aplicación del examen.
FECHA_REFERENCIA_EDAD = pd.Timestamp("2022-09-01")
EDAD_MINIMA = 14
EDAD_MAXIMA = 70

ESTADO_VALIDO = "PUBLICAR"
SIN_INFORMACION = "Sin información"
OTRO = "OTRO"

ENTRENAMIENTO = "entrenamiento"
PRUEBA = "prueba"
FRACCION_PRUEBA = 0.20

#: Tipos de documento con suficientes casos; el resto se agrupa en ``OTRO``.
DOCUMENTOS_FRECUENTES = ("TI", "CC", "CR", "NES", "CE", "PEP")
#: Nacionalidades con suficientes casos; el resto se agrupa en ``OTRO``.
NACIONALIDADES_FRECUENTES = ("COLOMBIA", "VENEZUELA")

COLUMNAS_BIENES = [
    "fami_tieneinternet",
    "fami_tienecomputador",
    "fami_tienelavadora",
    "fami_tieneautomovil",
]

#: Variables categóricas predictoras, agrupadas por bloque.
CATEGORICAS_ESTUDIANTE = [
    "estu_genero",
    "estu_tipodocumento",
    "estu_nacionalidad",
    "estu_privado_libertad",
    "estu_reside_mcpio_colegio",
]
CATEGORICAS_HOGAR = [
    "fami_estratovivienda",
    "fami_educacionmadre",
    "fami_educacionpadre",
    "fami_personashogar",
    "fami_cuartoshogar",
    *COLUMNAS_BIENES,
]
CATEGORICAS_COLEGIO = [
    "cole_naturaleza",
    "cole_area_ubicacion",
    "cole_calendario",
    "cole_caracter",
    "cole_genero",
    "cole_jornada",
    "cole_bilingue",
    "cole_sede_principal",
    "cole_depto_ubicacion",
]
COLUMNAS_CATEGORICAS = CATEGORICAS_ESTUDIANTE + CATEGORICAS_HOGAR + CATEGORICAS_COLEGIO
COLUMNAS_NUMERICAS = ["edad", "fami_num_bienes"]

#: Códigos geográficos que se conservan para construir variables agregadas.
COLUMNAS_GEOGRAFICAS = ["cole_cod_depto_ubicacion", "cole_cod_mcpio_ubicacion"]

#: Columnas de la tabla procesada, en orden.
COLUMNAS_SALIDA = [
    LLAVE,
    COLUMNA_COLEGIO,
    PARTICION,
    OBJETIVO,
    COLUMNA_PUNTAJE,
    *CATEGORICAS_ESTUDIANTE,
    "edad",
    "edad_imputada",
    *CATEGORICAS_HOGAR,
    "fami_num_bienes",
    *CATEGORICAS_COLEGIO,
    *COLUMNAS_GEOGRAFICAS,
]

_NIVELES_EDUCACION = [
    "Ninguno",
    "Primaria incompleta",
    "Primaria completa",
    "Secundaria (Bachillerato) incompleta",
    "Secundaria (Bachillerato) completa",
    "Técnica o tecnológica incompleta",
    "Técnica o tecnológica completa",
    "Educación profesional incompleta",
    "Educación profesional completa",
    "Postgrado",
    "No sabe",
    "No Aplica",
    SIN_INFORMACION,
]

#: Orden natural de las categorías ordinales. Las respuestas que no expresan
#: un nivel ("No sabe", "No Aplica", sin información) van al final.
ORDEN_CATEGORIAS: Dict[str, List[str]] = {
    "fami_estratovivienda": [
        "Sin Estrato",
        "Estrato 1",
        "Estrato 2",
        "Estrato 3",
        "Estrato 4",
        "Estrato 5",
        "Estrato 6",
        SIN_INFORMACION,
    ],
    "fami_educacionmadre": _NIVELES_EDUCACION,
    "fami_educacionpadre": _NIVELES_EDUCACION,
    "fami_personashogar": ["1 a 2", "3 a 4", "5 a 6", "7 a 8", "9 o más", SIN_INFORMACION],
    "fami_cuartoshogar": ["Uno", "Dos", "Tres", "Cuatro", "Cinco", "Seis o mas", SIN_INFORMACION],
    "cole_jornada": ["MAÑANA", "TARDE", "UNICA", "COMPLETA", "SABATINA", "NOCHE"],
}


@dataclass
class ResultadoPreprocesamiento:
    """Tabla procesada y registro de lo que hizo cada paso."""

    datos: pd.DataFrame
    informe: Dict[str, object] = field(default_factory=dict)


# --------------------------------------------------------------------------
# 1. Limpieza
# --------------------------------------------------------------------------
def filtrar_resultados_validos(datos: pd.DataFrame) -> pd.DataFrame:
    """Conserva los examinados con resultado publicado y puntaje global.

    Los registros en estado distinto de ``PUBLICAR`` están en revisión por el
    ICFES, de modo que su puntaje no es definitivo.
    """
    validos = (datos["estu_estadoinvestigacion"] == ESTADO_VALIDO) & datos[COLUMNA_PUNTAJE].notna()
    return datos.loc[validos].reset_index(drop=True)


def normalizar_textos(datos: pd.DataFrame, columnas: Optional[Sequence[str]] = None) -> pd.DataFrame:
    """Quita espacios sobrantes y convierte las cadenas vacías en faltantes."""
    datos = datos.copy()
    if columnas is None:
        columnas = [c for c in datos.columns if pd.api.types.is_string_dtype(datos[c])]
    for columna in columnas:
        limpio = datos[columna].str.strip().str.replace(r"\s+", " ", regex=True)
        datos[columna] = limpio.mask(limpio == "")
    return datos


def calcular_edad(fecha_nacimiento: pd.Series, referencia: pd.Timestamp = FECHA_REFERENCIA_EDAD) -> pd.Series:
    """Edad en años cumplidos a la fecha de referencia."""
    aun_no_cumple = (fecha_nacimiento.dt.month > referencia.month) | (
        (fecha_nacimiento.dt.month == referencia.month) & (fecha_nacimiento.dt.day > referencia.day)
    )
    edad = referencia.year - fecha_nacimiento.dt.year - aun_no_cumple.astype("float64")
    return edad.where(fecha_nacimiento.notna())


def anular_edades_inverosimiles(edad: pd.Series, minimo: int = EDAD_MINIMA, maximo: int = EDAD_MAXIMA) -> pd.Series:
    """Deja como faltantes las edades fuera del rango verosímil.

    Provienen de fechas de nacimiento mal digitadas (por ejemplo, el año de
    inscripción en lugar del año de nacimiento).
    """
    return edad.where(edad.between(minimo, maximo))


# --------------------------------------------------------------------------
# 2. Transformación
# --------------------------------------------------------------------------
def construir_objetivo(puntaje_global: pd.Series, umbral: float = UMBRAL_BAJO_DESEMPENO) -> pd.Series:
    """Variable objetivo: 1 si el puntaje global es inferior al umbral."""
    return (puntaje_global < umbral).astype("int64")


def agrupar_poco_frecuentes(serie: pd.Series, frecuentes: Sequence[str], otro: str = OTRO) -> pd.Series:
    """Reemplaza por ``otro`` las categorías que no están en ``frecuentes``.

    La lista de categorías es fija, no se estima con los datos, para que la
    transformación sea idéntica en entrenamiento, prueba y despliegue.
    """
    return serie.where(serie.isin(list(frecuentes)) | serie.isna(), otro)


def contar_bienes(datos: pd.DataFrame, columnas: Sequence[str] = COLUMNAS_BIENES) -> pd.Series:
    """Número de bienes y servicios que el hogar reporta tener (0 a 4).

    Una respuesta faltante no suma: el indicador mide lo que el estudiante
    declaró. Si no respondió ninguna de las preguntas el resultado es faltante.
    """
    respuestas = datos[list(columnas)]
    conteo = (respuestas == "Si").sum(axis=1).astype("float64")
    return conteo.where(respuestas.notna().any(axis=1))


def residir_en_municipio_del_colegio(datos: pd.DataFrame) -> pd.Series:
    """``Si`` cuando el estudiante vive en el municipio donde está su colegio."""
    mismo = datos["estu_cod_reside_mcpio"] == datos["cole_cod_mcpio_ubicacion"]
    return mismo.map({True: "Si", False: "No"})


# --------------------------------------------------------------------------
# 3. Partición
# --------------------------------------------------------------------------
def asignar_particion(codigos_colegio: pd.Series, fraccion_prueba: float = FRACCION_PRUEBA) -> pd.Series:
    """Asigna cada colegio a entrenamiento o prueba.

    La asignación sale de una huella (MD5) del código DANE del colegio, así
    que es determinista, no depende del orden de las filas ni de una semilla y
    garantiza que todos los estudiantes de un colegio queden en la misma
    partición. Evaluar con colegios no vistos refleja el uso real del modelo.
    """
    if not 0 < fraccion_prueba < 1:
        raise ValueError("La fracción de prueba debe estar entre 0 y 1.")

    def a_particion(codigo: str) -> str:
        huella = int(hashlib.md5(str(codigo).encode("utf-8")).hexdigest(), 16)
        return PRUEBA if (huella % 10_000) / 10_000 < fraccion_prueba else ENTRENAMIENTO

    por_colegio = {codigo: a_particion(codigo) for codigo in codigos_colegio.unique()}
    return codigos_colegio.map(por_colegio)


# --------------------------------------------------------------------------
# 4. Valores faltantes
# --------------------------------------------------------------------------
def imputar_categoricas(
    datos: pd.DataFrame,
    columnas: Sequence[str] = tuple(COLUMNAS_CATEGORICAS),
    valor: str = SIN_INFORMACION,
) -> pd.DataFrame:
    """Reemplaza los faltantes de las variables categóricas por una categoría propia.

    No se imputa con la moda porque la ausencia de respuesta es informativa:
    quienes no responden el cuestionario tienen una tasa de bajo desempeño muy
    superior al promedio (ver el reporte de datos).
    """
    datos = datos.copy()
    for columna in columnas:
        datos[columna] = datos[columna].fillna(valor)
    return datos


def mediana_de_entrenamiento(datos: pd.DataFrame, columna: str) -> float:
    """Mediana de una columna calculada solo con la partición de entrenamiento."""
    return float(datos.loc[datos[PARTICION] == ENTRENAMIENTO, columna].median())


def imputar_con_mediana(datos: pd.DataFrame, columna: str, indicador: Optional[str] = None) -> pd.DataFrame:
    """Imputa los faltantes de una columna numérica con la mediana de entrenamiento.

    La mediana se estima sin la partición de prueba para no filtrar
    información hacia la evaluación. Si se da ``indicador``, se agrega una
    columna 0/1 que marca qué valores fueron imputados.
    """
    datos = datos.copy()
    if indicador is not None:
        datos[indicador] = datos[columna].isna().astype("int64")
    datos[columna] = datos[columna].fillna(mediana_de_entrenamiento(datos, columna))
    return datos


# --------------------------------------------------------------------------
# Flujo completo
# --------------------------------------------------------------------------
def preprocesar(
    datos: pd.DataFrame,
    umbral: float = UMBRAL_BAJO_DESEMPENO,
    fraccion_prueba: float = FRACCION_PRUEBA,
) -> ResultadoPreprocesamiento:
    """Aplica todos los pasos del preprocesamiento.

    Parameters
    ----------
    datos:
        Tabla devuelta por ``saber11.database.obtener_saber11``.
    umbral:
        Puntaje global por debajo del cual se considera bajo desempeño.
    fraccion_prueba:
        Proporción aproximada de colegios que va a la partición de prueba.

    Returns
    -------
    ResultadoPreprocesamiento
        ``datos`` con las columnas de ``COLUMNAS_SALIDA`` e ``informe`` con el
        efecto de cada paso (filas descartadas, valores imputados, tamaños).
    """
    informe: Dict[str, object] = {"filas_entrada": int(len(datos)), "columnas_entrada": int(datos.shape[1])}

    # 1. Limpieza
    tabla = filtrar_resultados_validos(datos)
    informe["filas_descartadas_resultado_no_validado"] = int(len(datos) - len(tabla))
    tabla = normalizar_textos(tabla)

    edad_calculada = calcular_edad(tabla["estu_fechanacimiento"])
    tabla["edad"] = anular_edades_inverosimiles(edad_calculada)
    informe["edades_sin_fecha_de_nacimiento"] = int(edad_calculada.isna().sum())
    informe["edades_inverosimiles_anuladas"] = int(tabla["edad"].isna().sum() - edad_calculada.isna().sum())

    # 2. Transformación
    tabla[OBJETIVO] = construir_objetivo(tabla[COLUMNA_PUNTAJE], umbral)
    tabla["estu_tipodocumento"] = agrupar_poco_frecuentes(tabla["estu_tipodocumento"], DOCUMENTOS_FRECUENTES)
    tabla["estu_nacionalidad"] = agrupar_poco_frecuentes(tabla["estu_nacionalidad"], NACIONALIDADES_FRECUENTES)
    tabla["fami_num_bienes"] = contar_bienes(tabla)
    tabla["estu_reside_mcpio_colegio"] = residir_en_municipio_del_colegio(tabla)

    # 3. Partición
    tabla[PARTICION] = asignar_particion(tabla[COLUMNA_COLEGIO], fraccion_prueba)

    # 4. Valores faltantes
    faltantes = tabla[COLUMNAS_CATEGORICAS].isna().sum()
    informe["faltantes_categoricas_imputados"] = {c: int(n) for c, n in faltantes.items() if n > 0}
    tabla = imputar_categoricas(tabla)

    informe["mediana_edad_entrenamiento"] = mediana_de_entrenamiento(tabla, "edad")
    tabla = imputar_con_mediana(tabla, "edad", indicador="edad_imputada")
    informe["edades_imputadas"] = int(tabla["edad_imputada"].sum())

    informe["mediana_num_bienes_entrenamiento"] = mediana_de_entrenamiento(tabla, "fami_num_bienes")
    informe["num_bienes_imputados"] = int(tabla["fami_num_bienes"].isna().sum())
    tabla = imputar_con_mediana(tabla, "fami_num_bienes")

    # 5. Selección
    tabla = tabla[COLUMNAS_SALIDA].copy()
    tabla["edad"] = tabla["edad"].astype("int64")
    tabla["fami_num_bienes"] = tabla["fami_num_bienes"].astype("int64")

    en_prueba = tabla[PARTICION] == PRUEBA
    informe.update(
        {
            "umbral_bajo_desempeno": float(umbral),
            "filas_salida": int(len(tabla)),
            "columnas_salida": int(tabla.shape[1]),
            "faltantes_salida": int(tabla.isna().sum().sum()),
            "tasa_bajo_desempeno": round(float(tabla[OBJETIVO].mean()), 4),
            "filas_entrenamiento": int((~en_prueba).sum()),
            "filas_prueba": int(en_prueba.sum()),
            "colegios_entrenamiento": int(tabla.loc[~en_prueba, COLUMNA_COLEGIO].nunique()),
            "colegios_prueba": int(tabla.loc[en_prueba, COLUMNA_COLEGIO].nunique()),
            "tasa_bajo_desempeno_entrenamiento": round(float(tabla.loc[~en_prueba, OBJETIVO].mean()), 4),
            "tasa_bajo_desempeno_prueba": round(float(tabla.loc[en_prueba, OBJETIVO].mean()), 4),
        }
    )
    return ResultadoPreprocesamiento(datos=tabla, informe=informe)
