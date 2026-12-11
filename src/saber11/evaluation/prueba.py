"""Evaluación final sobre la partición de prueba."""

from __future__ import annotations

import time
from typing import Dict, Sequence

import numpy as np
import pandas as pd

from saber11.evaluation.metricas import calcular_metricas

SEMILLA = 42
METRICAS_CON_INTERVALO = ["roc_auc", "pr_auc", "recall", "precision", "f1"]


def intervalos_por_bootstrap(
    y: Sequence[int],
    probabilidad: Sequence[float],
    grupos: Sequence[str],
    umbral: float,
    repeticiones: int = 500,
    confianza: float = 0.95,
) -> pd.DataFrame:
    """Intervalos de confianza de las métricas, remuestreando colegios.

    Se remuestrean colegios completos, no estudiantes sueltos, porque los
    estudiantes de un colegio no son observaciones independientes. Ignorarlo
    daría intervalos demasiado estrechos.
    """
    y = np.asarray(y).astype(int)
    probabilidad = np.asarray(probabilidad, dtype="float64")
    codigos, inverso = np.unique(np.asarray(grupos), return_inverse=True)
    filas_por_grupo = [np.flatnonzero(inverso == indice) for indice in range(len(codigos))]

    generador = np.random.default_rng(SEMILLA)
    muestras = {metrica: [] for metrica in METRICAS_CON_INTERVALO}
    for _ in range(repeticiones):
        elegidos = generador.integers(0, len(codigos), len(codigos))
        filas = np.concatenate([filas_por_grupo[indice] for indice in elegidos])
        metricas = calcular_metricas(y[filas], probabilidad[filas], umbral)
        for metrica in METRICAS_CON_INTERVALO:
            muestras[metrica].append(metricas[metrica])

    puntual = calcular_metricas(y, probabilidad, umbral)
    cola = (1 - confianza) / 2
    tabla = pd.DataFrame(
        {
            "estimacion": {metrica: puntual[metrica] for metrica in METRICAS_CON_INTERVALO},
            "limite_inferior": {metrica: float(np.quantile(valores, cola)) for metrica, valores in muestras.items()},
            "limite_superior": {metrica: float(np.quantile(valores, 1 - cola)) for metrica, valores in muestras.items()},
        }
    )
    tabla.index.name = "metrica"
    return tabla


def tabla_de_ganancias(y: Sequence[int], probabilidad: Sequence[float], grupos: int = 10) -> pd.DataFrame:
    """Qué parte de los estudiantes en riesgo se alcanza al atender por orden de riesgo.

    Ordena a los estudiantes de mayor a menor probabilidad, los divide en
    deciles y acumula: atendiendo al 30 % de mayor riesgo, ¿qué porcentaje de
    todos los que tendrán bajo desempeño queda cubierto?
    """
    tabla = pd.DataFrame({"y": np.asarray(y).astype(int), "p": np.asarray(probabilidad, dtype="float64")})
    tabla = tabla.sort_values("p", ascending=False).reset_index(drop=True)
    tabla["decil"] = (np.arange(len(tabla)) * grupos // len(tabla)) + 1
    resumen = tabla.groupby("decil").agg(estudiantes=("y", "size"), con_bajo_desempeno=("y", "sum"), probabilidad_minima=("p", "min"))
    resumen["tasa_observada"] = resumen["con_bajo_desempeno"] / resumen["estudiantes"]
    resumen["cobertura_acumulada"] = resumen["con_bajo_desempeno"].cumsum() / tabla["y"].sum()
    resumen["poblacion_acumulada"] = resumen["estudiantes"].cumsum() / len(tabla)
    resumen.index.name = "decil_de_riesgo"
    return resumen


def tiempo_de_respuesta(modelo, X: pd.DataFrame, repeticiones: int = 50) -> Dict[str, float]:
    """Milisegundos que tarda el modelo en responder por un solo estudiante."""
    tiempos = []
    for indice in range(repeticiones):
        fila = X.iloc[[indice % len(X)]]
        inicio = time.perf_counter()
        modelo.predict_proba(fila)
        tiempos.append((time.perf_counter() - inicio) * 1000)
    return {"mediana_ms": float(np.median(tiempos)), "maximo_ms": float(np.max(tiempos))}
