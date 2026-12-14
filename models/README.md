# Modelos

Esta carpeta contiene el modelo final, que es el que sirve el despliegue. Se versiona en Git (ocupa 0,5 MB) para que la imagen de Docker se pueda construir desde un clon limpio, sin reentrenar. Lo genera el script de modelamiento:

```bash
python scripts/training/main.py
```

| Archivo | Contenido |
| --- | --- |
| `modelo_final.joblib` | *Pipeline* de scikit-learn entrenado (selección de variables, extracción de características y modelo) y su umbral de operación |
| `modelo_final.json` | Ficha del modelo: hiperparámetros, variables, umbral, métricas de validación y versión de scikit-learn |

Modelo publicado:

| Versión | SHA-256 de `modelo_final.joblib` |
| --- | --- |
| `boosting-2026-12-11-447dff1e` | `447dff1eec488c1d34ba89e80740849877866c7916af676ce9bd2412dd7821c9` |

Un archivo `joblib` ejecuta código al abrirse, así que solo debe abrirse el que está en este repositorio. El servicio puede comprobar la huella al arrancar (variable `SABER11_SHA256_MODELO`) y la informa en `GET /modelo`. `dvc.lock` registra además con qué datos y qué código se obtuvo.

Para cargarlo en un análisis:

```python
from saber11.training.final import cargar_modelo

final = cargar_modelo("models")
probabilidad = final.probabilidad(estudiantes)   # probabilidad de bajo desempeño
alerta = final.alerta(estudiantes)               # 1 si supera el umbral de operación
```

Para servirlo, ver [`docs/deployment/deploymentdoc.md`](../docs/deployment/deploymentdoc.md). La descripción del modelo y su evaluación están en [`docs/modeling/model_report.md`](../docs/modeling/model_report.md).
