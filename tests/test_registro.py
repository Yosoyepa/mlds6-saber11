"""Pruebas del registro de experimentos y de la trazabilidad en MLflow."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pandas as pd
import pytest

from saber11.training import registro as reg

RAIZ = Path(__file__).resolve().parents[1]

LOCK = """schema: '2.0'
stages:
  preprocesamiento:
    outs:
    - path: data/processed/saber11_20224_d7_procesado.csv
      hash: md5
      md5: 5419196c170dae2adbf1cdc4f319f1c3
      size: 123
"""


def test_version_de_datos_lee_la_huella_de_dvc_lock(tmp_path):
    (tmp_path / "dvc.lock").write_text(LOCK, encoding="utf-8")
    assert reg.version_de_datos(tmp_path) == "5419196c"


def test_version_de_datos_sin_lock_es_desconocida(tmp_path):
    assert reg.version_de_datos(tmp_path) == "desconocida"


def test_version_de_datos_coincide_con_el_lock_del_repositorio():
    assert len(reg.version_de_datos(RAIZ)) == 8


def test_etiquetas_fuera_de_un_repositorio(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    etiquetas = reg.etiquetas_de_trazabilidad(tmp_path)
    assert etiquetas == {"git_commit": "desconocido", "git_dirty": "desconocido", "data_version": "desconocida"}


def test_etiquetas_en_un_repositorio(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "a.txt").write_text("x", encoding="utf-8")
    subprocess.run(["git", "add", "a.txt"], cwd=tmp_path, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "c"], cwd=tmp_path, check=True)
    limpio = reg.etiquetas_de_trazabilidad(tmp_path)
    assert len(limpio["git_commit"]) == 40 and limpio["git_dirty"] == "False"
    (tmp_path / "a.txt").write_text("y", encoding="utf-8")
    assert reg.etiquetas_de_trazabilidad(tmp_path)["git_dirty"] == "True"


def test_cada_etapa_tiene_fase_tdsp():
    assert set(reg.FASE_TDSP.values()) == {"modeling", "evaluation", "acceptance"}


def test_registro_inactivo_no_hace_nada():
    registro = reg.Registro(activo=False)
    registro.tabla("linea_base", pd.DataFrame({"roc_auc_media": [0.7]}, index=["m"]))
    assert registro.modelo("m", {}, {}, []) is None


def test_registro_etiqueta_las_ejecuciones(tmp_path, monkeypatch):
    mlflow = pytest.importorskip("mlflow")
    monkeypatch.chdir(tmp_path)
    (tmp_path / "dvc.lock").write_text(LOCK, encoding="utf-8")
    registro = reg.Registro(True, tmp_path / "mlflow.db", tmp_path, {"origen": "prueba"})
    registro.tabla("modelos_ajustados", pd.DataFrame({"roc_auc_media": [0.79]}, index=["Gradient boosting"]), {"Gradient boosting": {"max_iter": 10}})
    registro.metricas("aceptacion", "2019 · colegios no vistos", {"roc_auc": 0.798, "periodo": 20194, "texto": "x"})
    ejecuciones = mlflow.search_runs(experiment_names=[reg.EXPERIMENTO])
    assert len(ejecuciones) == 2
    assert set(ejecuciones["tags.tdsp_stage"]) == {"modeling", "acceptance"}
    assert set(ejecuciones["tags.data_version"]) == {"5419196c"}
    assert set(ejecuciones["tags.origen"]) == {"prueba"}
    assert ejecuciones["params.max_iter"].dropna().tolist() == ["10"]
