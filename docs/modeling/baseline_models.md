# Reporte del Modelo Baseline

Este documento contiene los resultados del modelo baseline del proyecto *Alerta temprana de bajo desempeño en la prueba Saber 11* y la comparación de todos los modelos entrenados contra él y contra dos modelos de referencia básicos.

Todo se reproduce con `python scripts/training/main.py` y `python scripts/evaluation/main.py`. Las tablas completas están en [`docs/modeling/tablas`](tablas) y la ejecución comentada en [`scripts/training/modelamiento.ipynb`](../../scripts/training/modelamiento.ipynb).

## Descripción del modelo

Se establecieron tres niveles de referencia, del más simple al primero que aprende de los datos:

| Nivel | Modelo | Qué representa |
| --- | --- | --- |
| Referencia básica | **Ingenuo**: asigna a todos los estudiantes la tasa base | Repartir el apoyo al azar. Es el piso absoluto |
| Referencia básica | **Regla por estrato**: marca en riesgo a los estudiantes de estrato 1 o sin estrato | La práctica simple que el marco de proyecto se propuso superar. No aprende nada de los datos |
| **Línea base** | **Regresión logística** con todas las variables en *one-hot* | El primer modelo entrenado. Es el baseline de este reporte |

**El modelo baseline** es una regresión logística con regularización L2 (`C = 1`) entrenada sobre la representación más simple posible de los datos: cada variable categórica se convierte en una columna por categoría y las numéricas se estandarizan. No incorpora conocimiento del problema: trata el estrato y la educación de los padres como categorías sin orden y no usa el municipio.

Se eligió como baseline por tres razones. Es rápido (ajusta en menos de dos segundos por partición). Es interpretable: cada coeficiente dice cuánto sube o baja el riesgo con una categoría. Y es un rival exigente: si un modelo más complejo no lo supera, la complejidad no se justifica.

Código: `saber11.models.catalogo.logistica_base` y `saber11.models.referencia`.

**Esquema de evaluación.** Validación cruzada de 5 particiones sobre el conjunto de entrenamiento (42.667 estudiantes), agrupada por colegio: los 7.326 colegios se reparten de modo que cada uno queda completo en una sola partición. Así el modelo se evalúa siempre con colegios que no vio, que es como se usaría. La partición de prueba (10.713 estudiantes de otros 1.833 colegios) se reservó para la evaluación final.

## Variables de entrada

El baseline usa 26 variables de la tabla procesada, todas conocidas al momento de la inscripción al examen. En *one-hot* producen 137 columnas.

| Bloque | Variables |
| --- | --- |
| Estudiante (7) | `estu_genero`, `estu_tipodocumento`, `estu_nacionalidad`, `estu_privado_libertad`, `estu_reside_mcpio_colegio`, `edad`, `edad_imputada` |
| Hogar (10) | `fami_estratovivienda`, `fami_educacionmadre`, `fami_educacionpadre`, `fami_personashogar`, `fami_cuartoshogar`, `fami_tieneinternet`, `fami_tienecomputador`, `fami_tienelavadora`, `fami_tieneautomovil`, `fami_num_bienes` |
| Colegio (9) | `cole_naturaleza`, `cole_area_ubicacion`, `cole_calendario`, `cole_caracter`, `cole_genero`, `cole_jornada`, `cole_bilingue`, `cole_sede_principal`, `cole_depto_ubicacion` |

No se usan los puntajes del examen ni el nivel de inglés, que se conocen al mismo tiempo que el objetivo. La descripción de cada variable está en el [diccionario de datos](../data/data_dictionary.md).

## Variable objetivo

`bajo_desempeno`: vale 1 cuando el puntaje global del estudiante es inferior a 210 puntos, el percentil 25 nacional del periodo 2022-4, y 0 en caso contrario. El 25,08 % de los estudiantes de entrenamiento y el 24,72 % de los de prueba son casos positivos.

## Evaluación del modelo

### Métricas de evaluación

El modelo se usaría para ordenar a los estudiantes por riesgo y ofrecer apoyo a los primeros de la lista. Las métricas responden a ese uso:

| Métrica | Qué mide | Por qué se usa |
| --- | --- | --- |
| **ROC-AUC** | Probabilidad de que el modelo dé más riesgo a un estudiante con bajo desempeño que a uno sin él | Mide la calidad del ordenamiento sin depender de un umbral. Es la métrica con que se comparan y eligen los modelos. Meta del proyecto: al menos 0,75 |
| **PR-AUC** | Precisión promedio a lo largo de todos los niveles de *recall* | Con 25 % de positivos, es más sensible que el ROC-AUC a lo que ocurre entre los estudiantes de mayor riesgo. Un modelo al azar obtiene 0,25 |
| **Brier** | Error cuadrático medio de la probabilidad | Mide si las probabilidades son creíbles. Asignar a todos la tasa base da 0,188; menos es mejor |
| ***Recall*** | Proporción de estudiantes con bajo desempeño que el modelo marca | Es la cobertura del programa. Meta: al menos 0,70 |
| **Precisión** | Proporción de estudiantes marcados que sí tienen bajo desempeño | Es la eficiencia de la focalización. Meta: al menos 0,40 |
| **F1** | Media armónica de precisión y *recall* | Resume ambas en un solo número |

La exactitud global no se usa: marcar a todos como "sin riesgo" acertaría el 75 % de las veces sin servir para nada.

Para que la precisión sea comparable entre modelos, se mide en el punto de la curva donde el *recall* llega a 0,70, que es la cobertura exigida. La regla por estrato no produce una probabilidad graduable, así que se evalúa tal cual, con el *recall* que le resulte.

### Resultados de evaluación

**Validación cruzada sobre entrenamiento** (media de 5 particiones; entre paréntesis, desviación estándar):

| Modelo | ROC-AUC | PR-AUC | Brier | *Recall* | Precisión | F1 |
| --- | --- | --- | --- | --- | --- | --- |
| Ingenuo (tasa base) | 0,500 (0,000) | 0,251 | 0,188 | 1,000 | 0,251 | 0,401 |
| Regla: estrato 1 o sin estrato | 0,548 (0,004) | 0,273 | 0,369 | 0,383 | 0,310 | 0,342 |
| **Línea base: logística one-hot** | **0,774 (0,007)** | **0,551** | **0,152** | **0,700** | **0,444 (0,014)** | **0,543** |

**Partición de prueba** (colegios no vistos). El umbral del baseline se fijó con sus predicciones fuera de muestra de entrenamiento, igual que el del modelo final:

| Modelo | ROC-AUC | PR-AUC | Brier | *Recall* | Precisión | F1 | Estudiantes marcados |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Ingenuo (tasa base) | 0,500 | 0,247 | 0,186 | 1,000 | 0,247 | 0,396 | 100,0 % |
| Regla: estrato 1 o sin estrato | 0,554 | 0,273 | 0,362 | 0,388 | 0,313 | 0,347 | 30,6 % |
| **Línea base: logística one-hot** | **0,771** | **0,537** | **0,152** | **0,705** | **0,432** | **0,536** | **40,3 %** |

Los resultados en prueba coinciden con los de validación (0,771 frente a 0,774 de ROC-AUC), lo que indica que la validación agrupada por colegio estima bien el rendimiento en colegios nuevos.

## Comparación de los modelos entrenados con el baseline

Sobre el baseline se trabajó en tres frentes: la representación de los datos, la selección de variables y la familia de modelos. Todas las cifras de esta sección son de validación cruzada, salvo la tabla final de prueba.

### 1. Representación de los datos (extracción de características)

Cada representación se probó con dos familias de modelos, porque una transformación puede ayudar a un modelo lineal y ser indiferente para uno de árboles.

| Representación | Columnas | Logística (ROC-AUC) | *Gradient boosting* (ROC-AUC) |
| --- | --- | --- | --- |
| *One-hot* **(baseline)** | 137 | **0,7739** | 0,7837 |
| Ordinal y derivadas, sin geografía | 75 | 0,7520 | 0,7705 |
| Ordinal y derivadas, departamento en *one-hot* | 108 | 0,7720 | 0,7852 |
| Ordinal y derivadas, tasa objetivo de departamento y municipio | 77 | 0,7755 | **0,7891** |
| Componentes principales del hogar (5), tasa objetivo | 52 | 0,7660 | 0,7760 |
| Componentes principales del hogar (10), tasa objetivo | 57 | 0,7674 | 0,7777 |

- La **codificación por tasa objetivo** del municipio es lo que más aporta: permite usar una variable de 1.104 categorías que en *one-hot* sería inmanejable. Sin geografía el modelo pierde cerca de 0,02.
- La **codificación ordinal** no mejora a la regresión logística frente al *one-hot* (0,7720 frente a 0,7739): impone una relación lineal con el nivel educativo que el *one-hot* no necesita suponer. Su ventaja es la compacidad: junto con la tasa objetivo, deja 77 columnas en lugar de 137.
- Los **componentes principales** se descartan: resumir el hogar en 5 o 10 índices pierde cerca de 0,01 de ROC-AUC en ambos modelos. Diez componentes apenas retienen el 64 % de la variabilidad de las respuestas.

### 2. Selección de variables

Con cuatro técnicas (información mutua, regularización L1, importancia por permutación y ablación) se identificaron 9 variables prescindibles. El modelo con las 18 restantes rinde igual que con las 27:

| Variables usadas | ROC-AUC (*gradient boosting*) |
| --- | --- |
| Las 3 más importantes (municipio, edad, jornada) | 0,7454 |
| 8 | 0,7757 |
| 12 | 0,7850 |
| **18 (las seleccionadas)** | **0,7881** |
| 27 (todas) | 0,7891 |

Con solo 8 variables un *gradient boosting* ya iguala al baseline, que usa 26. El detalle de las cuatro técnicas está en el [reporte del modelo final](model_report.md).

### 3. Familias de modelos

Cuatro familias con la representación con ingeniería y las 18 variables seleccionadas, antes y después de ajustar hiperparámetros:

| Modelo | ROC-AUC por defecto | ROC-AUC ajustado | PR-AUC | Brier | Precisión con *recall* 0,70 | Diferencia de ROC-AUC con el baseline |
| --- | --- | --- | --- | --- | --- | --- |
| Ingenuo (tasa base) | 0,5000 | | 0,251 | 0,188 | 0,251 | -0,274 |
| Regla: estrato 1 o sin estrato | 0,5484 | | 0,273 | 0,369 | 0,310 (con *recall* 0,38) | -0,226 |
| Árbol de decisión | 0,7515 | 0,7574 (0,006) | 0,509 | 0,158 | 0,415 | -0,017 |
| **Línea base: logística one-hot** | **0,7739** | | **0,551** | **0,152** | **0,444** | **referencia** |
| Regresión logística con ingeniería | 0,7744 | 0,7747 (0,009) | 0,545 | 0,152 | 0,443 | +0,001 |
| Bosque aleatorio | 0,7836 | 0,7856 (0,008) | 0,563 | 0,150 | 0,459 | +0,012 |
| ***Gradient boosting*** | 0,7881 | **0,7917 (0,007)** | **0,577** | **0,147** | **0,470** | **+0,018** |

![Comparación de los modelos en validación cruzada](figuras/01_comparacion_modelos.png)

Hiperparámetros elegidos: logística `C = 0,03`; árbol con profundidad 8 y mínimo 50 estudiantes por hoja; bosque de 300 árboles con mínimo 5 por hoja; *gradient boosting* con 506 árboles, tasa de aprendizaje 0,043, 15 hojas por árbol y mínimo 200 estudiantes por hoja.

También se probó compensar el desbalance con **pesos de clase balanceados**. No cambia el ordenamiento (ROC-AUC de 0,7879 frente a 0,7881 en *gradient boosting*) y deteriora la calibración (Brier de 0,184 frente a 0,148), así que no se usan: el desbalance se maneja con el umbral de decisión.

### 4. Comparación en la partición de prueba

| Modelo | ROC-AUC | PR-AUC | Brier | *Recall* | Precisión | Estudiantes marcados | Precisión a igual *recall* (0,70) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Regla: estrato 1 o sin estrato | 0,554 | 0,273 | 0,362 | 0,388 | 0,313 | 30,6 % | No aplica |
| **Línea base: logística one-hot** | **0,771** | **0,537** | **0,152** | **0,705** | **0,432** | **40,3 %** | **0,435** |
| Modelo final: *gradient boosting* | 0,788 | 0,565 | 0,147 | 0,690 | 0,460 | 37,1 % | 0,455 |

![Curvas ROC y de precisión y recall en prueba](figuras/04_curvas_roc_y_pr.png)

Llevado a un grupo de 1.000 estudiantes, de los cuales 247 tendrán bajo desempeño:

| Esquema | Estudiantes marcados | Aciertos entre los marcados | Estudiantes en riesgo que quedan sin marcar |
| --- | --- | --- | --- |
| Regla por estrato | 306 | 96 | 151 |
| Línea base | 403 | 174 | 73 |
| Modelo final | 371 | 171 | 77 |

El baseline y el modelo final alcanzan prácticamente a los mismos estudiantes en riesgo, pero el modelo final lo hace marcando 32 estudiantes menos por cada 1.000. A igual cobertura (*recall* de 0,70), la precisión pasa de 0,435 a 0,455.

## Análisis de los resultados

**Fortalezas del baseline**

- **Supera con claridad a la práctica simple.** Frente a la regla por estrato, casi duplica la cobertura (0,70 frente a 0,39 de *recall*) y aun así acierta más entre los marcados (0,43 frente a 0,31 de precisión). El ROC-AUC pasa de 0,55 a 0,77.
- **Cumple por sí solo los criterios de éxito del proyecto:** ROC-AUC de 0,771 (meta 0,75), *recall* de 0,705 (meta 0,70) y precisión de 0,432 (meta 0,40) en prueba.
- **Es estable.** La desviación entre particiones es de 0,007 y el resultado en prueba coincide con el de validación.
- **Está bien calibrado** (Brier de 0,152 frente a 0,188 del ingenuo), es interpretable y entrena en segundos.

**Debilidades del baseline**

- **No capta interacciones.** Suma el efecto de cada variable, pero el análisis exploratorio mostró que la desventaja rural solo existe en colegios oficiales. Los modelos de árboles sí lo captan, y de ahí sale parte de su ventaja.
- **No aprovecha el municipio.** En *one-hot* sus 1.104 categorías no caben; solo usa el departamento. El municipio resultó ser la variable más importante del modelo final.
- **Usa más variables de las necesarias.** Trabaja con 26 variables y 137 columnas; un tercio de esas variables no aporta nada.
- **Su precisión es limitada.** De cada 100 estudiantes que marca, 57 no tendrán bajo desempeño.

**¿Cuánto se le gana?** La mejora del mejor modelo sobre el baseline es real pero moderada: +0,018 de ROC-AUC en validación (2,5 veces la desviación entre particiones) y +0,017 en prueba, con 2 puntos más de precisión a igual cobertura. La mejora sobre la regla por estrato, en cambio, es enorme, y la mayor parte la aporta ya el baseline. El salto grande está en pasar de una regla a un modelo, no en pasar de un modelo lineal a uno de ensamble.

## Conclusiones

1. **Un modelo estadístico simple cambia de forma sustancial la focalización.** La regresión logística de línea base cubre al 70 % de los estudiantes en riesgo, frente al 39 % de la regla por estrato, y con mejor precisión.
2. **El baseline es un rival exigente.** Solo los ensambles lo superan: el árbol de decisión queda por debajo y la regresión logística con ingeniería de características lo iguala.
3. **El *gradient boosting* es el mejor modelo** en todas las métricas, y se elige como modelo final. Su ventaja sobre el baseline es moderada: 0,018 de ROC-AUC y 2 puntos de precisión.
4. **La ganancia viene de tres fuentes:** usar el municipio mediante codificación por tasa objetivo, captar interacciones con árboles y ajustar hiperparámetros.
5. **El baseline sigue siendo una alternativa válida** si se prioriza la interpretabilidad: cumple las metas del proyecto y pierde poco rendimiento.

**Áreas de mejora identificadas**

- Incorporar el historial del colegio en años anteriores. Hoy no es posible porque se usa un solo periodo y el modelo se evalúa con colegios no vistos, pero es la información que más podría aportar.
- Subir la precisión, que es la métrica más débil de todos los modelos: ronda 0,45.
- Revisar el comportamiento por subgrupos, que el reporte del modelo final analiza.

## Referencias

- Instituto Colombiano para la Evaluación de la Educación (ICFES). *Resultados únicos Saber 11*. Portal de Datos Abiertos de Colombia. <https://www.datos.gov.co/d/kgxf-xxbe>
- Pedregosa, F. et al. (2011). Scikit-learn: Machine Learning in Python. *Journal of Machine Learning Research*, 12, 2825-2830. Documentación de `LogisticRegression`, `StratifiedGroupKFold` y `TargetEncoder`: <https://scikit-learn.org/stable/>
- Hosmer, D. W., Lemeshow, S. y Sturdivant, R. X. (2013). *Applied Logistic Regression* (3.ª ed.). Wiley.
- Saito, T. y Rehmsmeier, M. (2015). The Precision-Recall Plot Is More Informative than the ROC Plot When Evaluating Binary Classifiers on Imbalanced Datasets. *PLOS ONE*, 10(3), e0118432.
- Micci-Barreca, D. (2001). A Preprocessing Scheme for High-Cardinality Categorical Attributes in Classification and Prediction Problems. *ACM SIGKDD Explorations*, 3(1), 27-32.
- Documentos del proyecto: [marco de proyecto](../business_understanding/project_charter.md), [reporte de datos](../data/data_summary.md) y [reporte del modelo final](model_report.md).
