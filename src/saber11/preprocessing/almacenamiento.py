"""Lectura y escritura de la tabla procesada."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Union

import pandas as pd

from saber11.preprocessing.limpieza import COLUMNA_COLEGIO, COLUMNAS_GEOGRAFICAS, LLAVE

Ruta = Union[str, Path]

#: Columnas que son códigos y deben leerse como texto (pueden empezar por cero).
COLUMNAS_CODIGO = [LLAVE, COLUMNA_COLEGIO, *COLUMNAS_GEOGRAFICAS]


def ruta_procesada(ruta_cruda: Ruta, directorio: Ruta = "data/processed") -> Path:
    """Ruta de la tabla procesada que corresponde a un archivo crudo."""
    return Path(directorio) / f"{Path(ruta_cruda).stem}_procesado.csv"


def guardar_procesado(datos: pd.DataFrame, ruta: Ruta, informe: Dict[str, object]) -> Path:
    """Guarda la tabla procesada en CSV (UTF-8) y el informe en ``.meta.json``.

    El archivo de metadatos incluye la fecha de generación y la huella SHA-256
    del CSV, para poder comprobar con qué datos se entrenó un modelo.
    """
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    datos.to_csv(ruta, index=False, encoding="utf-8")

    metadatos = {
        "generado_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sha256": hashlib.sha256(ruta.read_bytes()).hexdigest(),
        **informe,
    }
    ruta.with_suffix(".meta.json").write_text(
        json.dumps(metadatos, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return ruta


def cargar_procesado(ruta: Ruta) -> pd.DataFrame:
    """Lee la tabla procesada conservando los códigos como texto."""
    return pd.read_csv(
        ruta,
        encoding="utf-8",
        dtype={columna: str for columna in COLUMNAS_CODIGO},
        keep_default_na=False,
        na_values=[""],
    )
