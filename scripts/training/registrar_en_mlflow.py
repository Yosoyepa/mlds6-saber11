"""Registra en MLflow los resultados ya versionados del proyecto, sin reentrenar.

Reconstruye el experimento ``saber11-bajo-desempeno`` a partir de las tablas
de ``docs/`` y del modelo de ``models/``: línea base, comparación de familias,
modelos ajustados, modelo final (como versión del modelo registrado, con el
alias ``produccion``), evaluación en la partición de prueba y mediciones de
aceptación. Cada ejecución lleva el commit, la versión de los datos según
``dvc.lock`` y la fase de TDSP, y la etiqueta ``origen=resultados_versionados``
para distinguirla de las que escribe el entrenamiento con ``--mlflow``.

Al final exporta el resumen de ejecuciones y de versiones del modelo a
``docs/modeling/mlflow/``, que sí se versiona en Git.

Uso::

    pip install -e ".[experimentos]"
    python scripts/training/registrar_en_mlflow.py
    mlflow ui --backend-store-uri sqlite:///mlflow.db
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[2]
try:
    import saber11  # noqa: F401
except ImportError:  # ejecución sin instalar el paquete
    sys.path.insert(0, str(RAIZ / "src"))

from saber11.training.registro import ALIAS_PRODUCCION, EXPERIMENTO, MODELO_REGISTRADO, Registro  # noqa: E402

logger = logging.getLogger("registrar_en_mlflow")

TABLAS_MODELO = RAIZ / "docs" / "modeling" / "tablas"
TABLAS_ACEPTACION = RAIZ / "docs" / "acceptance" / "tablas"
SALIDA = RAIZ / "docs" / "modeling" / "mlflow"
FAMILIAS = {
    "Regresión logística": "logistica",
    "Árbol de decisión": "arbol",
    "Bosque aleatorio": "bosque",
    "Gradient boosting": "boosting",
}


def leer(ruta: Path) -> pd.DataFrame:
    return pd.read_csv(ruta, index_col=0)


def registrar(registro: Registro) -> str:
    mejores = json.loads((TABLAS_MODELO / "05_mejores_parametros.json").read_text(encoding="utf-8"))
    parametros = {nombre: mejores[clave] for nombre, clave in FAMILIAS.items()}

    registro.tabla("linea_base", leer(TABLAS_MODELO / "01_linea_base.csv"))
    registro.tabla("modelos", leer(TABLAS_MODELO / "04_comparacion_modelos.csv"))
    registro.tabla("modelos_ajustados", leer(TABLAS_MODELO / "06_modelos_ajustados.csv"), parametros)

    ficha = json.loads((RAIZ / "models" / "modelo_final.json").read_text(encoding="utf-8"))
    version = registro.modelo(
        ficha["nombre"],
        {**ficha["validacion_cruzada"], "umbral": ficha["umbral"]},
        {**ficha["hiperparametros"], "familia": ficha["familia"], "variables": 27 - len(ficha["variables_excluidas"])},
        [RAIZ / "models" / "modelo_final.joblib", RAIZ / "models" / "modelo_final.json"],
    )

    prueba = json.loads((TABLAS_MODELO / "07_resumen_prueba.json").read_text(encoding="utf-8"))
    registro.metricas(
        "evaluacion",
        "Prueba 2022 · colegios no vistos",
        {**prueba["metricas_prueba"], "estudiantes": prueba["estudiantes_prueba"], "colegios": prueba["colegios_prueba"]},
        {"modelo_version": version or "sin registrar", "umbral": round(prueba["umbral"], 4)},
    )

    for muestra, fila in leer(TABLAS_ACEPTACION / "01_metricas_por_muestra.csv").iterrows():
        registro.metricas("aceptacion", str(muestra), fila.to_dict(), {"modelo_version": version or "sin registrar", "periodo": int(fila["periodo"])})
    return version or "sin registrar"


def exportar() -> None:
    """Escribe en ``docs/modeling/mlflow`` el resumen de ejecuciones y de versiones del modelo."""
    import mlflow

    SALIDA.mkdir(parents=True, exist_ok=True)
    ejecuciones = mlflow.search_runs(experiment_names=[EXPERIMENTO], order_by=["attributes.start_time ASC"])
    columnas = [
        "run_id", "tags.mlflow.runName", "tags.tdsp_stage", "tags.etapa", "tags.git_commit", "tags.git_dirty",
        "tags.data_version", "tags.origen", "metrics.roc_auc_media", "metrics.roc_auc", "metrics.recall_media",
        "metrics.recall", "metrics.precision_media", "metrics.precision", "tags.model_sha256",
    ]
    tabla = ejecuciones.reindex(columns=columnas).rename(columns=lambda c: c.split(".", 1)[-1].replace("mlflow.runName", "ejecucion"))
    tabla.round(4).to_csv(SALIDA / "ejecuciones.csv", index=False)

    cliente = mlflow.MlflowClient()
    versiones = [
        {
            "modelo": v.name,
            "version": v.version,
            "alias": ", ".join(cliente.get_model_version(v.name, v.version).aliases),
            "run_id": v.run_id,
            "creada_utc": pd.Timestamp(v.creation_timestamp, unit="ms", tz="UTC").isoformat(),
            **{clave: v.tags.get(clave, "") for clave in ("model_sha256", "git_commit", "data_version", "familia")},
        }
        for v in cliente.search_model_versions(f"name='{MODELO_REGISTRADO}'")
    ]
    pd.DataFrame(versiones, columns=["modelo", "version", "alias", "run_id", "creada_utc", "model_sha256", "git_commit", "data_version", "familia"]).sort_values("version").to_csv(SALIDA / "versiones_del_modelo.csv", index=False)
    logger.info("Exportadas %d ejecuciones y %d versiones del modelo a %s.", len(tabla), len(versiones), SALIDA)


def main() -> int:
    analizador = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    analizador.add_argument("--base", default=str(RAIZ / "mlflow.db"), help="Base SQLite de MLflow.")
    analizador.add_argument("--solo-exportar", action="store_true", help="No registra nada; solo exporta el resumen.")
    argumentos = analizador.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s", datefmt="%H:%M:%S")

    os.chdir(RAIZ)  # MLflow guarda sus artefactos en la carpeta de trabajo
    registro = Registro(True, argumentos.base, RAIZ, {"origen": "resultados_versionados"})
    if not registro.activo:
        logger.error("MLflow no está instalado: pip install -e '.[experimentos]'")
        return 1
    if not argumentos.solo_exportar:
        version = registrar(registro)
        logger.info("Modelo %s versión %s con alias '%s'.", MODELO_REGISTRADO, version, ALIAS_PRODUCCION)
    exportar()
    return 0


if __name__ == "__main__":
    sys.exit(main())
