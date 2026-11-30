"""Cruza cifras nuevas del texto con los archivos de resultados y mide el manuscrito.

Solo lectura. Las comparaciones toleran el redondeo con que la cifra aparece en el texto.
"""
import json
import re
import sys
from pathlib import Path
import pandas as pd

REPO = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[3]
TEX = REPO / "paper/latex"
ok = bad = 0

def chk(label, got, text, tol):
    global ok, bad
    good = abs(got - text) <= tol
    ok += good
    bad += not good
    print(f"{'OK ' if good else '!! '} {label:62s} archivo={got:.4f} texto={text}")

m8 = json.loads((REPO / "results/diagnostics/round2/m8_summary.json").read_text())
chk("M8 déficit del corte (días-usuario)", m8["shutdown_net_loss_userdays"], 8145, 0.5)
chk("M8 área negativa hasta Sep 4", m8["total_negative_area_userdays"], 13526, 0.5)
chk("M8 área positiva hasta Sep 4", m8["total_positive_area_userdays"], 9893, 0.5)
chk("M8 déficit neto al Sep 4", m8["net_loss_through_sep4_userdays"], 3633, 0.5)
chk("M8 mínimo acumulado", -m8["lowest_cumulative_gap_userdays"], 13237, 0.5)
chk("M8 días post bajo el sintético", m8["post_days_below_counterfactual"], 15, 0)

m1 = json.loads((REPO / "results/diagnostics/round2/m1_summary.json").read_text())
chk("M1 base de seis días (commits ponderados)", m1["mean_6day_baseline"], 33787.50, 0.01)
chk("M1 base con igual duración", m1["mean_matched_baseline"], 30038.26, 0.01)
chk("M1 caída frente a base de igual duración (%)", -m1["total_decline_matched_pct"], 96.35, 0.005)
chk("M1 caída de la cohorte calendario (%)", -m1["calendar_decline_pct"], 91.32, 0.005)
chk("M1 rezago calendario, % de lo normal", m1["calendar_backlog_pct_normal"], 2.45, 0.005)
chk("M1 rezago cohorte de inicio, % de lo normal", m1["total_backlog_pct_normal_matched"], 2.50, 0.005)

au = json.loads((REPO / "results/evidence_20261020/audit_summary.json").read_text())
chk("Auditoría: pushes con automatización directa", au["automated_core_heads"], 113, 0)
chk("Auditoría: cuentas con automatización directa", au["automated_core_accounts"], 18, 0)
chk("Auditoría: tasa residual original (%)", au["core_sensitivity"][0]["daily_rate_pct"], 0.212, 0.0005)
chk("Auditoría: tasa residual sin automatizados (%)", au["core_sensitivity"][1]["daily_rate_pct"], 0.117, 0.0005)
chk("Auditoría: autores con marcador de aprendizaje", au["explicit_learning_accounts"], 83, 0)
chk("Auditoría: commits con marcador de aprendizaje", au["explicit_learning_commits"], 384, 0)

s = pd.read_csv(REPO / "results/advisor_20261019/sector_sc_estimates.csv")
s = s[s.variant == "historical_readme_080"].set_index("sector")
named = s.drop(index="Unclassified")
chk("Dominios: ATT mínimo entre los 8 con soporte", named.ATT.min(), -16.84, 0.005)
chk("Dominios: ATT máximo entre los 8 con soporte", named.ATT.max(), -11.31, 0.005)
chk("Dominios: cuentas en los 8 con soporte", named.BD_users.sum(), 1822, 0)
chk("Dominios: contribución ponderada (pp)", (named.ATT * named.BD_sample_share).sum(), -2.57, 0.005)
chk("Dominios: % de elegibles con soporte", 100 * named.BD_sample_share.sum(), 17.8, 0.05)
chk("Dominios: cuentas sin clasificar", s.loc["Unclassified", "BD_users"], 8078, 0)
print("\nEfecto relativo por dominio (%):", named.relative_effect_pct.round(1).to_dict())
print(f"rango relativo: {named.relative_effect_pct.min():.1f} a {named.relative_effect_pct.max():.1f}; "
      f"sin clasificar {s.loc['Unclassified','relative_effect_pct']:.1f}")

lag = pd.read_csv(REPO / "results/advisor_20261019/sc_predictor_sensitivity.csv")
print("\nSensibilidad a predictores (archivo):")
print(lag.round(2).to_string(index=False))
print(f"\nCifras cruzadas: {ok} coinciden, {bad} no coinciden")

# ---- Medidas del manuscrito
print("\n== Manuscrito")
main = (TEX / "main.tex").read_text()
abstract = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", main, re.S).group(1)
plain = re.sub(r"\\[a-zA-Z]+\*?(\[[^\]]*\])?|[{}$]", " ", abstract)
print(f"resumen: {len(plain.split())} palabras, {len(re.findall(r'\d[\d,.]*', plain))} cifras")
body = ["01_introduction", "02_background", "03_literature", "04_data", "05_empirical_strategy",
        "06_results", "06_sector_results", "07_mechanism", "08_robustness", "09_discussion", "10_conclusion"]
words = {b: len((TEX / "sections" / f"{b}.tex").read_text().split()) for b in body}
print(f"texto principal: {sum(words.values())} palabras (fuente LaTeX) en {len(body)} archivos")
alltex = "\n".join((TEX / "sections" / f"{b}.tex").read_text() for b in body)
tabs = set(re.findall(r"\\input\{tables/([^}]+)\}", alltex))
figs = set(re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", alltex))
app = "\n".join((TEX / "sections" / f).read_text() for f in
                ["appendix.tex", "appendix_evidence_audit.tex", "appendix_country_atlas.tex"])
print(f"texto principal: {len(tabs) + alltex.count(chr(92) + 'begin{table}')} tablas, {len(figs)} figuras; "
      f"apéndice: {len(re.findall(r'input\{tables/', app)) + app.count(chr(92) + 'begin{table}')} tablas, "
      f"{len(re.findall(r'includegraphics', app))} figuras")
TERMS = ["archived", "original", "retained", "older", "advisor", "unchanged", "preserved",
         "stored", "unresolved", "replication materials", "not interpreted", "does not establish"]
low = alltex.lower()
print("lenguaje de proceso en el texto principal:",
      {t: low.count(t) for t in TERMS})
for pat, why in [(r"three designs", "§6 anuncia tres diseños con figura y tabla; el RDiT está en el apéndice"),
                 (r"Philippines alone", "§8.1 compara con 'the Philippines alone', comparación que el texto no presenta"),
                 (r"temporal discontinuity analyses point", "la conclusión cita el RDiT como evidencia concordante"),
                 (r"more volatile than any donor", "'más volátil que cualquier donante': ver SD diaria de Kenia")]:
    hits = [b for b in body if re.search(pat, (TEX / "sections" / f"{b}.tex").read_text())]
    print(f"  '{pat}' en {hits}: {why}")
d = pd.read_csv(REPO / "results/advisor_20261019/donor_audit.csv")
print("\nSD diaria del preperíodo (donor_audit.csv), los tres mayores:")
sdcol = [c for c in d.columns if "sd" in c.lower()][0]
print(d.sort_values(sdcol, ascending=False).head(3).to_string(index=False))
