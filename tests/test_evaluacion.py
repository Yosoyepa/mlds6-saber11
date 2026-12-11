"""Pruebas de las métricas y de la validación agrupada."""

import numpy as np
import pandas as pd
import pytest
from sklearn.dummy import DummyClassifier

from saber11.evaluation import metricas as met
from saber11.evaluation import validacion as val


def test_umbral_alcanza_el_recall_pedido():
    generador = np.random.default_rng(0)
    y = generador.integers(0, 2, 2000)
    p = np.clip(0.3 * y + generador.random(2000) * 0.7, 0, 1)
    umbral = met.umbral_para_recall(y, p, 0.70)
    recall = ((p >= umbral) & (y == 1)).sum() / (y == 1).sum()
    assert recall >= 0.70
    # Un umbral apenas mayor ya no cumple: es el más alto posible.
    siguiente = np.nextafter(umbral, 1)
    assert ((p >= siguiente) & (y == 1)).sum() / (y == 1).sum() < 0.70


def test_umbral_rechaza_recall_invalido():
    with pytest.raises(ValueError):
        met.umbral_para_recall([0, 1], [0.2, 0.8], 0)


def test_metricas_de_un_clasificador_perfecto():
    y = np.array([0, 0, 1, 1])
    resultado = met.calcular_metricas(y, np.array([0.1, 0.2, 0.8, 0.9]), umbral=0.5)
    assert resultado["roc_auc"] == 1.0
    assert resultado["recall"] == 1.0
    assert resultado["precision"] == 1.0
    assert resultado["tasa_alertas"] == 0.5
    assert resultado["elevacion"] == 2.0


def test_matriz_de_confusion_cuenta_bien():
    matriz = met.matriz_de_confusion([0, 0, 1, 1], [0.1, 0.9, 0.2, 0.8], 0.5)
    assert matriz.to_numpy().tolist() == [[1, 1], [1, 1]]


def test_particiones_no_comparten_colegios():
    generador = np.random.default_rng(1)
    grupos = np.repeat(np.arange(200), 10)
    y = generador.integers(0, 2, grupos.size)
    particiones = val.crear_particiones(y, grupos)
    assert len(particiones) == val.N_PARTICIONES
    for entrenamiento, validacion in particiones:
        assert set(grupos[entrenamiento]).isdisjoint(grupos[validacion])
    # Cada fila queda en validación exactamente una vez.
    todas = np.concatenate([validacion for _, validacion in particiones])
    assert sorted(todas) == list(range(grupos.size))


def test_validar_devuelve_predicciones_fuera_de_muestra():
    generador = np.random.default_rng(2)
    X = pd.DataFrame({"a": generador.random(500)})
    y = pd.Series(generador.integers(0, 2, 500))
    particiones = val.crear_particiones(y, np.repeat(np.arange(50), 10))
    resultado = val.validar(DummyClassifier(strategy="prior"), X, y, particiones)
    assert not np.isnan(resultado.probabilidades).any()
    assert len(resultado.por_particion) == val.N_PARTICIONES
    assert resultado.resumen()["roc_auc_media"] == pytest.approx(0.5)


def test_umbrales_por_grupo_igualan_el_recall():
    generador = np.random.default_rng(3)
    n = 4000
    grupo = generador.choice(["rural", "urbano"], n)
    riesgo = np.where(grupo == "rural", 0.45, 0.2)
    y = (generador.random(n) < riesgo).astype(int)
    p = np.clip(riesgo + 0.25 * y + generador.normal(0, 0.15, n), 0, 1)
    tabla = met.comparar_umbrales_por_grupo(grupo, y, p, grupo, y, p, met.umbral_para_recall(y, p))

    unico, por_grupo = tabla.loc["Umbral único"], tabla.loc["Umbral por grupo"]
    assert unico.loc["rural", "recall"] - unico.loc["urbano", "recall"] > 0.1
    assert abs(por_grupo.loc["rural", "recall"] - por_grupo.loc["urbano", "recall"]) < 0.01
    assert por_grupo.loc["rural", "umbral"] > por_grupo.loc["urbano", "umbral"]
    assert unico.loc["Total", "estudiantes"] == n
