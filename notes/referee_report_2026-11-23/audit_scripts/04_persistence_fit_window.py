"""¿Cuánto dependen las cifras de persistencia (déficit acumulado) de la ventana de ajuste?

Diagnóstico de arbitraje, no una especificación nueva: repite el control sintético del
repositorio (misma función, mismos donantes, misma cohorte) con las cuatro ventanas de
ajuste que el manuscrito ya reporta para el ATT, y calcula con cada una el déficit
acumulado en días-usuario. Solo lectura.
"""
import importlib.util
import sys
from pathlib import Path
import pandas as pd

REPO = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("sc", REPO / "analysis/synthetic_control/01_reproduce_sc.py")
sc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sc)

w = sc.load_panel()
w.index = pd.to_datetime(w.index)
donors = [c for c in w.columns if c != "Bangladesh"]
N = 10241
rows = []
for a, b in [("2024-05-01", "2024-07-17"), ("2024-05-01", "2024-06-30"),
             ("2024-06-20", "2024-07-17"), ("2024-07-01", "2024-07-17")]:
    pre = w.loc[a:b]
    wt = sc.fit_sc(pre["Bangladesh"].to_numpy(), pre[donors].to_numpy())
    gap = w["Bangladesh"] - w[donors].to_numpy() @ wt
    ud = gap * N / 100
    shut, post = ud.loc["2024-07-18":"2024-07-23"], ud.loc["2024-07-24":"2024-09-04"]
    cum = ud.loc["2024-07-18":"2024-09-04"].cumsum()
    rows.append({"ajuste": f"{a[5:]} a {b[5:]}", "ATT pp": gap.loc["2024-07-18":"2024-07-23"].mean(),
                 "déficit corte": shut.sum(), "saldo Jul 24-Sep 4": post.sum(),
                 "neto al Sep 4": cum.iloc[-1], "mínimo acumulado": cum.min(),
                 "fecha mínimo": cum.idxmin().date(),
                 "días post bajo sintético": int((post < 0).sum()),
                 "% del déficit del corte compensado": 100 * post.sum() / -shut.sum()})
print(pd.DataFrame(rows).round(2).to_string(index=False))
print("\nReferencia del manuscrito (ajuste 05-01 a 07-17): déficit del corte 8,145; neto al 4 de septiembre 3,633.")
