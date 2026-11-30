"""Commits por fecha de autoría: ¿son comparables los niveles antes y después del 18 de julio?

Antes del 18 de julio los metadatos se consultaron para una muestra (17,000 de 134,479
pares) y la serie se repondera; desde el 18 se consultó todo y el peso es uno. El script
compara el nivel reponderado previo con el nivel observado tras la restauración, y lo
contrasta con la recuperación de la tasa de usuarios activos. Solo lectura.
"""
import sys
from pathlib import Path
import pandas as pd

REPO = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[3]
a = pd.read_csv(REPO / "results/diagnostics/round2/m1_author_date_daily.csv", parse_dates=["adate"])
a["date"] = a.adate.dt.tz_localize(None)
a = a.set_index("date")
print(f"serie por fecha de autoría: {a.index.min().date()} a {a.index.max().date()}\n")

W = [("May 1-Jun 30", "2024-05-01", "2024-06-30"), ("Jul 1-17", "2024-07-01", "2024-07-17"),
     ("Jul 19-22", "2024-07-19", "2024-07-22"), ("Jul 28-Ago 3", "2024-07-28", "2024-08-03"),
     ("Ago 6-10", "2024-08-06", "2024-08-10")]
rows = []
for n, s, e in W:
    x = a.loc[s:e]
    if x.empty:
        continue
    rows.append({"ventana": n, "días": len(x), "commits observados/día": x.observed_commits.mean(),
                 "commits ponderados/día": x.weighted_commits.mean(), "usuarios observados/día": x.users.mean(),
                 "CV diario ponderado": x.weighted_commits.std() / x.weighted_commits.mean()})
t = pd.DataFrame(rows).set_index("ventana")
print(t.round(2).to_string())

g = pd.read_csv(REPO / "results/synthetic_control/reproduced/sc_daily_path_full.csv",
                parse_dates=["date"]).set_index("date")
print("\n== Razón post-restauración / preperíodo")
for pre in ["May 1-Jun 30", "Jul 1-17"]:
    if pre not in t.index:
        continue
    s, e = dict((n, (s, e)) for n, s, e in W)[pre]
    r_c = t.loc["Jul 28-Ago 3", "commits ponderados/día"] / t.loc[pre, "commits ponderados/día"]
    r_a = g.loc["2024-07-28":"2024-08-03", "Bangladesh"].mean() / g.loc[s:e, "Bangladesh"].mean()
    print(f"base {pre:13s}: commits por fecha de autoría {100*r_c:5.1f}%   tasa de usuarios activos {100*r_a:5.1f}%")
print("\nDías con mayor nivel ponderado en el preperíodo:")
print(a.loc[:"2024-07-17"].nlargest(5, "weighted_commits")[["observed_commits", "weighted_commits", "users"]].round(0).to_string())
