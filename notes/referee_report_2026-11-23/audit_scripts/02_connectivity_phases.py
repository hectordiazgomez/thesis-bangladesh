"""Brecha Bangladesh - sintético por fase de conectividad, con los pesos originales.

Diagnóstico de arbitraje: no reestima nada. Lee la serie diaria archivada del control
sintético y los diagnósticos horarios de la ronda 2. Solo lectura.
"""
import sys
from pathlib import Path
import pandas as pd

REPO = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[3]
g = pd.read_csv(REPO / "results/synthetic_control/reproduced/sc_daily_path_full.csv",
                parse_dates=["date"]).set_index("date")
print(f"serie diaria: {g.index.min().date()} a {g.index.max().date()}, {len(g)} días\n")

PHASES = [
    ("May 1-Jun 30: preperíodo antes del quiebre", "2024-05-01", "2024-06-30"),
    ("Jul 1-13: preperíodo tras el quiebre", "2024-07-01", "2024-07-13"),
    ("Jul 14-17: choques, sin corte total", "2024-07-14", "2024-07-17"),
    ("Jul 18: corte hacia las 15:00 UTC", "2024-07-18", "2024-07-18"),
    ("Jul 19-22: corte total", "2024-07-19", "2024-07-22"),
    ("Jul 23: vuelve banda fija ~13:00 UTC", "2024-07-23", "2024-07-23"),
    ("Jul 24-27: banda fija parcial, sin móvil", "2024-07-24", "2024-07-27"),
    ("Jul 28-Ago 3: vuelve el móvil", "2024-07-28", "2024-08-03"),
    ("Ago 4-5: segundo corte", "2024-08-04", "2024-08-05"),
    ("Ago 6-12", "2024-08-06", "2024-08-12"),
    ("Ago 13-Sep 4", "2024-08-13", "2024-09-04"),
]
rows = []
for name, a, b in PHASES:
    s = g.loc[a:b]
    rows.append({"fase": name, "días": len(s), "BD %": s.Bangladesh.mean(),
                 "sintético %": s.Synthetic_Control.mean(), "brecha pp": s.gap.mean(),
                 "BD/sintético %": 100 * s.Bangladesh.mean() / s.Synthetic_Control.mean()})
print(pd.DataFrame(rows).round(2).to_string(index=False))

print("\n== Diario, 13 de julio a 12 de agosto")
print(g.loc["2024-07-13":"2024-08-12"].round(2).to_string())

print("\n== Diagnóstico horario de pushes (ronda 2, m3_connectivity_windows.csv)")
h = pd.read_csv(REPO / "results/diagnostics/round2/m3_connectivity_windows.csv")
print(h.round(3).to_string(index=False))
