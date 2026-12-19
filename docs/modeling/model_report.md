# Reporte del Modelo Final

Proyecto *Alerta temprana de bajo desempeño en la prueba Saber 11*. Este reporte describe el modelo seleccionado y sus resultados de evaluación. La comparación con el modelo de línea base está en el [reporte del modelo baseline](baseline_models.md).

## Resumen Ejecutivo

El modelo final es un ***gradient boosting* de árboles** que estima, con 18 variables conocidas al momento de la inscripción, la probabilidad de que un estudiante obtenga un puntaje global bajo en Saber 11 (inferior a 210 puntos, el percentil 25 nacional).

Se evaluó una sola vez sobre **10.713 estudiantes de 1.833 colegios que no participaron en ninguna decisión de modelamiento**:

| Métrica | Resultado en prueba | Intervalo de confianza del 95 % | Meta del proyecto |
| --- | --- | --- | --- |
| ROC-AUC | **0,788** | 0,774 a 0,800 | ≥ 0,75 |
| *Recall* | **0,690** | 0,664 a 0,715 | ≥ 0,70 |
| Precisión | **0,460** | 0,443 a 0,479 | ≥ 0,40 |
| PR-AUC | 0,565 | 0,541 a 0,589 | Sin meta (al azar: 0,247) |
| F1 | 0,552 | 0,533 a 0,570 | Sin meta |

**Qué significa.** El modelo marca al 37 % de los estudiantes. Entre ellos está el 69 % de quienes tendrán bajo desempeño, y el 46 % de los marcados efectivamente lo tiene, 1,9 veces la tasa base. La regla simple de priorizar estrato 1 o sin estrato marca al 31 % y solo alcanza al 39 % de los estudiantes en riesgo, con 31 % de precisión.

**Cumplimiento de los 7 criterios de éxito del marco de proyecto: 5 cumplidos, 1 parcial y 1 no cumplido.**

- Se cumplen la capacidad de discriminación, la precisión, la equidad tal como la fijó el marco (reportar la brecha y revisar el umbral) la reproducibilidad y el tiempo de respuesta del servicio, medido en la fase 4 (el 95 % de las solicitudes en 0,19 segundos, en local).
- **El *recall* queda un punto por debajo de la meta** (0,690 frente a 0,70). El intervalo de confianza contiene la meta, pero el resultado puntual no la alcanza.
- **El valor frente a la práctica actual se cumple en parte:** el modelo supera a la regla por estrato en *recall* y precisión, y a la línea base en precisión (0,460 frente a 0,432), pero no en *recall* (0,690 frente a 0,705).
- **La brecha de *recall* entre zonas supera 0,10 y persiste tras la revisión:** el modelo detecta al 85 % de los estudiantes en riesgo de colegios rurales y al 64 % de los urbanos. La revisión del umbral está en la sección de evaluación.

**Recomendación.** El modelo es apto como herramienta de priorización de apoyo académico, no para decisiones individuales de alto impacto. Antes de usarlo conviene fijar el umbral con un margen sobre la meta de cobertura y acordar con los usuarios cómo tratar la diferencia entre zonas.

## Descripción del Problema

**Contexto.** El examen Saber 11 es requisito para ingresar a la educación superior en Colombia y uno de los criterios con que se asignan cupos, becas y créditos. Su resultado está muy asociado a condiciones del estudiante, de su hogar y de su colegio que se conocen antes de la prueba. Las secretarías de educación y los colegios tienen recursos limitados para refuerzo académico y hoy los asignan con criterios gruesos, como el estrato.

**Objetivo.** Estimar, con la información disponible al momento de la inscripción, la probabilidad de que un estudiante obtenga un puntaje global bajo, para priorizar a quién ofrecer apoyo antes del examen.

**Formulación.** Clasificación binaria supervisada.

| Elemento | Definición |
| --- | --- |
| Unidad | Un estudiante inscrito al examen |
| Variable objetivo | `bajo_desempeno`: 1 si el puntaje global es inferior a 210, el percentil 25 nacional de 2022-4 |
| Tasa base | 25 % de casos positivos: tres negativos por cada positivo |
| Predictoras | Datos del estudiante, cuestionario socioeconómico del hogar y características del colegio. Se excluyen los puntajes del examen, que se conocen junto con el objetivo |
| Datos | 53.380 estudiantes del periodo 2022-4: 42.667 para entrenar (7.326 colegios) y 10.713 para la prueba final (1.833 colegios distintos) |
| Uso de la predicción | Ordenar a los estudiantes por riesgo y marcar a quienes superan un umbral |

**Criterios de éxito**, fijados en el [marco de proyecto](../business_understanding/project_charter.md) antes de modelar: ROC-AUC de al menos 0,75; *recall* de al menos 0,70 sobre los estudiantes con bajo desempeño; precisión de al menos 0,40 en ese punto; superar a la regla "estrato 1 o sin estrato" y a la línea base; reportar el comportamiento por subgrupos, con una brecha de *recall* no mayor de 0,10; y responder en menos de un segundo.

**Justificación del enfoque.** El [análisis exploratorio](../data/data_summary.md) mostró que ninguna variable resuelve por sí sola más del 6 % de la incertidumbre del objetivo, que las variables del hogar son redundantes entre sí y que hay interacciones reales (la desventaja rural solo aparece en colegios oficiales). Un problema con muchas señales moderadas que se combinan de forma no aditiva es terreno de los modelos de ensamble de árboles. Por eso se compararon con una línea base lineal en lugar de asumir de entrada cuál era mejor.

## Descripción del Modelo

### Modelo seleccionado

El modelo es un *pipeline* de scikit-learn con tres pasos, guardado como una sola pieza (`models/modelo_final.joblib`). Recibe los datos del estudiante tal como salen del preprocesamiento y devuelve una probabilidad.

| Paso | Componente | Qué hace |
| --- | --- | --- |
| 1. Selección | `ExcluirVariables` | Anula las 9 variables que no aportan. Pueden omitirse de la entrada |
| 2. Extracción de características | `VariablesDerivadas` y `ColumnTransformer` | Convierte las 18 variables restantes en 53 columnas numéricas |
| 3. Clasificador | `HistGradientBoostingClassifier` | Estima la probabilidad de bajo desempeño |

**El clasificador.** El *gradient boosting* construye árboles de decisión poco profundos en secuencia. Cada árbol nuevo se ajusta a los errores que dejan los anteriores, y la predicción final es la suma de todos, multiplicada cada contribución por una tasa de aprendizaje pequeña. La variante por histogramas agrupa los valores de cada variable en intervalos antes de buscar los cortes, lo que la hace rápida. Capta relaciones no lineales e interacciones entre variables sin que haya que declararlas.

| Hiperparámetro | Valor | Efecto |
| --- | --- | --- |
| `max_iter` | 506 | Número de árboles |
| `learning_rate` | 0,043 | Cuánto corrige cada árbol. Un valor bajo con muchos árboles generaliza mejor |
| `max_leaf_nodes` | 15 | Tamaño de cada árbol. Árboles pequeños limitan el orden de las interacciones |
| `min_samples_leaf` | 200 | Mínimo de estudiantes por hoja. Evita reglas basadas en pocos casos |
| `l2_regularization` | 0,31 | Penaliza los valores extremos en las hojas |
| `max_features` | 0,44 | Fracción de columnas que se considera en cada corte. Diversifica los árboles |
| `class_weight` | Ninguno | Se conserva la proporción real de clases, para que las probabilidades estén calibradas |

Todos los valores elegidos apuntan en la misma dirección: un modelo fuertemente regularizado, coherente con un problema de señales moderadas y ruido alto.

**Variables de entrada (18).**

| Bloque | Variables |
| --- | --- |
| Estudiante (3) | Edad, sexo y tipo de documento |
| Hogar (9) | Estrato, educación de la madre, educación del padre, personas en el hogar, cuartos, internet, computador, automóvil y número de bienes |
| Colegio (4) | Jornada, zona, sector y género del colegio |
| Geografía (2) | Departamento y municipio del colegio |

**Umbral de operación: 0,254.** Un estudiante se marca en riesgo cuando su probabilidad estimada es de 0,254 o más. El valor coincide casi exactamente con la tasa base (0,25): en la práctica, el modelo marca a quienes tienen un riesgo superior al promedio.

### Metodología

**Esquema de validación.** Todas las decisiones se tomaron con validación cruzada de 5 particiones sobre el conjunto de entrenamiento, **agrupada por colegio** y estratificada por la clase (`StratifiedGroupKFold`). Cada colegio queda completo en una sola partición, de modo que el modelo siempre se evalúa con colegios que no vio. Esto importa porque los estudiantes de un mismo colegio se parecen (correlación intraclase de 0,21). La partición de prueba se usó una sola vez, al final.

**Extracción de características.** Se probaron cuatro técnicas, cada una con un modelo lineal y con uno de árboles:

| Técnica | Qué hace | Resultado |
| --- | --- | --- |
| Codificación ordinal | Convierte estrato, educación de los padres y tamaño del hogar en niveles numéricos, con indicadores aparte para *No sabe*, *No Aplica* y *Sin información* | Se adopta. Respeta el orden natural de las categorías y reduce el número de columnas |
| Variables derivadas | Educación máxima de los padres, hacinamiento (personas por cuarto), preguntas sin responder, edad truncada en 25 y extraedad | Se adopta |
| Codificación por tasa objetivo | Reemplaza departamento y municipio por su tasa de bajo desempeño en entrenamiento, suavizada hacia la tasa global cuando hay pocos casos y calculada con particiones internas para que ningún estudiante contribuya a su propio valor | Se adopta. Es la técnica que más aporta: permite usar el municipio, que tiene 1.104 categorías. El ROC-AUC del *gradient boosting* pasa de 0,771 sin geografía a 0,789 |
| Componentes principales | Condensa las nueve respuestas del hogar en 5 o 10 componentes | Se descarta. Pierde cerca de 0,01 de ROC-AUC; diez componentes solo retienen el 64 % de la variabilidad |

**Selección de características.** Se aplicaron cuatro técnicas de distinto tipo, para no depender del sesgo de una sola:

| Técnica | Tipo | Hallazgo |
| --- | --- | --- |
| Información mutua | Filtro | Las columnas más informativas son la tasa del municipio, la edad, la tasa del departamento, el número de bienes y la educación máxima de los padres |
| Regularización L1 | Embebida | Con `C = 0,01` la regresión logística conserva 27 de 77 columnas y llega a un ROC-AUC de 0,772; con 34 columnas ya alcanza 0,775, prácticamente su máximo (0,776) |
| Importancia por permutación | Basada en el modelo | Municipio, edad y jornada concentran la importancia. Nueve variables reducen el ROC-AUC en menos de 0,0005 al desordenarlas |
| Ablación | Envoltura | Quitar el bloque del hogar cuesta 0,022 de ROC-AUC; geografía, 0,018; estudiante y colegio, 0,013 cada uno. Ningún bloque es prescindible |

![Importancia de cada variable para el modelo](figuras/02_importancia_de_variables.png)

Las cuatro técnicas coinciden en las variables principales. Con base en la importancia por permutación se excluyeron nueve variables: carácter del colegio, colegio bilingüe, nacionalidad, lavadora, sede principal, residencia en el municipio del colegio, privación de la libertad, indicador de edad imputada y calendario. El modelo con las 18 restantes rinde igual que con las 27 (0,788 frente a 0,789).

![ROC-AUC según el número de variables](figuras/03_subconjuntos_de_variables.png)

Excluirlas tiene un beneficio práctico: el servicio que exponga el modelo pedirá menos datos. Una de las excluidas, `cole_bilingue`, era además la variable de peor calidad según el reporte de datos (18 % de faltantes y valores poco confiables).

**Comparación de modelos.** Se compararon cuatro familias con las mismas particiones:

| Modelo | ROC-AUC ajustado | PR-AUC | Precisión con *recall* 0,70 |
| --- | --- | --- | --- |
| Árbol de decisión | 0,757 | 0,509 | 0,415 |
| Regresión logística | 0,775 | 0,545 | 0,443 |
| Bosque aleatorio | 0,786 | 0,563 | 0,459 |
| ***Gradient boosting*** | **0,792** | **0,577** | **0,470** |

![Comparación de los modelos en validación cruzada](figuras/01_comparacion_modelos.png)

El *gradient boosting* es el mejor en las tres métricas y se eligió por tener el mayor ROC-AUC, que era el criterio fijado de antemano. Su ventaja sobre el bosque aleatorio (0,006) es del tamaño de la desviación entre particiones; sobre la regresión logística (0,017), más del doble.

**Ajuste de hiperparámetros.** Rejilla completa para logística, árbol y bosque, y búsqueda aleatoria de 30 combinaciones sobre seis hiperparámetros para el *gradient boosting*, optimizando el ROC-AUC. El ajuste movió poco el resultado (de 0,788 a 0,792): las 20 mejores combinaciones quedan a menos de 0,003 entre sí, señal de que el modelo no es sensible a la configuración exacta.

**Pesos de clase.** Se probó compensar el desbalance con pesos balanceados. No mejora el ordenamiento y deteriora la calibración (Brier de 0,184 frente a 0,148), así que el desbalance se maneja con el umbral.

**Umbral de decisión.** Se fijó el umbral más alto que recupera el 70 % de los estudiantes con bajo desempeño, usando las predicciones fuera de muestra de la validación cruzada. Así no se ajusta con datos que el modelo ya vio ni con la partición de prueba.

![Precisión y recall según el umbral](figuras/05_precision_y_recall_por_umbral.png)

**Reproducibilidad.** El entrenamiento usa semillas fijas: repetirlo produce el mismo modelo y el mismo umbral. El archivo `models/modelo_final.json` guarda los hiperparámetros, las variables, el umbral, las métricas de validación y la versión de scikit-learn (1.9.1). La tubería completa está en `dvc.yaml`. Los experimentos están registrados en MLflow, con el commit, la versión de los datos y la fase de TDSP de cada ejecución, y el modelo final es la versión 1 del modelo registrado `saber11-bajo-desempeno` (alias `produccion`), con la misma huella SHA-256 que el modelo desplegado. El resumen y las capturas están en [mlflow/](mlflow/README.md).

## Evaluación del Modelo

Todas las cifras de esta sección son de la partición de prueba, salvo que se indique lo contrario.

### Resultados generales

| Métrica | Validación cruzada (entrenamiento) | Prueba | Intervalo de confianza del 95 % en prueba |
| --- | --- | --- | --- |
| ROC-AUC | 0,792 | 0,788 | 0,774 a 0,800 |
| PR-AUC | 0,577 | 0,565 | 0,541 a 0,589 |
| Brier | 0,147 | 0,147 | |
| *Recall* con el umbral de operación | 0,700 | 0,690 | 0,664 a 0,715 |
| Precisión con el umbral de operación | 0,470 | 0,460 | 0,443 a 0,479 |
| F1 | 0,563 | 0,552 | 0,533 a 0,570 |
| Estudiantes marcados | 37,3 % | 37,1 % | |

Los intervalos se calcularon remuestreando colegios completos (500 repeticiones), porque los estudiantes de un colegio no son observaciones independientes.

**El modelo generaliza.** El resultado en prueba queda dentro de una desviación estándar del de validación (0,788 frente a 0,792 ± 0,007). No hay señal de sobreajuste ni de que el ajuste de hiperparámetros haya inflado la estimación.

### Errores del modelo

| | Predicho: resto | Predicho: bajo desempeño |
| --- | --- | --- |
| **Real: resto** (8.065) | 5.922 | 2.143 |
| **Real: bajo desempeño** (2.648) | 821 | 1.827 |

- De 2.648 estudiantes que tuvieron bajo desempeño, el modelo marcó a 1.827 y dejó sin marcar a 821 (31 %).
- De 3.970 estudiantes marcados, 2.143 (54 %) no tuvieron bajo desempeño. Es el costo de buscar cobertura alta en un problema de señal moderada.

Los dos errores no pesan igual. Marcar a un estudiante que no lo necesitaba cuesta un cupo de refuerzo; no marcar a uno que sí lo necesitaba lo deja sin apoyo. Por eso se priorizó el *recall*.

### Frente a los modelos de referencia

| Modelo | ROC-AUC | *Recall* | Precisión | Estudiantes marcados |
| --- | --- | --- | --- | --- |
| Regla: estrato 1 o sin estrato | 0,554 | 0,388 | 0,313 | 30,6 % |
| Línea base: logística one-hot | 0,771 | 0,705 | 0,432 | 40,3 % |
| **Modelo final** | **0,788** | **0,690** | **0,460** | **37,1 %** |

![Curvas ROC y de precisión y recall en prueba](figuras/04_curvas_roc_y_pr.png)

La curva del modelo final queda por encima de la de la línea base en todo el rango, y ambas muy por encima del punto de la regla por estrato. A igual cobertura (*recall* de 0,70), la precisión del modelo final es 0,455 y la de la línea base 0,435.

### Utilidad para priorizar

Si los estudiantes se atienden en orden de riesgo estimado:

| Se atiende al... | Tasa de bajo desempeño en ese tramo | Estudiantes en riesgo cubiertos |
| --- | --- | --- |
| 10 % de mayor riesgo | 66,7 % | 27,0 % |
| 20 % de mayor riesgo | 47,3 % en el segundo decil | 46,2 % |
| 30 % de mayor riesgo | 36,9 % en el tercer decil | 61,1 % |
| 40 % de mayor riesgo | 26,8 % en el cuarto decil | 71,9 % |
| 50 % de mayor riesgo | 22,6 % en el quinto decil | 81,0 % |

Atendiendo al 10 % de mayor riesgo se llega al 27 % de los estudiantes que tendrán bajo desempeño, 2,7 veces más que eligiendo al azar. En el decil de menor riesgo solo el 1,4 % tiene bajo desempeño. El ordenamiento sirve con cualquier presupuesto, no solo con el umbral elegido.

### Calibración

![Calibración del modelo](figuras/06_calibracion.png)

Las probabilidades son creíbles: en el decil de mayor riesgo el modelo estima 68,5 % en promedio y se observa 66,7 %; en el de menor riesgo estima 2,9 % y se observa 1,4 %. En ningún decil la diferencia supera 2 puntos porcentuales. Una probabilidad de 0,40 puede leerse como "cerca de 40 de cada 100 estudiantes como este tienen bajo desempeño".

### Comportamiento por subgrupos

Mismo umbral para todos; se muestran los subgrupos con al menos 100 estudiantes.

| Subgrupo | Estudiantes | Tasa real | ROC-AUC | *Recall* | Precisión | Marcados |
| --- | --- | --- | --- | --- | --- | --- |
| Mujeres | 5.824 | 25,5 % | 0,787 | 0,714 | 0,462 | 39,4 % |
| Hombres | 4.889 | 23,8 % | 0,789 | 0,660 | 0,458 | 34,3 % |
| Zona urbana | 9.017 | 21,9 % | 0,784 | 0,635 | 0,443 | 31,4 % |
| Zona rural | 1.696 | 39,8 % | 0,741 | 0,850 | 0,503 | 67,3 % |
| Colegio oficial | 8.243 | 27,2 % | 0,763 | 0,693 | 0,461 | 40,9 % |
| Colegio no oficial | 2.470 | 16,5 % | 0,855 | 0,674 | 0,456 | 24,4 % |
| Jornada completa | 1.512 | 11,8 % | 0,869 | 0,542 | 0,460 | 14,0 % |
| Jornada única | 2.984 | 22,5 % | 0,752 | 0,596 | 0,446 | 30,1 % |
| Jornada mañana | 4.160 | 24,1 % | 0,758 | 0,624 | 0,422 | 35,7 % |
| Jornada tarde | 921 | 23,6 % | 0,745 | 0,650 | 0,417 | 36,7 % |
| Jornada nocturna | 486 | 50,2 % | 0,676 | 0,980 | 0,535 | 92,0 % |
| Jornada sabatina | 650 | 51,2 % | 0,681 | 0,973 | 0,546 | 91,4 % |

![Recall del modelo en cada subgrupo](figuras/07_recall_por_subgrupo.png)

- **Sexo y sector cumplen** el límite de 0,10: la brecha de *recall* es de 0,054 entre mujeres y hombres y de 0,019 entre colegios oficiales y no oficiales.
- **Zona supera el límite:** 0,850 en rural frente a 0,635 en urbana, una brecha de 0,215. El marco de proyecto obliga en ese caso a revisar el umbral de decisión.
- **La precisión es parecida en todos los grupos** (entre 0,42 y 0,55). Una alerta significa aproximadamente lo mismo sin importar a quién se le da.
- **En las jornadas nocturna y sabatina el modelo marca a más del 90 %.** Allí la mitad de los estudiantes tiene bajo desempeño y el modelo distingue poco entre ellos (ROC-AUC de 0,68): en la práctica equivale a marcar a todos.

**Revisión de la brecha entre zonas.** La causa no es que el modelo funcione mejor en lo rural: de hecho ordena peor allí (ROC-AUC de 0,741 frente a 0,784). La causa es que el riesgo de partida es casi el doble (39,8 % frente a 21,9 %) y un umbral único sobre probabilidades calibradas marca más donde hay más riesgo. Se evaluó la alternativa de un umbral por zona, fijado para que cada una alcance por separado el 70 % de *recall*:

| Esquema | Zona | Umbral | *Recall* | Precisión | Marcados |
| --- | --- | --- | --- | --- | --- |
| Umbral único | Urbana | 0,254 | 0,635 | 0,443 | 31,4 % |
| Umbral único | Rural | 0,254 | 0,850 | 0,503 | 67,3 % |
| Umbral único | **Total** | | **0,690** | **0,460** | **37,1 %** |
| Umbral por zona | Urbana | 0,215 | 0,704 | 0,401 | 38,4 % |
| Umbral por zona | Rural | 0,387 | 0,667 | 0,581 | 45,7 % |
| Umbral por zona | **Total** | | **0,694** | **0,434** | **39,5 %** |

Igualar el *recall* reduce la brecha a 0,04, pero tiene tres costos. Los estudiantes rurales marcados pasan del 67 % al 46 %: uno de cada tres deja de recibir la alerta, en la población más vulnerable. La precisión total baja de 0,460 a 0,434 y hay que marcar a más estudiantes para la misma cobertura. Y dos estudiantes con el mismo riesgo estimado recibirían un trato distinto según la zona de su colegio.

**Decisión.** Se mantiene el umbral único. La brecha favorece al grupo con mayor necesidad y la precisión es similar en ambas zonas. El marco de proyecto pedía reportar la brecha y revisar el umbral si superaba 0,10: eso se hizo, pero la brecha por zona **persiste** y se reporta así. La consecuencia práctica es que el modelo cubre menos a los estudiantes urbanos en riesgo (64 %), y eso debe conocerlo quien lo use. La elección entre los dos esquemas es una decisión de política que corresponde a las secretarías de educación; la tabla anterior es el insumo para tomarla.

### Criterios de éxito

Los siete criterios son los del [marco de proyecto](../business_understanding/project_charter.md), con la meta tal como quedó escrita allí:

| Criterio | Meta del marco | Resultado en prueba | ¿Cumple? |
| --- | --- | --- | --- |
| Capacidad de discriminación | ROC-AUC ≥ 0,75 | 0,788 | Sí |
| Cobertura de los estudiantes en riesgo | *Recall* ≥ 0,70 | 0,690 | No, por un punto. El intervalo (0,664 a 0,715) contiene la meta |
| Eficiencia de la focalización | Precisión ≥ 0,40 | 0,460 | Sí |
| Valor frente a la práctica actual | Supera a la regla por estrato y a la línea base en *recall* y precisión | Regla: 0,690 y 0,460 frente a 0,388 y 0,313. Línea base: precisión 0,460 frente a 0,432 y *recall* 0,690 frente a 0,705 | Parcial. Supera a la regla en ambas métricas; a la línea base en precisión, no en *recall* |
| Equidad | Brecha de *recall* por sexo, zona y sector reportada; si supera 0,10, se revisa el umbral | 0,054; 0,215; 0,019 | Sí: se reportó y se revisó el umbral. La brecha por zona persiste |
| Reproducibilidad | Cada etapa corre con un comando y sin credenciales desde un clon limpio | Comprobado en un clon limpio con las versiones de `requirements.txt` | Sí |
| Despliegue | Respuesta del servicio en menos de 1 segundo | Medido en la fase 4 con el servicio en local: el 95 % de las solicitudes en 0,18 s, y en 0,54 s con 64 clientes simultáneos ([documento de despliegue](../deployment/deploymentdoc.md)) | Sí, en mediciones locales, sin red |

En resumen: cinco criterios cumplidos, uno parcial y uno no cumplido. El de despliegue se completó en la fase 4; los demás se evaluaron en la fase de modelamiento. En la fase 5 el modelo se volvió a medir con 21.174 estudiantes nuevos en colegios no vistos y ningún veredicto cambió ([informe de salida](../acceptance/exit_report.md)).

**Sobre la comparación con la línea base.** Los dos umbrales se fijaron para dar 0,70 de *recall* en entrenamiento, así que la diferencia de *recall* en prueba (0,690 frente a 0,705) depende de cuánto se desplazó cada umbral en colegios nuevos, no de la capacidad de cada modelo. A igual *recall* de 0,70, la precisión del modelo final es 0,455 y la de la línea base 0,435.

**Sobre el *recall*.** El umbral se fijó para lograr exactamente 0,70 en entrenamiento, sin margen. En colegios nuevos el resultado fue 0,690. La diferencia es menor que el error de muestreo, pero el criterio se evalúa sobre el valor puntual y no se cumple. No se movió el umbral después de ver este resultado: hacerlo sería ajustar el modelo con la partición de prueba y dejaría sin valor la evaluación.

## Conclusiones y Recomendaciones

### Conclusiones

1. **El modelo cumple su propósito principal.** Ordena a los estudiantes por riesgo con un ROC-AUC de 0,788 en colegios que nunca vio, y casi duplica la cobertura de la regla por estrato con mejor precisión.
2. **Generaliza.** El resultado en prueba coincide con el de validación, gracias a que toda la validación se hizo por colegio.
3. **Sus probabilidades son confiables.** Están bien calibradas y pueden comunicarse como frecuencias.
4. **La mejora sobre la línea base es moderada:** 0,017 de ROC-AUC y 2 puntos de precisión. La mayor parte del valor frente a la práctica actual la aporta ya un modelo lineal simple.
5. **Un criterio no se cumple y otro solo en parte:** el *recall* queda en 0,690, un punto por debajo de la meta, y el modelo supera a la línea base en precisión pero no en *recall*. La brecha de *recall* entre zonas (0,215) se revisó y persiste con el umbral único.

### Puntos fuertes

- Evaluación honesta: colegios no vistos, umbral fijado sin la partición de prueba e intervalos que respetan la agrupación por colegio.
- Parsimonia: 18 variables, todas disponibles en la inscripción.
- Entrenamiento reproducible y rápido (menos de 20 segundos), sin más dependencias que pandas y scikit-learn.
- Respuesta del orden de 0,1 segundos por estudiante, adecuada para un servicio web.

### Puntos débiles y limitaciones

- **Precisión moderada.** Más de la mitad de los estudiantes marcados no tendrá bajo desempeño. El modelo solo es apropiado para intervenciones de apoyo, donde un falso positivo no perjudica al estudiante.
- **Cobertura desigual.** Detecta menos a los estudiantes en riesgo de zona urbana, de jornada completa y de jornada única.
- **Poca discriminación en jornadas nocturna y sabatina,** donde marca a casi todos.
- **Un solo periodo.** Los datos son de 2022. No se sabe cómo se comporta en cohortes posteriores ni cuánto dura su vigencia.
- **Datos autorreportados.** Las variables del hogar dependen de lo que el estudiante declara; el reporte de datos documenta inconsistencias en los estratos altos.
- **Municipios con pocos estudiantes.** Su tasa se suaviza hacia la tasa global, y un municipio nuevo recibe la tasa global.
- **Asociación, no causa.** El modelo identifica quién tiene más riesgo, no por qué ni qué intervención funcionaría. Que el municipio sea la variable más importante refleja desigualdades territoriales, no un efecto del lugar.
- **Sin historial del colegio.** Es la información que más podría mejorar el modelo y no está disponible con un solo periodo.

### Recomendaciones

1. **Fijar el umbral con margen.** Apuntar a un *recall* de 0,72 en validación para cumplir 0,70 en la operación con holgura, aceptando una precisión algo menor.
2. **Acordar el tratamiento por zona con los usuarios** a partir de la comparación de umbral único y umbral por zona.
3. **Usar la probabilidad, no solo la alerta.** El ordenamiento permite adaptar el número de estudiantes atendidos al presupuesto de cada secretaría o colegio.
4. **No usar el modelo para decisiones individuales de alto impacto** (admisión, clasificación, sanción) ni comunicar la alerta como un pronóstico sobre el estudiante.
5. **Reentrenar con cada cohorte nueva** y vigilar la calibración y las métricas por subgrupo. El flujo está parametrizado por periodo.
6. **Para la siguiente versión:** incorporar varios periodos para construir el historial de cada colegio y evaluar la estabilidad temporal del modelo.

### Escenarios de aplicación

| Escenario | ¿Recomendado? | Comentario |
| --- | --- | --- |
| Priorizar cupos de tutorías o cursos de preparación dentro de un colegio | Sí | Es el uso para el que se diseñó |
| Distribuir recursos de refuerzo entre colegios según su número de estudiantes en riesgo | Sí | Conviene agregar las probabilidades, no las alertas |
| Seguimiento individual de estudiantes por orientadores | Con cautela | La alerta es un punto de partida para la conversación, no un diagnóstico |
| Decidir admisiones, promociones o sanciones | No | La precisión no lo permite y no es el propósito del modelo |
| Aplicarlo a otros años sin reentrenar | No | No se ha validado fuera de 2022 |

## Referencias

- Instituto Colombiano para la Evaluación de la Educación (ICFES). *Resultados únicos Saber 11*. Portal de Datos Abiertos de Colombia. <https://www.datos.gov.co/d/kgxf-xxbe>
- Friedman, J. H. (2001). Greedy Function Approximation: A Gradient Boosting Machine. *The Annals of Statistics*, 29(5), 1189-1232.
- Ke, G. et al. (2017). LightGBM: A Highly Efficient Gradient Boosting Decision Tree. *Advances in Neural Information Processing Systems*, 30. Describe el método por histogramas que implementa `HistGradientBoostingClassifier`.
- Breiman, L. (2001). Random Forests. *Machine Learning*, 45(1), 5-32. Introduce también la importancia por permutación.
- Micci-Barreca, D. (2001). A Preprocessing Scheme for High-Cardinality Categorical Attributes in Classification and Prediction Problems. *ACM SIGKDD Explorations*, 3(1), 27-32.
- Bergstra, J. y Bengio, Y. (2012). Random Search for Hyper-Parameter Optimization. *Journal of Machine Learning Research*, 13, 281-305.
- Tibshirani, R. (1996). Regression Shrinkage and Selection via the Lasso. *Journal of the Royal Statistical Society: Series B*, 58(1), 267-288.
- Pedregosa, F. et al. (2011). Scikit-learn: Machine Learning in Python. *Journal of Machine Learning Research*, 12, 2825-2830. <https://scikit-learn.org/stable/>
- Chouldechova, A. (2017). Fair Prediction with Disparate Impact: A Study of Bias in Recidivism Prediction Instruments. *Big Data*, 5(2), 153-163. Sobre la imposibilidad de igualar a la vez calibración y tasas de error entre grupos con distinta tasa base.
- Documentos del proyecto: [marco de proyecto](../business_understanding/project_charter.md), [reporte de datos](../data/data_summary.md), [diccionario de datos](../data/data_dictionary.md) y [reporte del modelo baseline](baseline_models.md).
