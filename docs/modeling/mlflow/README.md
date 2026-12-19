# Registro de experimentos y versiones del modelo en MLflow

El experimento `saber11-bajo-desempeno` reúne en MLflow todas las mediciones del proyecto, y el modelo final queda en el registro de modelos de MLflow. La base de MLflow (`mlflow.db` y `mlruns/`) es local y no se sube a Git, igual que los datos. Lo que sí se versiona es esta carpeta: el resumen exportado y las capturas de la interfaz.

## Qué contiene

| Archivo | Contenido |
| --- | --- |
| `ejecuciones.csv` | Las 24 ejecuciones del experimento, con sus etiquetas de trazabilidad y métricas principales |
| `versiones_del_modelo.csv` | Las versiones del modelo registrado, con su alias, la ejecución de origen y la huella SHA-256 |
| `01_ejecuciones.png` | La lista de ejecuciones en la interfaz de MLflow |
| `02_modelo_final.png` | La ejecución del modelo final: métricas, parámetros, etiquetas y versión registrada |
| `03_registro_de_modelos.png` | La versión 1 de `saber11-bajo-desempeno`, con el alias `produccion` |

## Las ejecuciones

| Fase de TDSP (`tdsp_stage`) | Etapa (`etapa`) | Ejecuciones | Fuente |
| --- | --- | --- | --- |
| modeling | `linea_base` | 3 | `docs/modeling/tablas/01_linea_base.csv` |
| modeling | `modelos` | 7 | `docs/modeling/tablas/04_comparacion_modelos.csv` |
| modeling | `modelos_ajustados` | 7 | `docs/modeling/tablas/06_modelos_ajustados.csv` y `05_mejores_parametros.json` |
| modeling | `final` | 1 | `models/modelo_final.joblib` y `models/modelo_final.json` |
| evaluation | `evaluacion` | 1 | `docs/modeling/tablas/07_resumen_prueba.json` |
| acceptance | `aceptacion` | 5 | `docs/acceptance/tablas/01_metricas_por_muestra.csv` |

## Etiquetas de trazabilidad

Cada ejecución lleva estas etiquetas, que permiten saber con qué código y qué datos se obtuvo:

| Etiqueta | Qué indica | Valor en este registro |
| --- | --- | --- |
| `git_commit` | El commit del código | `ffe7c72` |
| `git_dirty` | Si había cambios sin guardar en el commit | `False` |
| `data_version` | La huella MD5 de los datos procesados que registra `dvc.lock` | `5419196c` |
| `tdsp_stage` | La fase de TDSP | `modeling`, `evaluation` o `acceptance` |
| `origen` | Cómo se registró la ejecución | `resultados_versionados` |
| `model_sha256` | La huella del archivo del modelo, solo en la ejecución final | `447dff1e…` |

## El modelo registrado

La versión 1 de `saber11-bajo-desempeno` tiene el alias `produccion` y lleva la huella SHA-256 `447dff1e…` del archivo `models/modelo_final.joblib`. Es la misma huella que el servicio comprueba al arrancar (`SABER11_SHA256_MODELO` en `render.yaml`) y la que aparece en la versión que devuelve la API (`boosting-2026-12-11-447dff1e`). Así, la versión registrada en MLflow, el archivo de Git y el modelo desplegado se pueden comprobar entre sí.

El registro guarda una copia del modelo en formato de MLflow (scikit-learn con skops). El servicio sigue cargando el archivo `joblib` del repositorio.

## Cómo se obtuvo y cómo repetirlo

El registro se hizo con `scripts/training/registrar_en_mlflow.py`. El script **no reentrena**: toma los resultados que ya están versionados en `docs/` y el modelo de `models/`. Por eso las ejecuciones llevan `origen=resultados_versionados`, y por eso el modelo registrado es exactamente el que está desplegado. Al reentrenar con `python scripts/training/main.py --mlflow`, las ejecuciones llevan las mismas etiquetas y el nuevo modelo queda como la versión siguiente.

```bash
pip install -e ".[experimentos]"
python scripts/training/registrar_en_mlflow.py     # registra y exporta esta carpeta
mlflow ui --backend-store-uri sqlite:///mlflow.db  # http://127.0.0.1:5000
```
