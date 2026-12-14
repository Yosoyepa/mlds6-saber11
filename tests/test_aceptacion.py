"""Pruebas de la evaluación con datos externos (``saber11.evaluation.externa``)."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from saber11.evaluation import externa
from saber11.preprocessing import limpieza as lim

RAIZ = Path(__file__).resolve().parents[1]


class ModeloDeJuguete:
    """Devuelve como probabilidad la columna ``p`` y cuenta cuántas veces lo llaman."""

    def __init__(self):
        self.tamanos = []

    def predict_proba(self, X):
        self.tamanos.append(len(X))
        p = X["p"].to_numpy(dtype="float64")
        return np.column_stack([1 - p, p])


def test_la_fecha_de_referencia_conserva_dia_y_mes_y_cambia_el_anio():
    assert externa.fecha_de_referencia("20194") == pd.Timestamp("2019-09-01")
    assert externa.fecha_de_referencia("20224") == lim.FECHA_REFERENCIA_EDAD


@pytest.mark.parametrize("tam_bloque", [1, 3, 7, 100])
def test_puntuar_por_bloques_da_lo_mismo_que_puntuar_de_una_vez(tam_bloque):
    X = pd.DataFrame({"p": np.linspace(0.05, 0.95, 7)})
    modelo = ModeloDeJuguete()
    resultado = externa.puntuar_por_bloques(modelo, X, tam_bloque)
    assert np.allclose(resultado, X["p"])
    assert max(modelo.tamanos) <= tam_bloque
    assert sum(modelo.tamanos) == len(X)


def test_puntuar_por_bloques_rechaza_un_bloque_vacio():
    with pytest.raises(ValueError):
        externa.puntuar_por_bloques(ModeloDeJuguete(), pd.DataFrame({"p": [0.5]}), 0)


def test_filtrar_colegios_separa_por_particion():
    tabla = pd.DataFrame({lim.PARTICION: [lim.PRUEBA, lim.ENTRENAMIENTO, lim.PRUEBA], "x": [1, 2, 3]})
    assert externa.filtrar_colegios(tabla, lim.PRUEBA)["x"].tolist() == [1, 3]
    assert externa.filtrar_colegios(tabla, lim.ENTRENAMIENTO)["x"].tolist() == [2]
    assert len(externa.filtrar_colegios(tabla, None)) == 3
    with pytest.raises(ValueError):
        externa.filtrar_colegios(tabla, "validacion")


def test_deteccion_por_puntaje_separa_aciertos_de_falsas_alertas():
    puntaje = [150, 155, 205, 209, 210, 215, 300]
    probabilidad = [0.9, 0.8, 0.6, 0.1, 0.7, 0.2, 0.05]
    tabla = externa.deteccion_por_puntaje(puntaje, probabilidad, umbral=0.5).set_index("desde")

    assert tabla.loc[150.0, "porcentaje_marcado"] == 100  # dos estudiantes, los dos marcados
    assert tabla.loc[200.0, "porcentaje_marcado"] == 50  # 205 marcado, 209 no
    assert tabla.loc[200.0, "bajo_desempeno"]  # la franja 200 a 210 queda por debajo del corte
    assert not tabla.loc[210.0, "bajo_desempeno"]  # 210 ya no es bajo desempeño
    assert tabla.loc[210.0, "porcentaje_marcado"] == 50  # una falsa alerta de dos
    assert tabla["estudiantes"].sum() == len(puntaje)


def test_categorias_nuevas_informa_solo_lo_que_no_estaba_en_la_referencia():
    referencia = pd.DataFrame({"jornada": ["MAÑANA", "TARDE"], "zona": ["URBANO", "RURAL"]})
    tabla = pd.DataFrame({"jornada": ["MAÑANA", "NOCTURNA", "NOCTURNA", "TARDE"], "zona": ["URBANO"] * 4})
    nuevas = externa.categorias_nuevas(tabla, referencia, ["jornada", "zona"])
    assert nuevas.index.tolist() == [("jornada", "NOCTURNA")]
    assert nuevas.loc[("jornada", "NOCTURNA"), "estudiantes"] == 2
    assert nuevas.loc[("jornada", "NOCTURNA"), "porcentaje"] == 50


def test_intervalos_de_brecha_recupera_una_diferencia_conocida():
    generador = np.random.default_rng(0)
    colegios, filas = 200, []
    for colegio in range(colegios):
        zona = "RURAL" if colegio % 2 else "URBANO"
        detecta = 0.9 if zona == "RURAL" else 0.6  # recall de cada zona
        for _ in range(20):
            filas.append((f"c{colegio}", zona, 1, 0.9 if generador.random() < detecta else 0.1))
    tabla = pd.DataFrame(filas, columns=["colegio", "zona", "y", "p"])

    resultado = externa.intervalos_de_brecha(tabla["y"], tabla["p"], tabla["colegio"], tabla["zona"], 0.5, ("RURAL", "URBANO"), repeticiones=200)
    assert resultado["brecha"] == pytest.approx(0.3, abs=0.04)
    assert resultado["limite_inferior"] < resultado["brecha"] < resultado["limite_superior"]
    assert resultado["limite_superior"] - resultado["limite_inferior"] < 0.12

    invertida = externa.intervalos_de_brecha(tabla["y"], tabla["p"], tabla["colegio"], tabla["zona"], 0.5, ("URBANO", "RURAL"), repeticiones=50)
    assert invertida["brecha"] == pytest.approx(-resultado["brecha"])


def test_resumen_de_muestra_cuenta_estudiantes_y_colegios():
    tabla = pd.DataFrame({lim.OBJETIVO: [1, 0, 1, 0], lim.COLUMNA_COLEGIO: ["a", "a", "b", "c"]})
    resumen = externa.resumen_de_muestra(tabla, [0.9, 0.2, 0.4, 0.6], umbral=0.5)
    assert resumen["estudiantes"] == 4 and resumen["colegios"] == 3
    assert resumen["tasa_base"] == 0.5
    assert resumen["recall"] == 0.5 and resumen["precision"] == 0.5
    assert resumen["probabilidad_media"] == pytest.approx(0.525)


def test_preparar_reproduce_la_tabla_procesada_del_entrenamiento():
    """Con las medianas de entrenamiento, ``preparar`` y ``preprocesar`` deben coincidir fila por fila."""
    from saber11.database import carga
    from saber11.preprocessing import cargar_procesado, ruta_procesada

    crudo = carga.ruta_por_defecto(RAIZ / "data" / "raw")
    procesado = ruta_procesada(crudo, RAIZ / "data" / "processed")
    if not crudo.exists() or not procesado.exists():
        pytest.skip("Requiere los datos crudos y procesados (no están en un clon limpio).")

    esperado = cargar_procesado(procesado)
    obtenido = externa.preparar(carga.cargar_saber11(crudo), carga.PERIODO_POR_DEFECTO, mediana_edad=17, mediana_bienes=2)
    assert list(obtenido.columns) == list(esperado.columns)
    assert len(obtenido) == len(esperado)
    for columna in esperado.columns:
        assert (obtenido[columna].astype(str).to_numpy() == esperado[columna].astype(str).to_numpy()).all(), columna
