"""Prueba de humo: comprueba que un servicio ya desplegado responde bien.

Se ejecuta después de cada despliegue, contra la dirección real del servicio.
Solo usa la biblioteca estándar, así que corre en cualquier equipo con Python.

Comprueba que:

1. el servicio está listo y dice qué modelo sirve;
2. la predicción del estudiante de ejemplo es la esperada para ese modelo;
3. una solicitud por lotes devuelve un resultado por estudiante, en orden;
4. un valor mal escrito se rechaza (422) y, si hay clave, sin ella no se predice (401).

Uso::

    python scripts/deployment/prueba_de_humo.py --url http://127.0.0.1:8000
    python scripts/deployment/prueba_de_humo.py --url https://<servicio> --clave <clave>

Termina con código 0 si todo pasa y 1 si algo falla.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Optional, Tuple

RAIZ = Path(__file__).resolve().parents[2]
EJEMPLO = RAIZ / "docs" / "deployment" / "ejemplos" / "estudiante.json"

#: Probabilidad del estudiante de ejemplo con cada versión publicada del modelo.
#: Al publicar un modelo nuevo se agrega aquí su valor.
PROBABILIDAD_ESPERADA = {"boosting-2026-12-11-447dff1e": 0.2526}


def pedir(url: str, cuerpo: Optional[dict] = None, clave: Optional[str] = None) -> Tuple[int, dict]:
    """Hace una solicitud y devuelve el código de estado y el cuerpo JSON."""
    encabezados = {"Content-Type": "application/json"} if cuerpo is not None else {}
    if clave:
        encabezados["X-API-Key"] = clave
    datos = json.dumps(cuerpo).encode("utf-8") if cuerpo is not None else None
    solicitud = urllib.request.Request(url, data=datos, headers=encabezados)
    try:
        with urllib.request.urlopen(solicitud, timeout=60) as respuesta:
            return respuesta.status, json.loads(respuesta.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read() or b"{}")


def main() -> int:
    analizador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analizador.add_argument("--url", default="http://127.0.0.1:8000", help="Dirección base del servicio.")
    analizador.add_argument("--clave", default=os.environ.get("SABER11_CLAVE_API"), help="Clave del servicio, si la exige.")
    argumentos = analizador.parse_args()
    base = argumentos.url.rstrip("/")
    estudiante = json.loads(EJEMPLO.read_text(encoding="utf-8"))
    fallas = []

    def comprobar(descripcion: str, condicion: bool, detalle: object = "") -> None:
        print(f"[{'ok' if condicion else 'FALLA'}] {descripcion}" + (f" ({detalle})" if detalle != "" else ""))
        if not condicion:
            fallas.append(descripcion)

    estado, listo = pedir(f"{base}/listo")
    comprobar("el servicio está listo", estado == 200, listo.get("modelo", estado))
    if estado != 200:
        return 1
    modelo = listo["modelo"]

    estado, ficha = pedir(f"{base}/modelo")
    comprobar("la ficha del modelo responde", estado == 200 and ficha.get("version") == modelo, f"umbral {ficha.get('umbral')}")

    estado, prediccion = pedir(f"{base}/predicciones", estudiante, argumentos.clave)
    comprobar("predicción individual", estado == 200 and 0 <= prediccion.get("probabilidad", -1) <= 1, prediccion.get("probabilidad", estado))
    if modelo in PROBABILIDAD_ESPERADA:
        comprobar("la probabilidad del ejemplo es la esperada", prediccion.get("probabilidad") == PROBABILIDAD_ESPERADA[modelo], PROBABILIDAD_ESPERADA[modelo])
    else:
        print(f"[aviso] no hay valor de referencia para el modelo {modelo}: agréguelo a PROBABILIDAD_ESPERADA")

    lote = [{**estudiante, "id": f"h{i}", "edad": 15 + i} for i in range(5)]
    estado, respuesta = pedir(f"{base}/predicciones/lote", {"estudiantes": lote}, argumentos.clave)
    en_orden = estado == 200 and [p["id"] for p in respuesta["predicciones"]] == [e["id"] for e in lote]
    comprobar("predicción por lotes, en el orden enviado", en_orden, respuesta.get("resumen", estado))

    estado, _ = pedir(f"{base}/predicciones", {**estudiante, "cole_jornada": "MADRUGADA"}, argumentos.clave)
    comprobar("un valor desconocido se rechaza", estado == 422, estado)

    if argumentos.clave:
        estado, _ = pedir(f"{base}/predicciones", estudiante)
        comprobar("sin clave no se puede predecir", estado == 401, estado)
    else:
        print("[aviso] se probó sin clave: el servicio no debería quedar abierto fuera de un equipo local")

    print("Prueba de humo superada." if not fallas else f"Prueba de humo con {len(fallas)} falla(s).")
    return 0 if not fallas else 1


if __name__ == "__main__":
    sys.exit(main())
