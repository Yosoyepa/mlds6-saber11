"""Registro de experimentos y versiones del modelo en MLflow.

Las tablas de ``docs/modeling/tablas`` son el registro principal y siempre se
escriben. MLflow agrega la vista por ejecución y el registro de modelos: cada
ejecución lleva etiquetas de trazabilidad (commit de Git, si había cambios sin
guardar, versión de los datos según ``dvc.lock`` y fase de TDSP) y el modelo
final queda como una versión del modelo registrado ``saber11-bajo-desempeno``.

La base es local (``mlflow.db`` y ``mlruns/``, excluidas de Git)::

    pip install -e ".[experimentos]"
    python scripts/training/main.py --mlflow          # al entrenar
    python scripts/training/registrar_en_mlflow.py    # con los resultados ya versionados
    mlflow ui --backend-store-uri sqlite:///mlflow.db

MLflow es una dependencia opcional: si no está instalado, el modelamiento
funciona igual y solo se omite este registro.
"""

from __future__ import annotations

import hashlib
import logging
import math
import re
import subprocess
from pathlib import Path
from typing import Dict, Mapping, Optional, Sequence, Union

import pandas as pd

logger = logging.getLogger(__name__)

EXPERIMENTO = "saber11-bajo-desempeno"
MODELO_REGISTRADO = "saber11-bajo-desempeno"
ALIAS_PRODUCCION = "produccion"
DATOS_PROCESADOS = "data/processed/saber11_20224_d7_procesado.csv"

# Tipos propios del modelo que MLflow (formato skops) debe aceptar al guardarlo.
# El modelo lo entrena este mismo proyecto, así que son de confianza.
TIPOS_DE_CONFIANZA = [
    "numpy.dtype",
    "saber11.preprocessing.caracteristicas.VariablesDerivadas",
    "saber11.preprocessing.seleccion.ExcluirVariables",
    "sklearn.ensemble._hist_gradient_boosting.predictor.TreePredictor",
    "sklearn.model_selection._split.KFold",
]

# Fase de TDSP a la que pertenece cada etapa del registro.
FASE_TDSP = {
    "linea_base": "modeling",
    "caracteristicas": "modeling",
    "seleccion": "modeling",
    "modelos": "modeling",
    "pesos_de_clase": "modeling",
    "modelos_ajustados": "modeling",
    "final": "modeling",
    "evaluacion": "evaluation",
    "aceptacion": "acceptance",
}


def _git(raiz: Path, *argumentos: str) -> Optional[str]:
    try:
        salida = subprocess.run(["git", *argumentos], cwd=raiz, capture_output=True, text=True, timeout=10, check=True)
    except (OSError, subprocess.SubprocessError):
        return None
    return salida.stdout.strip()


def version_de_datos(raiz: Union[str, Path], ruta: str = DATOS_PROCESADOS) -> str:
    """Huella MD5 (8 caracteres) que ``dvc.lock`` registra para ``ruta``."""
    archivo = Path(raiz) / "dvc.lock"
    if not archivo.exists():
        return "desconocida"
    patron = re.compile(r"-\s+path:\s*" + re.escape(ruta) + r"\s*\n(?:\s+\w+:.*\n)*?\s+md5:\s*([0-9a-f]{32})")
    coincidencia = patron.search(archivo.read_text(encoding="utf-8"))
    return coincidencia.group(1)[:8] if coincidencia else "desconocida"


def huella_sha256(ruta: Union[str, Path]) -> str:
    digesto = hashlib.sha256()
    with open(ruta, "rb") as archivo:
        for bloque in iter(lambda: archivo.read(1 << 20), b""):
            digesto.update(bloque)
    return digesto.hexdigest()


def etiquetas_de_trazabilidad(raiz: Union[str, Path]) -> Dict[str, str]:
    """Etiquetas comunes a todas las ejecuciones: código y datos con que se obtuvieron."""
    raiz = Path(raiz)
    commit = _git(raiz, "rev-parse", "HEAD")
    cambios = _git(raiz, "status", "--porcelain", "--untracked-files=no")
    return {
        "git_commit": commit or "desconocido",
        "git_dirty": "desconocido" if cambios is None else str(bool(cambios)),
        "data_version": version_de_datos(raiz),
    }


def _numericas(valores: Mapping[str, object]) -> Dict[str, float]:
    return {
        str(clave): float(valor)
        for clave, valor in valores.items()
        if isinstance(valor, (int, float)) and not isinstance(valor, bool) and not math.isnan(float(valor))
    }


def _nombre_de_metrica(nombre: str) -> str:
    """MLflow solo acepta letras, números y unos pocos signos en los nombres."""
    return re.sub(r"[^0-9A-Za-z_\-. /]", "_", nombre)


class Registro:
    """Envía resultados a MLflow si está activo; si no, no hace nada."""

    def __init__(
        self,
        activo: bool = False,
        base_de_datos: Union[str, Path] = "mlflow.db",
        raiz: Optional[Union[str, Path]] = None,
        etiquetas: Optional[Mapping[str, str]] = None,
    ):
        self.activo = activo
        self._mlflow = None
        self.etiquetas: Dict[str, str] = {}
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
        self.etiquetas = {**etiquetas_de_trazabilidad(raiz or Path(base_de_datos).parent), **(etiquetas or {})}

    def _etiquetar(self, etapa: str) -> None:
        self._mlflow.set_tags({**self.etiquetas, "etapa": etapa, "tdsp_stage": FASE_TDSP.get(etapa, "modeling")})

    def tabla(self, etapa: str, tabla: pd.DataFrame, parametros: Optional[Dict[str, Dict[str, object]]] = None) -> None:
        """Registra cada fila de una tabla de resultados como una ejecución.

        ``parametros`` asocia, de forma opcional, el nombre de cada fila con
        los hiperparámetros del modelo correspondiente.
        """
        if not self.activo:
            return
        for nombre, fila in tabla.iterrows():
            with self._mlflow.start_run(run_name=str(nombre)):
                self._etiquetar(etapa)
                self._mlflow.log_params((parametros or {}).get(str(nombre), {}))
                self._mlflow.log_metrics(_numericas(fila.to_dict()))

    def metricas(self, etapa: str, nombre: str, metricas: Mapping[str, object], parametros: Optional[Mapping[str, object]] = None) -> None:
        """Registra una ejecución suelta, por ejemplo la medición en una muestra de evaluación."""
        if not self.activo:
            return
        with self._mlflow.start_run(run_name=nombre):
            self._etiquetar(etapa)
            self._mlflow.log_params(dict(parametros or {}))
            self._mlflow.log_metrics({_nombre_de_metrica(k): v for k, v in _numericas(metricas).items()})

    def modelo(
        self,
        nombre: str,
        metricas: Dict[str, float],
        parametros: Dict[str, object],
        archivos: Sequence[Path],
        registrar: bool = True,
    ) -> Optional[str]:
        """Registra el modelo final y lo publica como una versión del modelo registrado.

        Se adjuntan los archivos ya guardados en ``models/`` (el que usa el
        servicio) y, si ``registrar`` es verdadero, se agrega una copia en
        formato MLflow como nueva versión de ``saber11-bajo-desempeno`` con el
        alias ``produccion``. La versión lleva la huella SHA-256 del archivo
        desplegado, la misma que verifica el servicio al arrancar. Un fallo
        del registro no interrumpe el entrenamiento: el modelo ya está en disco.
        Devuelve el número de versión registrada.
        """
        if not self.activo:
            return None
        try:
            with self._mlflow.start_run(run_name=nombre):
                self._etiquetar("final")
                self._mlflow.log_params(parametros)
                self._mlflow.log_metrics(_numericas(metricas))
                for archivo in archivos:
                    self._mlflow.log_artifact(str(archivo))
                if not registrar:
                    return None
                modelo_joblib = next(Path(a) for a in archivos if Path(a).suffix == ".joblib")
                huella = huella_sha256(modelo_joblib)
                self._mlflow.set_tag("model_sha256", huella)
                import joblib
                import sklearn

                info = self._mlflow.sklearn.log_model(
                    joblib.load(modelo_joblib),
                    name="modelo",
                    registered_model_name=MODELO_REGISTRADO,
                    pip_requirements=[f"scikit-learn=={sklearn.__version__}", "pandas"],
                    skops_trusted_types=TIPOS_DE_CONFIANZA,
                )
            cliente = self._mlflow.MlflowClient()
            version = str(info.registered_model_version)
            cliente.set_registered_model_alias(MODELO_REGISTRADO, ALIAS_PRODUCCION, version)
            for clave, valor in {**self.etiquetas, "model_sha256": huella, "familia": str(parametros.get("familia", nombre))}.items():
                cliente.set_model_version_tag(MODELO_REGISTRADO, version, clave, valor)
            return version
        except Exception as error:  # noqa: BLE001 - el registro es accesorio
            logger.warning("No se pudo registrar el modelo final en MLflow: %s", error)
            return None
