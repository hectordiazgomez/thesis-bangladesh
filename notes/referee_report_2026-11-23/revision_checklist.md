# Lista de revisiones — segundo informe, 23 de noviembre de 2026

Versión de trabajo de `referee_report_round2.pdf` (misma carpeta). La evidencia y las tablas están en
el PDF; aquí solo está lo que hay que hacer. Manuscrito revisado: commit `eaae859`,
`paper/latex/main.tex`.

Reglas para todas las tareas:

- N5 cambia la muestra principal. El asesor lo aprueba como cambio de diseño: se reporta la muestra
  anterior junto a la nueva, una vez, y se adopta la nueva aunque el efecto sea menor.
- Ningún otro cambio se adopta porque produzca resultados más fuertes.
- Toda afirmación sobre hechos políticos o de conectividad necesita fuente; si no la hay, escribir
  `[CITATION NEEDED]`.
- La bitácora y el paquete de replicación conservan todo. El paper no: lo que se retira del texto se
  queda en el repositorio.
- Al terminar cada tarea, registrar en `notes/revision_log.md`.

Cada cifra de esta lista sale de `audit_scripts/` (salidas en `audit_scripts/output/`).

## Prioridad 1 — bloquea el envío

### N5. Reconstruir la muestra con reglas escritas
- **Problema:** 1,571 exclusiones por una regla de automatización perdida; 14 donantes sin criterio
  previo; elegibilidad definida en la misma ventana en que se estiman los pesos (1 de mayo a 17 de
  julio), que contiene el quiebre del 2 de julio; la muestra del RDiT difiere de la principal.
- **Hacer:** un único script versionado, desde GH Archive, que:
  1. defina la elegibilidad con actividad de enero a abril de 2024 y estime desde mayo;
  2. aplique una regla de automatización escrita, con umbrales, a todos los países;
  3. elija los donantes por regla previa (al menos 1,000 cuentas elegibles; sin corte nacional
     documentado en el período), según la propuesta de `notes/advisor_decisions_round2.md`;
  4. produzca una sola muestra para todos los diseños;
  5. reporte muestra anterior y nueva lado a lado.
- **Datos nuevos:** sí, GH Archive (`analysis/pending/m2_before_may_eligibility.sql` y
  `m4_candidate_universe.sql` son el punto de partida).
- **Referencia:** con elegibilidad fijada en mayo el efecto es −16.01 pp, frente a −13.32 en la
  muestra original con el mismo ajuste desde junio.
- **Aceptación:** el script corre de principio a fin desde las consultas; ninguna regla del texto
  dice «unknown» o «unresolved».

### N2. La persistencia cambia de signo con la ventana de ajuste
- **Problema:** el déficit neto al 4 de septiembre es −3,633 días-usuario con el ajuste del
  manuscrito, +4,494 con ajuste del 1 de mayo al 30 de junio, −6,885 con 20 de junio a 17 de julio
  y −10,241 con 1 a 17 de julio.
- **Hacer:** retirar del resumen y de la conclusión los 3,633 y la frase de compensación parcial;
  reportar la tabla completa por ventana; después de N5, añadir una medida que no dependa del
  sintético (cada usuario contra sí mismo, cohorte fijada antes de mayo).
- **Datos nuevos:** no para retirar; sí para la medida nueva.
- **Referencia:** `04_persistence_fit_window.py`.

### N6. Commits por fecha de autoría: control y base
- **Problema:** la caída de 96% es un antes-después sin control; la base son seis ventanas solapadas
  del 1 al 12 de julio; el preperíodo es una muestra de 12.64% reponderada (coeficiente de variación
  diario 0.28; máximo de 10,382 el 2 de julio frente a una media de 5,503).
- **Hacer:** consultar los metadatos de los 117,479 commits previos que faltan; extender la serie a
  mayo y junio; construir la misma serie para los donantes con peso positivo; estimar el efecto con
  el mismo control sintético.
- **Datos nuevos:** sí, API de GitHub.
- **Referencia:** `03_author_levels.py`. Comprobación favorable: tras la restauración los commits por
  fecha de autoría están en 53.5% del nivel del 1 al 17 de julio y la tasa de usuarios activos en
  59.7%.

## Prioridad 2 — define a qué revista se puede enviar

### N3. Secuencia de conectividad y disturbios como figura principal
- **Problema:** la evidencia que separa el corte de los disturbios está repartida entre la nota de
  la Figura 1, la sección 8.4 y `results/diagnostics/round2/`.
- **Hacer:** una figura con la serie (horaria si se recupera el outcome primario por hora) y las
  fechas de cada red y de cada medida de orden público, todas con fuente; una tabla por fases como
  la del informe; añadir a la Tabla 1 el toque de queda y el segundo corte de agosto.
- **Decir en el texto:** el corte de banda ancha del 5 de agosto duró unas tres horas, así que la
  caída de ese día no es una réplica del experimento de julio; el 94% de fines de
  julio se mide contra un sintético que ya estaba 27% por debajo antes del corte.
- **Referencia:** `02_connectivity_phases.py`.

### N1. Reordenar el paper alrededor de la nueva pregunta
- **Hacer:** la caída durante el corte pasa a ser una sección corta («el choque»). El peso va a:
  (i) creación de código por fecha de autoría, (ii) recuperación y persistencia,
  (iii) heterogeneidad en la recuperación. Tres contribuciones en la introducción, en ese orden.
- **Estructura y páginas:** tabla de la sección 6 del informe.

### N4. Más de un evento
- **Hacer:** fijar por escrito la regla de inclusión de eventos antes de mirar resultados; construir
  la cohorte de cada país con el script de N5; estimar un diseño apilado; contrastar cortes con y
  sin disturbios.
- **Candidatos:** tabla del informe, con fuente por evento. Verificar cada uno antes de usarlo.
  Si el tiempo no alcanza para todos, empezar por Irán 2019, Kazajistán 2022 y Venezuela 2019.
- **Fuentes para la cronología** (toque de queda, segundo corte, horas del corte): sección 7 del
  informe.
- **Datos nuevos:** sí, GH Archive.

## Prioridad 3 — redacción

### N7. Recortar
- RDiT: fuera del paper (Tabla 3, conclusión y apéndice).
- SDID: nota al pie.
- Recuperación sectorial dentro de Bangladesh: fuera.
- Controles sintéticos por dominio: una frase y una tabla de apéndice.
- Atlas por país: al paquete de replicación.
- Auditoría de automatización: un párrafo y una tabla de apéndice; una persona codifica de forma
  independiente una muestra y se reporta la concordancia.
- Resumen: 150 palabras como máximo, tres cifras.
- Reservas: una sola sección de limitaciones.
- Vocabulario: quitar «original», «retained», «archived», «older», «unchanged», «unresolved» y los
  prefijos `advisor` de las etiquetas.
- Meta: 30 a 35 páginas de texto, 5 tablas, 5 figuras, apéndice en línea.

### V1. Dependencias
- Declarar `requests` y el cliente de BigQuery; en `scripts/check_clean_clone.py`, distinguir falla
  por red o credenciales de falla por paquete ausente.

### V2. Inconsistencias del texto
- Sección 6: «three designs» con figura y tabla; el RDiT está en el apéndice.
- Sección 8.1: «relative to using the Philippines alone».
- Sección 10: «temporal discontinuity analyses point in the same direction».
- Secciones 5.2 y 6.2: «more volatile than any donor's» (en la serie diaria, Kenia 3.70 pp frente a
  Bangladesh 3.60 pp).
- Sección 8.3: discute en el texto principal un análisis que está en el apéndice.

### Comentarios menores
Los siete puntos de la sección 5 del PDF.
