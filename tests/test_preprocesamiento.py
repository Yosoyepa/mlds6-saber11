"""Pruebas del preprocesamiento con datos sintéticos (no requieren red)."""

import pandas as pd
import pytest

from saber11.database.carga import COLUMNAS
from saber11.preprocessing import limpieza as lim


@pytest.fixture
def datos() -> pd.DataFrame:
    """Seis examinados de tres colegios, con los problemas que trae la fuente."""
    tabla = pd.DataFrame({columna: ["X"] * 6 for columna in COLUMNAS})
    tabla["estu_consecutivo"] = [f"SB11202240{i:06d}" for i in range(6)]
    tabla["cole_cod_dane_establecimiento"] = ["105001000001"] * 2 + ["205001000002"] * 2 + ["305001000003"] * 2
    tabla["cole_cod_mcpio_ubicacion"] = "05001"
    tabla["estu_cod_reside_mcpio"] = ["05001", "05001", "05002", "05001", "05001", "05001"]
    tabla["estu_estadoinvestigacion"] = ["PUBLICAR"] * 5 + ["VALIDEZ OFICINA JURÍDICA"]
    tabla["punt_global"] = [150.0, 209.0, 210.0, 300.0, 250.0, 400.0]
    tabla["estu_fechanacimiento"] = pd.to_datetime(
        ["2005-03-10", "2022-01-01", None, "2004-09-02", "1950-01-01", "2005-01-01"]
    )
    tabla["estu_tipodocumento"] = ["TI", "CC", "PPT", "TI", "TI", "TI"]
    tabla["estu_nacionalidad"] = ["COLOMBIA", "VENEZUELA", "PERÚ", "COLOMBIA", "COLOMBIA", "COLOMBIA"]
    tabla["fami_tieneinternet"] = ["Si", "No", None, "Si", "Si", "Si"]
    tabla["fami_tienecomputador"] = ["Si", "No", None, "No", "Si", "Si"]
    tabla["fami_tienelavadora"] = ["Si", None, None, "No", "Si", "Si"]
    tabla["fami_tieneautomovil"] = ["Si", "No", None, "No", "Si", "Si"]
    tabla["fami_estratovivienda"] = ["Estrato 1", None, "Estrato 2 ", "Estrato 3", "Estrato 1", "Estrato 1"]
    return tabla


def test_objetivo_usa_umbral_estricto():
    objetivo = lim.construir_objetivo(pd.Series([209.0, 210.0, 211.0]), umbral=210)
    assert objetivo.tolist() == [1, 0, 0]


def test_edad_en_anios_cumplidos():
    fechas = pd.to_datetime(["2005-09-01", "2005-09-02", "2005-08-31", None])
    edad = lim.calcular_edad(pd.Series(fechas), pd.Timestamp("2022-09-01"))
    assert edad.iloc[:3].tolist() == [17.0, 16.0, 17.0]
    assert pd.isna(edad.iloc[3])


def test_edades_inverosimiles_quedan_faltantes():
    edad = lim.anular_edades_inverosimiles(pd.Series([0.0, 13.0, 14.0, 70.0, 71.0, 122.0]))
    assert edad.isna().tolist() == [True, True, False, False, True, True]


def test_agrupar_poco_frecuentes_conserva_faltantes():
    serie = lim.agrupar_poco_frecuentes(pd.Series(["TI", "PPT", None]), ["TI"])
    assert serie.iloc[:2].tolist() == ["TI", "OTRO"]
    assert pd.isna(serie.iloc[2])


def test_contar_bienes_distingue_sin_respuesta(datos):
    bienes = lim.contar_bienes(datos)
    assert bienes.iloc[0] == 4
    assert bienes.iloc[1] == 0
    assert pd.isna(bienes.iloc[2])


def test_particion_es_determinista_y_por_colegio():
    codigos = pd.Series([f"1{i:011d}" for i in range(500)] * 2)
    primera = lim.asignar_particion(codigos)
    segunda = lim.asignar_particion(codigos.sample(frac=1, random_state=1)).sort_index()
    assert primera.equals(segunda)
    assert (primera.groupby(codigos).nunique() == 1).all()
    assert 0.12 < (primera == lim.PRUEBA).mean() < 0.28


def test_particion_rechaza_fraccion_invalida():
    with pytest.raises(ValueError):
        lim.asignar_particion(pd.Series(["1"]), fraccion_prueba=1.5)


def test_preprocesar_entrega_tabla_completa(datos):
    resultado = lim.preprocesar(datos)
    tabla, informe = resultado.datos, resultado.informe

    assert list(tabla.columns) == lim.COLUMNAS_SALIDA
    assert len(tabla) == 5
    assert informe["filas_descartadas_resultado_no_validado"] == 1
    assert tabla.isna().sum().sum() == 0
    assert tabla[lim.OBJETIVO].tolist() == [1, 1, 0, 0, 0]
    assert tabla["estu_tipodocumento"].tolist() == ["TI", "CC", "OTRO", "TI", "TI"]
    assert tabla["estu_nacionalidad"].tolist() == ["COLOMBIA", "VENEZUELA", "OTRO", "COLOMBIA", "COLOMBIA"]
    assert tabla["estu_reside_mcpio_colegio"].tolist() == ["Si", "Si", "No", "Si", "Si"]
    assert tabla["fami_estratovivienda"].tolist()[1:3] == [lim.SIN_INFORMACION, "Estrato 2"]
    # Edades: una válida de 17, una imposible, una sin fecha, una de 17 y una de 72.
    assert tabla["edad_imputada"].tolist() == [0, 1, 1, 0, 1]
    assert informe["edades_inverosimiles_anuladas"] == 2
    assert set(tabla[lim.PARTICION]) <= {lim.ENTRENAMIENTO, lim.PRUEBA}


def test_preprocesar_no_modifica_la_entrada(datos):
    copia = datos.copy(deep=True)
    lim.preprocesar(datos)
    pd.testing.assert_frame_equal(datos, copia)
