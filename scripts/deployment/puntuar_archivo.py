"""Evalúa un archivo CSV de estudiantes con el servicio.

Es el uso previsto para una secretaría de educación: tomar el listado de
estudiantes inscritos, enviarlo al servicio por lotes y recibir el mismo
listado con la probabilidad de bajo desempeño y la alerta de cada uno.

El archivo de entrada usa los nombres de columna de los archivos del ICFES
(ver ``docs/deployment/ejemplos/estudiantes.csv``). Una celda vacía equivale a
una pregunta sin responder. Las columnas que el servicio no conoce se copian
al archivo de salida sin enviarlas: sirven para conservar el identificador
propio de la secretaría sin que salga de su equipo.

Solo usa la biblioteca estándar.

Uso::

    python scripts/deployment/puntuar_archivo.py docs/deployment/ejemplos/estudiantes.csv salida.csv
    python scripts/deployment/puntuar_archivo.py entrada.csv salida.csv --url https://<servicio> --clave <clave>
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional


def pedir(url: str, cuerpo: Optional[dict] = None, clave: Optional[str] = None) -> dict:
    encabezados = {"Content-Type": "application/json"} if cuerpo is not None else {}
    if clave:
        encabezados["X-API-Key"] = clave
    datos = json.dumps(cuerpo).encode("utf-8") if cuerpo is not None else None
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=datos, headers=encabezados), timeout=300) as respuesta:
            return json.loads(respuesta.read())
    except urllib.error.HTTPError as error:
        raise SystemExit(f"El servicio respondió {error.code}: {error.read().decode('utf-8', 'replace')[:800]}") from None


def main() -> None:
    analizador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analizador.add_argument("entrada", type=Path, help="CSV con un estudiante por fila.")
    analizador.add_argument("salida", type=Path, help="CSV de resultados.")
    analizador.add_argument("--url", default="http://127.0.0.1:8000", help="Dirección base del servicio.")
    analizador.add_argument("--clave", default=os.environ.get("SABER11_CLAVE_API"), help="Clave del servicio, si la exige.")
    analizador.add_argument("--lote", type=int, default=1000, help="Estudiantes por solicitud.")
    argumentos = analizador.parse_args()
    base = argumentos.url.rstrip("/")

    campos = {variable["nombre"] for variable in pedir(f"{base}/modelo")["variables"]} - {"id"}
    with open(argumentos.entrada, newline="", encoding="utf-8-sig") as archivo:
        filas: List[Dict[str, str]] = list(csv.DictReader(archivo))
    if not filas:
        raise SystemExit("El archivo de entrada no tiene filas.")
    faltan = sorted(campos - set(filas[0]))
    if faltan:
        print(f"Aviso: el archivo no trae las columnas {faltan}; se tratarán como sin información.", file=sys.stderr)

    resultados: List[dict] = []
    for inicio in range(0, len(filas), argumentos.lote):
        # Solo viajan las columnas del modelo; el número de fila hace de identificador.
        estudiantes = [
            {"id": str(inicio + posicion), **{campo: fila[campo] for campo in campos if fila.get(campo, "").strip()}}
            for posicion, fila in enumerate(filas[inicio : inicio + argumentos.lote])
        ]
        respuesta = pedir(f"{base}/predicciones/lote", {"estudiantes": estudiantes}, argumentos.clave)
        resultados.extend(respuesta["predicciones"])
        print(f"{len(resultados):>7} de {len(filas)} estudiantes evaluados", file=sys.stderr)

    with open(argumentos.salida, "w", newline="", encoding="utf-8-sig") as archivo:
        columnas = [*filas[0], "probabilidad", "alerta", "advertencias"]
        escritor = csv.DictWriter(archivo, fieldnames=columnas)
        escritor.writeheader()
        for fila, prediccion in zip(filas, resultados):
            escritor.writerow(
                {
                    **fila,
                    "probabilidad": prediccion["probabilidad"],
                    "alerta": "Si" if prediccion["alerta"] else "No",
                    "advertencias": "; ".join(prediccion["advertencias"]),
                }
            )
    alertas = sum(prediccion["alerta"] for prediccion in resultados)
    print(f"{len(resultados)} estudiantes, {alertas} alertas ({alertas / len(resultados):.1%}). Modelo {respuesta['modelo']}, umbral {respuesta['umbral']:.4f}.")
    print(f"Resultados en {argumentos.salida}")


if __name__ == "__main__":
    main()
