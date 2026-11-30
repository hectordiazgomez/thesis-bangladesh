"""Compara los archivos versionados con los regenerados en un clon limpio. Solo lectura.

Uso: python 01_regenerated_vs_versioned.py /ruta/al/clon_regenerado [/ruta/al/repo]
El clon regenerado es el que deja `python scripts/check_clean_clone.py --output X.json`
(imprime su carpeta en "Detailed logs"), o cualquier copia donde se hayan corrido
analysis/tables/make_all_tables.py y el resto de scripts.
"""
import sys
from pathlib import Path
import pandas as pd

CLONE = Path(sys.argv[1])
REPO = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).resolve().parents[3]

print("== Tablas LaTeX (paper/latex/tables)")
tex = sorted((REPO / "paper/latex/tables").glob("*.tex"))
dif = [f.name for f in tex if f.read_bytes() != (CLONE / "paper/latex/tables" / f.name).read_bytes()]
print(f"tablas: {len(tex)}  idénticas byte a byte: {len(tex) - len(dif)}  distintas: {dif}")

print("\n== CSV de resultados (results/**): diferencia numérica máxima")
n = n_same = 0
worst = []
for f in sorted((REPO / "results").rglob("*.csv")):
    g = CLONE / f.relative_to(REPO)
    if not g.exists():
        continue
    n += 1
    if f.read_bytes() == g.read_bytes():
        n_same += 1
        continue
    a, b = pd.read_csv(f), pd.read_csv(g)
    if a.shape != b.shape:
        worst.append((str(f.relative_to(REPO)), "FORMA DISTINTA"))
        continue
    num = a.select_dtypes("number").columns
    d = float((a[num] - b[num]).abs().max().max()) if len(num) else 0.0
    txt = all((a[c].astype(str) == b[c].astype(str)).all() for c in a.columns if c not in num)
    worst.append((str(f.relative_to(REPO)), f"max|dif|={d:.2e} texto_igual={txt}"))
print(f"CSV comparados: {n}  idénticos byte a byte: {n_same}  con diferencias: {len(worst)}")
for w in worst:
    print("  ", *w)
