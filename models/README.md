# Modelos

Esta carpeta no se versiona en Git. Su contenido se genera con el script de modelamiento:

```bash
python scripts/training/main.py
```

| Archivo | Contenido |
| --- | --- |
| `modelo_final.joblib` | *Pipeline* de scikit-learn entrenado (selección de variables, extracción de características y modelo) y su umbral de operación |
| `modelo_final.json` | Ficha del modelo: hiperparámetros, variables, umbral, métricas de validación y versión de scikit-learn |

Para cargarlo:

```python
from saber11.training.final import cargar_modelo

final = cargar_modelo("models")
probabilidad = final.probabilidad(estudiantes)   # probabilidad de bajo desempeño
alerta = final.alerta(estudiantes)               # 1 si supera el umbral de operación
```

La descripción del modelo y su evaluación están en [`docs/modeling/model_report.md`](../docs/modeling/model_report.md).
