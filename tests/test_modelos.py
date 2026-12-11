"""Pruebas de los modelos, del entrenamiento final y de la evaluación en prueba."""

import numpy as np
import pandas as pd
import pytest

from saber11.evaluation import prueba
from saber11.evaluation.validacion import crear_particiones
from saber11.models import catalogo, referencia
from saber11.preprocessing import limpieza as lim
from saber11.training.datos import COLUMNAS_MODELO, Particion, separar
from saber11.training.experimentos import Candidato, comparar
from saber11.training.final import cargar_modelo, entrenar_modelo_final, guardar_modelo


@pytest.fixture(scope="module")
def datos() -> Particion:
    """400 estudiantes sintéticos de 40 colegios; el riesgo depende de la edad y de internet."""
    generador = np.random.default_rng(0)
    n = 400
    tabla = {columna: generador.choice(["A", "B"], n) for columna in COLUMNAS_MODELO}
    tabla["fami_estratovivienda"] = generador.choice(["Sin Estrato", "Estrato 1", "Estrato 2", "Estrato 3"], n)
    tabla["fami_educacionmadre"] = generador.choice(["Ninguno", "Primaria completa", "Postgrado", "No sabe"], n)
    tabla["fami_educacionpadre"] = generador.choice(["Ninguno", "Primaria completa", "Postgrado"], n)
    tabla["fami_personashogar"] = generador.choice(["1 a 2", "3 a 4", "5 a 6"], n)
    tabla["fami_cuartoshogar"] = generador.choice(["Uno", "Dos", "Tres"], n)
    tabla["fami_tieneinternet"] = generador.choice(["Si", "No"], n)
    tabla["cole_depto_ubicacion"] = generador.choice(["BOGOTÁ", "CHOCO"], n)
    tabla["cole_cod_mcpio_ubicacion"] = generador.choice(["11001", "27001", "27006"], n)
    tabla["edad"] = generador.integers(15, 24, n)
    tabla["fami_num_bienes"] = generador.integers(0, 5, n)
    tabla["edad_imputada"] = 0
    X = pd.DataFrame(tabla)[COLUMNAS_MODELO]
    riesgo = 0.1 + 0.07 * (X["edad"] - 15) + 0.25 * (X["fami_tieneinternet"] == "No")
    y = pd.Series((generador.random(n) < riesgo).astype(int))
    return Particion(X=X, y=y, grupos=pd.Series(np.repeat(np.arange(40), 10).astype(str)))


def test_regla_por_estrato():
    X = pd.DataFrame({"fami_estratovivienda": ["Estrato 1", "Sin Estrato", "Estrato 3", lim.SIN_INFORMACION]})
    regla = referencia.ReglaPorEstrato().fit(X)
    assert regla.predict(X).tolist() == [1, 1, 0, 0]
    assert regla.predict_proba(X)[:, 1].tolist() == [1.0, 1.0, 0.0, 0.0]


@pytest.mark.parametrize("construir", [catalogo.logistica_base, catalogo.logistica, catalogo.arbol, catalogo.boosting])
def test_los_modelos_entrenan_y_predicen_probabilidades(datos, construir):
    modelo = construir().fit(datos.X, datos.y)
    probabilidad = modelo.predict_proba(datos.X)[:, 1]
    assert probabilidad.shape == (len(datos),)
    assert ((probabilidad >= 0) & (probabilidad <= 1)).all()


def test_un_modelo_con_variables_excluidas_las_ignora(datos):
    modelo = catalogo.logistica(excluir=["edad"]).fit(datos.X, datos.y)
    alterada = datos.X.assign(edad=99)
    assert np.allclose(modelo.predict_proba(datos.X), modelo.predict_proba(alterada))
    # Las variables excluidas pueden faltar en la entrada.
    assert np.allclose(modelo.predict_proba(datos.X), modelo.predict_proba(datos.X.drop(columns="edad")))


def test_comparar_ordena_resultados_por_candidato(datos):
    particiones = crear_particiones(datos.y, datos.grupos)
    candidatos = [
        Candidato("ingenuo", referencia.modelo_ingenuo()),
        Candidato("regla", referencia.ReglaPorEstrato(), umbral=0.5),
        Candidato("logistica", catalogo.logistica()),
    ]
    tabla, resultados = comparar(candidatos, datos, particiones)
    assert tabla.index.tolist() == ["ingenuo", "regla", "logistica"]
    assert tabla.loc["logistica", "roc_auc_media"] > tabla.loc["ingenuo", "roc_auc_media"]
    assert set(resultados) == {"ingenuo", "regla", "logistica"}


def test_modelo_final_se_guarda_y_se_recupera(datos, tmp_path):
    particiones = crear_particiones(datos.y, datos.grupos)
    final = entrenar_modelo_final(catalogo.logistica(), datos, particiones, {"nombre": "prueba"})
    assert final.ficha["fuera_de_muestra_con_umbral"]["recall"] >= 0.70
    assert set(np.unique(final.alerta(datos.X))) <= {0, 1}

    guardar_modelo(final, tmp_path)
    recuperado = cargar_modelo(tmp_path)
    assert recuperado.umbral == final.umbral
    assert recuperado.ficha["nombre"] == "prueba"
    assert np.allclose(recuperado.probabilidad(datos.X), final.probabilidad(datos.X))


def test_separar_rechaza_particion_desconocida():
    with pytest.raises(ValueError):
        separar(pd.DataFrame({lim.PARTICION: []}), "validacion")


def test_intervalos_contienen_la_estimacion(datos):
    generador = np.random.default_rng(1)
    probabilidad = np.clip(0.3 * datos.y + generador.random(len(datos)) * 0.7, 0, 1)
    tabla = prueba.intervalos_por_bootstrap(datos.y, probabilidad, datos.grupos, umbral=0.5, repeticiones=100)
    assert (tabla["limite_inferior"] <= tabla["estimacion"]).all()
    assert (tabla["estimacion"] <= tabla["limite_superior"]).all()


def test_tabla_de_ganancias_acumula_hasta_el_total(datos):
    generador = np.random.default_rng(2)
    tabla = prueba.tabla_de_ganancias(datos.y, generador.random(len(datos)))
    assert tabla["cobertura_acumulada"].iloc[-1] == pytest.approx(1.0)
    assert tabla["poblacion_acumulada"].iloc[-1] == pytest.approx(1.0)
    assert tabla["estudiantes"].sum() == len(datos)


def test_busqueda_en_rejilla_devuelve_parametros_utilizables(datos):
    from saber11.training import ajuste as aju

    particiones = crear_particiones(datos.y, datos.grupos)
    rejilla = {"modelo__max_depth": [2, 3], "modelo__min_samples_leaf": [20, 40]}
    tabla = aju.buscar_en_rejilla(catalogo.arbol(), rejilla, datos, particiones)
    assert len(tabla) == 4
    assert tabla["roc_auc_media"].is_monotonic_decreasing

    parametros = aju.mejores_parametros(tabla)
    assert set(parametros) == {"max_depth", "min_samples_leaf"}
    assert all(isinstance(valor, int) for valor in parametros.values())
    catalogo.arbol(**parametros).fit(datos.X, datos.y)  # los tipos son válidos para scikit-learn


def test_busqueda_al_azar_respeta_el_presupuesto(datos):
    from saber11.training import ajuste as aju

    particiones = crear_particiones(datos.y, datos.grupos)
    distribuciones = {"modelo__max_iter": [10, 20], "modelo__learning_rate": [0.05, 0.1, 0.2]}
    tabla = aju.buscar_al_azar(catalogo.boosting(), distribuciones, datos, particiones, combinaciones=3)
    assert len(tabla) == 3
    assert {"max_iter", "learning_rate", "roc_auc_media", "pr_auc_media"} <= set(tabla.columns)
