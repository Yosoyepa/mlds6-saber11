"""Registro opcional de experimentos en MLflow.

Las tablas de ``docs/modeling/tablas`` son el registro principal y siempre se
escriben. Si además se quiere explorar los experimentos en la interfaz de
MLflow, el script de modelamiento acepta ``--mlflow`` y cada modelo evaluado
queda como una ejecución en una base local (``mlflow.db``, excluida de Git)::

    pip install -e ".[experimentos]"
    python scripts/training/main.py --mlflow
    mlflow ui --backend-store-uri sqlite:///mlflow.db

MLflow es una dependencia opcional: si no está instalado, el modelamiento
funciona igual y solo se omite este registro.
"""

from __future__ import annotations

import logging
import math
from pathlib import Path
from typing import Dict, Optional, Sequence, Union

import pandas as pd

logger = logging.getLogger(__name__)

EXPERIMENTO = "saber11-bajo-desempeno"


class Registro:
    """Envía resultados a MLflow si está activo; si no, no hace nada."""

    def __init__(self, activo: bool = False, base_de_datos: Union[str, Path] = "mlflow.db"):
        self.activo = activo
        self._mlflow = None
        if not activo:
            return
        try:
            import mlflow
        except ImportError:
            logger.warning("MLflow no está disponible; se continúa sin registrar. Instale con: pip install -e '.[experimentos]'")
            self.activo = False
            return
        mlflow.set_tracking_uri(f"sqlite:///{Path(base_de_datos).as_posix()}")
        mlflow.set_experiment(EXPERIMENTO)
        self._mlflow = mlflow

    def tabla(self, etapa: str, tabla: pd.DataFrame, parametros: Optional[Dict[str, Dict[str, object]]] = None) -> None:
        """Registra cada fila de una tabla de resultados como una ejecución.

        ``parametros`` asocia, de forma opcional, el nombre de cada fila con
        los hiperparámetros del modelo correspondiente.
        """
        if not self.activo:
            return
        for nombre, fila in tabla.iterrows():
            with self._mlflow.start_run(run_name=str(nombre)):
                self._mlflow.set_tag("etapa", etapa)
                self._mlflow.log_params((parametros or {}).get(str(nombre), {}))
                metricas = {
                    str(clave): float(valor)
                    for clave, valor in fila.items()
                    if isinstance(valor, (int, float)) and not math.isnan(float(valor))
                }
                self._mlflow.log_metrics(metricas)

    def modelo(self, nombre: str, metricas: Dict[str, float], parametros: Dict[str, object], archivos: Sequence[Path]) -> None:
        """Registra el modelo final: sus métricas, sus hiperparámetros y sus archivos.

        Se adjuntan los archivos ya guardados en ``models/`` en lugar de volver
        a serializar el modelo. Un fallo del registro no interrumpe el
        entrenamiento: el modelo ya está en disco.
        """
        if not self.activo:
            return
        try:
            with self._mlflow.start_run(run_name=nombre):
                self._mlflow.set_tag("etapa", "final")
                self._mlflow.log_params(parametros)
                self._mlflow.log_metrics({clave: float(valor) for clave, valor in metricas.items()})
                for archivo in archivos:
                    self._mlflow.log_artifact(str(archivo))
        except Exception as error:  # noqa: BLE001 - el registro es accesorio
            logger.warning("No se pudo registrar el modelo final en MLflow: %s", error)
