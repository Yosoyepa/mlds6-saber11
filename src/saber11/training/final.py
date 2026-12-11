"""Entrenamiento, guardado y carga del modelo final."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple, Union

import joblib
import numpy as np
import sklearn
from sklearn.base import clone

from saber11.evaluation.metricas import RECALL_OBJETIVO, calcular_metricas, umbral_para_recall
from saber11.evaluation.validacion import validar
from saber11.training.datos import Particion

Ruta = Union[str, Path]

NOMBRE_MODELO = "modelo_final.joblib"
NOMBRE_FICHA = "modelo_final.json"


@dataclass
class ModeloFinal:
    """Modelo entrenado y su umbral de operación.

    Attributes
    ----------
    modelo:
        *Pipeline* ajustado con toda la partición de entrenamiento.
    umbral:
        Probabilidad a partir de la cual un estudiante se marca en riesgo.
    ficha:
        Descripción del modelo: hiperparámetros, variables, métricas de
        validación y versión de las librerías.
    """

    modelo: object
    umbral: float
    ficha: Dict[str, object]

    def probabilidad(self, X) -> np.ndarray:
        """Probabilidad de bajo desempeño de cada estudiante."""
        return self.modelo.predict_proba(X)[:, 1]

    def alerta(self, X) -> np.ndarray:
        """1 si el estudiante supera el umbral de operación."""
        return (self.probabilidad(X) >= self.umbral).astype(int)


def entrenar_modelo_final(
    modelo,
    datos: Particion,
    particiones: List[Tuple[np.ndarray, np.ndarray]],
    descripcion: Dict[str, object],
    recall_objetivo: float = RECALL_OBJETIVO,
) -> ModeloFinal:
    """Fija el umbral de operación y entrena con todo el conjunto de entrenamiento.

    El umbral se elige con las predicciones fuera de muestra de la validación
    cruzada: es el más alto que recupera la fracción ``recall_objetivo`` de
    los estudiantes con bajo desempeño. Usar predicciones fuera de muestra
    evita el optimismo de fijarlo con datos que el modelo ya vio, y no toca
    la partición de prueba.
    """
    validacion = validar(modelo, datos.X, datos.y, particiones)
    umbral = umbral_para_recall(datos.y, validacion.probabilidades, recall_objetivo)
    fuera_de_muestra = calcular_metricas(datos.y, validacion.probabilidades, umbral)

    ajustado = clone(modelo).fit(datos.X, datos.y)
    ficha = {
        **descripcion,
        "entrenado_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "scikit_learn": sklearn.__version__,
        "estudiantes_entrenamiento": int(len(datos)),
        "colegios_entrenamiento": int(datos.grupos.nunique()),
        "tasa_base_entrenamiento": round(float(datos.y.mean()), 4),
        "columnas_de_entrada": list(datos.X.columns),
        "recall_objetivo": recall_objetivo,
        "umbral": umbral,
        "validacion_cruzada": {clave: round(valor, 4) for clave, valor in validacion.resumen().items()},
        "fuera_de_muestra_con_umbral": {clave: round(valor, 4) for clave, valor in fuera_de_muestra.items()},
    }
    return ModeloFinal(ajustado, umbral, ficha)


def guardar_modelo(final: ModeloFinal, directorio: Ruta = "models") -> Path:
    """Guarda el modelo (``joblib``) y su ficha (JSON) en ``directorio``."""
    directorio = Path(directorio)
    directorio.mkdir(parents=True, exist_ok=True)
    joblib.dump({"modelo": final.modelo, "umbral": final.umbral}, directorio / NOMBRE_MODELO)
    (directorio / NOMBRE_FICHA).write_text(json.dumps(final.ficha, ensure_ascii=False, indent=2), encoding="utf-8")
    return directorio / NOMBRE_MODELO


def cargar_modelo(directorio: Ruta = "models") -> ModeloFinal:
    """Carga el modelo final y su ficha."""
    directorio = Path(directorio)
    contenido = joblib.load(directorio / NOMBRE_MODELO)
    ficha = json.loads((directorio / NOMBRE_FICHA).read_text(encoding="utf-8"))
    return ModeloFinal(contenido["modelo"], float(contenido["umbral"]), ficha)
