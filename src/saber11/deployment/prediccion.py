"""Carga del modelo y predicción para el servicio.

Este módulo no importa el código de entrenamiento: solo necesita el archivo
del modelo, su ficha y las clases de ``saber11.preprocessing`` que el
*pipeline* guardado lleva dentro. Así la imagen de despliegue queda con las
dependencias mínimas (sin matplotlib, requests ni MLflow).
"""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import Dict, FrozenSet, List, Optional, Sequence, Union

import joblib

from saber11.deployment import entrada
from saber11.deployment.esquemas import Estudiante, Prediccion

Ruta = Union[str, Path]

NOMBRE_MODELO = "modelo_final.joblib"
NOMBRE_FICHA = "modelo_final.json"
COLUMNA_MUNICIPIO = "cole_cod_mcpio_ubicacion"
ADVERTENCIA_MUNICIPIO = "municipio sin estudiantes en el entrenamiento: se usó la tasa media nacional"

logger = logging.getLogger(__name__)


class ModeloNoDisponible(RuntimeError):
    """El modelo no se pudo cargar o no es el esperado."""


def huella_sha256(ruta: Ruta) -> str:
    """Huella SHA-256 de un archivo, en hexadecimal."""
    resumen = hashlib.sha256()
    with open(ruta, "rb") as archivo:
        for bloque in iter(lambda: archivo.read(1 << 20), b""):
            resumen.update(bloque)
    return resumen.hexdigest()


def _municipios_conocidos(modelo) -> Optional[FrozenSet[str]]:
    """Municipios que el codificador por tasa objetivo vio en entrenamiento."""
    try:
        columnas = modelo.named_steps["caracteristicas"].named_steps["columnas"]
        for _, transformador, nombres in columnas.transformers_:
            if COLUMNA_MUNICIPIO in list(nombres):
                codificador = transformador.steps[-1][1] if hasattr(transformador, "steps") else transformador
                return frozenset(codificador.categories_[list(nombres).index(COLUMNA_MUNICIPIO)])
    except (AttributeError, KeyError, IndexError, TypeError):
        pass
    return None


class Predictor:
    """Modelo en memoria, listo para atender solicitudes.

    Se construye una sola vez al arrancar el servicio; después solo se lee,
    de modo que puede compartirse entre solicitudes.
    """

    def __init__(self, modelo, umbral: float, ficha: Dict[str, object], sha256: str) -> None:
        self.modelo = modelo
        self.umbral = float(umbral)
        self.ficha = ficha
        self.sha256 = sha256
        excluidas = set(ficha.get("variables_excluidas", []))
        self.columnas = [c for c in ficha["columnas_de_entrada"] if c not in excluidas]
        faltan = [c for c in self.columnas if c not in entrada.COLUMNAS_DISPONIBLES]
        if faltan:
            raise ModeloNoDisponible(f"El modelo necesita variables que el servicio no recibe: {faltan}.")
        self.municipios = _municipios_conocidos(modelo)

    @classmethod
    def cargar(cls, directorio: Ruta = "models", sha256_esperado: Optional[str] = None) -> "Predictor":
        """Carga el modelo y su ficha desde ``directorio``.

        Si se indica ``sha256_esperado`` y el archivo no coincide, no se
        carga: un archivo ``joblib`` ejecuta código al abrirse, así que solo
        debe abrirse el que publicó el proceso de entrenamiento.
        """
        directorio = Path(directorio)
        ruta = directorio / NOMBRE_MODELO
        if not ruta.exists() or not (directorio / NOMBRE_FICHA).exists():
            raise ModeloNoDisponible(f"No se encontró el modelo en {directorio.resolve()}.")
        sha256 = huella_sha256(ruta)
        if sha256_esperado and sha256 != sha256_esperado.lower():
            raise ModeloNoDisponible(f"La huella del modelo ({sha256}) no coincide con la esperada.")
        contenido = joblib.load(ruta)
        ficha = json.loads((directorio / NOMBRE_FICHA).read_text(encoding="utf-8"))
        predictor = cls(contenido["modelo"], contenido["umbral"], ficha, sha256)
        logger.info("Modelo cargado: %s (umbral %.4f).", predictor.version, predictor.umbral)
        return predictor

    @property
    def version(self) -> str:
        """Identifica el modelo: familia, fecha de entrenamiento y comienzo de la huella."""
        fecha = str(self.ficha.get("entrenado_utc", ""))[:10] or "sin-fecha"
        return f"{self.ficha.get('familia', 'modelo')}-{fecha}-{self.sha256[:8]}"

    def predecir(self, estudiantes: Sequence[Estudiante]) -> List[Prediccion]:
        """Probabilidad y alerta de cada estudiante, en el orden recibido.

        Todos los estudiantes se evalúan en una sola llamada al modelo: el
        costo fijo de la llamada se paga una vez, sin importar cuántos sean.
        """
        tabla, advertencias = entrada.preparar(estudiantes)
        probabilidades = self.modelo.predict_proba(tabla[self.columnas])[:, 1]
        if self.municipios is not None:
            for posicion, codigo in enumerate(tabla[COLUMNA_MUNICIPIO]):
                if codigo not in self.municipios:
                    advertencias[posicion].append(ADVERTENCIA_MUNICIPIO)
        return [
            Prediccion(
                id=estudiante.id,
                probabilidad=round(float(probabilidad), 4),
                alerta=bool(probabilidad >= self.umbral),
                advertencias=notas,
            )
            for estudiante, probabilidad, notas in zip(estudiantes, probabilidades, advertencias)
        ]
