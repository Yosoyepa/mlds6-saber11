# Datos

Esta carpeta no se versiona en Git. Su contenido se genera con los scripts del proyecto:

```bash
python scripts/data_acquisition/main.py   # data/raw
python scripts/preprocessing/main.py      # data/processed
```

| Ruta | Contenido |
| --- | --- |
| `raw/saber11_20224_d7.csv` | Datos crudos del recorte del proyecto, tal como los entrega la API de datos.gov.co |
| `raw/saber11_20224_d7.meta.json` | Consulta, fecha de descarga y huella SHA-256 del archivo anterior |
| `processed/saber11_20224_d7_procesado.csv` | Tabla procesada: una fila por estudiante, 33 columnas, sin valores faltantes |
| `processed/saber11_20224_d7_procesado.meta.json` | Informe del preprocesamiento y huella SHA-256 del archivo anterior |

La fuente, los formatos y el proceso están descritos en [`docs/data/data_definition.md`](../docs/data/data_definition.md).
