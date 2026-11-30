# Scripts de auditoría — segunda ronda

Respaldan las cifras de `../referee_report_round2.pdf`. Solo leen el repositorio: no modifican datos,
resultados ni el manuscrito. Versión revisada: commit `eaae859`.

## Cómo ejecutarlos

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r ../../../requirements.txt
python 02_connectivity_phases.py        # y así con 03, 04 y 05
```

Sin argumentos, cada script usa la raíz del repositorio que lo contiene. Para apuntar a otra copia:
`python 02_connectivity_phases.py /ruta/al/repo`.

`01_regenerated_vs_versioned.py` necesita la ruta de un clon donde ya se regeneraron los resultados.
`python scripts/check_clean_clone.py --output salida.json` crea ese clon e imprime su carpeta.

Las salidas del 23 de noviembre de 2026 están en `output/`.

## Qué verifica cada uno

| Script | Verifica | Informe |
|---|---|---|
| `01_regenerated_vs_versioned.py` | Tablas y CSV regenerados frente a los versionados | Sección 2 |
| `02_connectivity_phases.py` | Brecha Bangladesh–sintético por fase de conectividad; ventanas horarias | N3 |
| `03_author_levels.py` | Niveles de commits por fecha de autoría; variabilidad de la serie reponderada | N6 |
| `04_persistence_fit_window.py` | Déficit acumulado con cuatro ventanas de ajuste | N2 |
| `05_text_and_manuscript_checks.py` | 24 cifras del texto frente a archivos; extensión y vocabulario | V2, N1, N7 |

Los cálculos de 02, 03 y 04 son diagnósticos de arbitraje. No son especificaciones nuevas del paper.
