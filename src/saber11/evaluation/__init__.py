"""Evaluación de modelos: métricas y validación cruzada agrupada."""

from saber11.evaluation.metricas import RECALL_OBJETIVO, calcular_metricas, umbral_para_recall
from saber11.evaluation.validacion import ResultadoValidacion, crear_particiones, validar

__all__ = [
    "RECALL_OBJETIVO",
    "ResultadoValidacion",
    "calcular_metricas",
    "crear_particiones",
    "umbral_para_recall",
    "validar",
]
