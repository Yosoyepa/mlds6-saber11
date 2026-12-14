"""Evaluación del modelo con datos que no intervinieron en su construcción.

La partición de prueba mide el modelo una sola vez. Aquí se lo vuelve a medir
con estudiantes que nunca se descargaron durante el modelamiento: otras
muestras del mismo periodo y un periodo anterior. Nada se estima con estos
datos: las medianas de imputación, las categorías y el umbral son los que se
fijaron con la partición de entrenamiento, igual que en el servicio.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from saber11.evaluation.metricas import calcular_metricas
from saber11.evaluation.prueba import SEMILLA
from saber11.preprocessing import limpieza as lim

#: Tamaño de los bloques con que se puntúa una muestra grande.
TAM_BLOQUE = 50_000
#: Ancho, en puntos del puntaje global, de las franjas del análisis de errores.
ANCHO_FRANJA = 10


@dataclass(frozen=True)
class Muestra:
    """Un conjunto de estudiantes con el que se evalúa el modelo.

    Attributes
    ----------
    clave:
        Identificador corto, usado en tablas y archivos.
    nombre:
        Descripción para tablas y figuras.
    periodo, digitos:
        Recorte de la fuente (ver ``saber11.database.construir_filtro``).
    colegios:
        ``"prueba"`` para quedarse con los colegios que el modelo no vio,
        ``"entrenamiento"`` para los que sí vio o ``None`` para todos.
    """

    clave: str
    nombre: str
    periodo: str
    digitos: Tuple[str, ...]
    colegios: Optional[str] = None


def fecha_de_referencia(periodo: str) -> pd.Timestamp:
    """Fecha en la que se calcula la edad para un periodo del examen.

    Es el mismo día y mes que se usó en el entrenamiento, en el año del periodo.
    """
    referencia = lim.FECHA_REFERENCIA_EDAD
    return pd.Timestamp(year=int(str(periodo)[:4]), month=referencia.month, day=referencia.day)


def preparar(datos: pd.DataFrame, periodo: str, mediana_edad: float, mediana_bienes: float) -> pd.DataFrame:
    """Lleva una tabla de la fuente al formato de la tabla procesada.

    Aplica los mismos pasos que ``saber11.preprocessing.preprocesar`` con una
    diferencia: no calcula medianas con estos datos, usa las de entrenamiento.

    Parameters
    ----------
    datos:
        Tabla devuelta por ``saber11.database.obtener_saber11``.
    periodo:
        Periodo del examen, del que depende la fecha de referencia de la edad.
    mediana_edad, mediana_bienes:
        Valores con que se completan la edad y el número de bienes faltantes.
    """
    tabla = lim.filtrar_resultados_validos(datos)
    tabla = lim.normalizar_textos(tabla)

    edad = lim.anular_edades_inverosimiles(lim.calcular_edad(tabla["estu_fechanacimiento"], fecha_de_referencia(periodo)))
    tabla["edad_imputada"] = edad.isna().astype("int64")
    tabla["edad"] = edad.fillna(mediana_edad).astype("int64")

    tabla[lim.OBJETIVO] = lim.construir_objetivo(tabla[lim.COLUMNA_PUNTAJE])
    tabla["estu_tipodocumento"] = lim.agrupar_poco_frecuentes(tabla["estu_tipodocumento"], lim.DOCUMENTOS_FRECUENTES)
    tabla["estu_nacionalidad"] = lim.agrupar_poco_frecuentes(tabla["estu_nacionalidad"], lim.NACIONALIDADES_FRECUENTES)
    tabla["fami_num_bienes"] = lim.contar_bienes(tabla).fillna(mediana_bienes).astype("int64")
    tabla["estu_reside_mcpio_colegio"] = lim.residir_en_municipio_del_colegio(tabla)
    tabla[lim.PARTICION] = lim.asignar_particion(tabla[lim.COLUMNA_COLEGIO])
    tabla = lim.imputar_categoricas(tabla)
    return tabla[lim.COLUMNAS_SALIDA].reset_index(drop=True)


def filtrar_colegios(tabla: pd.DataFrame, colegios: Optional[str]) -> pd.DataFrame:
    """Deja los estudiantes de los colegios de una partición, o todos si es ``None``."""
    if colegios is None:
        return tabla.reset_index(drop=True)
    if colegios not in (lim.ENTRENAMIENTO, lim.PRUEBA):
        raise ValueError(f"Partición de colegios desconocida: {colegios!r}.")
    return tabla.loc[tabla[lim.PARTICION] == colegios].reset_index(drop=True)


def puntuar_por_bloques(modelo, X: pd.DataFrame, tam_bloque: int = TAM_BLOQUE) -> np.ndarray:
    """Probabilidad de bajo desempeño de cada fila, calculada por bloques.

    La memoria que ocupa el cálculo depende del tamaño del bloque y no del de
    la muestra, de modo que el mismo código sirve para un periodo completo.
    ``modelo`` es cualquier objeto con ``predict_proba``.
    """
    if tam_bloque <= 0:
        raise ValueError("El tamaño del bloque debe ser un entero positivo.")
    salida = np.empty(len(X), dtype="float64")
    for inicio in range(0, len(X), tam_bloque):
        bloque = X.iloc[inicio : inicio + tam_bloque]
        salida[inicio : inicio + len(bloque)] = modelo.predict_proba(bloque)[:, 1]
    return salida


def categorias_nuevas(tabla: pd.DataFrame, referencia: pd.DataFrame, columnas: Sequence[str]) -> pd.DataFrame:
    """Categorías de ``tabla`` que no aparecen en ``referencia`` y cuántos estudiantes las tienen.

    Una categoría que el modelo no conoció en el entrenamiento es la señal más
    directa de que el cuestionario o los catálogos cambiaron.
    """
    filas = []
    for columna in columnas:
        conocidas = set(referencia[columna].unique())
        conteo = tabla.loc[~tabla[columna].isin(conocidas), columna].value_counts()
        filas.extend({"variable": columna, "categoria": categoria, "estudiantes": int(n)} for categoria, n in conteo.items())
    salida = pd.DataFrame(filas, columns=["variable", "categoria", "estudiantes"])
    salida["porcentaje"] = salida["estudiantes"] / max(len(tabla), 1) * 100
    return salida.set_index(["variable", "categoria"])


def deteccion_por_puntaje(
    puntaje: Sequence[float],
    probabilidad: Sequence[float],
    umbral: float,
    corte: float = lim.UMBRAL_BAJO_DESEMPENO,
    ancho: int = ANCHO_FRANJA,
    minimo: float = 130,
    maximo: float = 330,
) -> pd.DataFrame:
    """Porcentaje de estudiantes marcados en cada franja del puntaje global.

    Por debajo del corte, el porcentaje marcado es el *recall* dentro de la
    franja; por encima, es la tasa de falsas alertas. Muestra si los errores
    del modelo se concentran cerca del corte o están repartidos.
    """
    puntaje = np.asarray(puntaje, dtype="float64")
    marcado = np.asarray(probabilidad, dtype="float64") >= umbral
    limites = np.arange(minimo, maximo + ancho, ancho, dtype="float64")
    franja = np.clip(np.digitize(puntaje, limites), 0, len(limites))
    filas = []
    for indice in range(len(limites) + 1):
        mascara = franja == indice
        if not mascara.any():
            continue
        desde = -np.inf if indice == 0 else limites[indice - 1]
        hasta = np.inf if indice == len(limites) else limites[indice]
        filas.append(
            {
                "desde": desde,
                "hasta": hasta,
                "bajo_desempeno": bool(hasta <= corte),
                "estudiantes": int(mascara.sum()),
                "marcados": int(marcado[mascara].sum()),
                "porcentaje_marcado": float(marcado[mascara].mean() * 100),
                "probabilidad_media": float(np.asarray(probabilidad, dtype="float64")[mascara].mean()),
            }
        )
    return pd.DataFrame(filas)


def intervalos_de_brecha(
    y: Sequence[int],
    probabilidad: Sequence[float],
    grupos: Sequence[str],
    categorias: Sequence[str],
    umbral: float,
    par: Tuple[str, str],
    repeticiones: int = 500,
    confianza: float = 0.95,
) -> Dict[str, float]:
    """Diferencia de *recall* entre dos categorías, con su intervalo de confianza.

    Remuestrea colegios completos, como ``intervalos_por_bootstrap``.
    ``par`` da las dos categorías: la brecha es la primera menos la segunda.
    """
    y = np.asarray(y).astype(int)
    marcado = np.asarray(probabilidad, dtype="float64") >= umbral
    categorias = np.asarray(categorias)
    positivos = y == 1

    # Por colegio: positivos y positivos detectados de cada categoría. Así cada
    # repetición del remuestreo es una suma sobre colegios, no sobre estudiantes.
    _, inverso = np.unique(np.asarray(grupos), return_inverse=True)
    cantidad = int(inverso.max()) + 1 if len(inverso) else 0
    conteos = {}
    for categoria in par:
        filas = positivos & (categorias == categoria)
        conteos[categoria] = (
            np.bincount(inverso[filas], minlength=cantidad).astype("float64"),
            np.bincount(inverso[filas & marcado], minlength=cantidad).astype("float64"),
        )

    def brecha(pesos: np.ndarray) -> float:
        recall = []
        for categoria in par:
            total, detectados = conteos[categoria]
            denominador = float(total @ pesos)
            recall.append(float(detectados @ pesos) / denominador if denominador else np.nan)
        return recall[0] - recall[1]

    generador = np.random.default_rng(SEMILLA)
    muestras = [
        brecha(np.bincount(generador.integers(0, cantidad, cantidad), minlength=cantidad).astype("float64"))
        for _ in range(repeticiones)
    ]
    cola = (1 - confianza) / 2
    return {
        "brecha": brecha(np.ones(cantidad)),
        "limite_inferior": float(np.nanquantile(muestras, cola)),
        "limite_superior": float(np.nanquantile(muestras, 1 - cola)),
    }


def resumen_de_muestra(tabla: pd.DataFrame, probabilidad: Sequence[float], umbral: float) -> Dict[str, float]:
    """Tamaño, tasa base y métricas del modelo en una muestra ya preparada."""
    y = tabla[lim.OBJETIVO].to_numpy()
    metricas = calcular_metricas(y, probabilidad, umbral)
    return {
        "estudiantes": int(len(tabla)),
        "colegios": int(tabla[lim.COLUMNA_COLEGIO].nunique()),
        "tasa_base": float(y.mean()),
        "probabilidad_media": float(np.mean(probabilidad)),
        **{clave: metricas[clave] for clave in ["roc_auc", "pr_auc", "brier", "recall", "precision", "tasa_alertas", "elevacion"]},
    }
