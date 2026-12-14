"""Configuración del servicio.

Todo lo que cambia entre entornos (dónde está el modelo, si se exige una
clave, cuántos estudiantes admite una solicitud) se lee de variables de
entorno con el prefijo ``SABER11_``. Así la misma imagen sirve en un equipo
local, en un servidor propio o en la nube sin tocar el código.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Optional, Tuple

PREFIJO = "SABER11_"


@dataclass(frozen=True)
class Configuracion:
    """Parámetros de ejecución del servicio.

    Attributes
    ----------
    directorio_modelo:
        Carpeta con ``modelo_final.joblib`` y ``modelo_final.json``.
    clave_api:
        Si se define, las rutas de predicción exigen el encabezado
        ``X-API-Key`` con este valor. Sin definir, el servicio queda abierto:
        solo es aceptable en un equipo local o detrás de una red privada.
    sha256_modelo:
        Huella esperada del archivo del modelo. Si se define y no coincide,
        el servicio no arranca.
    maximo_por_lote:
        Número máximo de estudiantes en una solicitud por lotes.
    agrupar_hasta:
        Cuántas solicitudes individuales simultáneas se evalúan, como mucho,
        en una sola llamada al modelo. Con 1 no se agrupan.
    espera_de_agrupacion_ms:
        Milisegundos que el servicio aguarda a que lleguen más solicitudes
        antes de llamar al modelo. Con 0 no espera.
    origenes_cors:
        Orígenes web autorizados a llamar al servicio desde un navegador.
    nivel_de_registro:
        Nivel de los mensajes de registro (``INFO``, ``WARNING``...).
    """

    directorio_modelo: Path = Path("models")
    clave_api: Optional[str] = None
    sha256_modelo: Optional[str] = None
    maximo_por_lote: int = 5000
    agrupar_hasta: int = 256
    espera_de_agrupacion_ms: float = 0.0
    origenes_cors: Tuple[str, ...] = ()
    nivel_de_registro: str = "INFO"

    @classmethod
    def desde_entorno(cls, entorno: Optional[Mapping[str, str]] = None) -> "Configuracion":
        """Construye la configuración a partir de las variables de entorno."""
        entorno = os.environ if entorno is None else entorno

        def leer(nombre: str) -> Optional[str]:
            valor = entorno.get(PREFIJO + nombre, "").strip()
            return valor or None

        def entero_positivo(nombre: str, por_defecto: int) -> int:
            valor = int(leer(nombre) or por_defecto)
            if valor < 1:
                raise ValueError(f"{PREFIJO}{nombre} debe ser un entero positivo.")
            return valor

        huella = leer("SHA256_MODELO")
        return cls(
            directorio_modelo=Path(leer("DIRECTORIO_MODELO") or cls.directorio_modelo),
            clave_api=leer("CLAVE_API"),
            sha256_modelo=huella.lower() if huella else None,
            maximo_por_lote=entero_positivo("MAXIMO_POR_LOTE", cls.maximo_por_lote),
            agrupar_hasta=entero_positivo("AGRUPAR_HASTA", cls.agrupar_hasta),
            espera_de_agrupacion_ms=max(0.0, float(leer("ESPERA_DE_AGRUPACION_MS") or cls.espera_de_agrupacion_ms)),
            origenes_cors=tuple(o.strip() for o in (leer("ORIGENES_CORS") or "").split(",") if o.strip()),
            nivel_de_registro=(leer("NIVEL_DE_REGISTRO") or cls.nivel_de_registro).upper(),
        )
