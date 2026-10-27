"""Build All-India cognition norms from Harmonized LASI Wave 1 (A.3).
Usage:  pip install pyreadstat
        python scripts/build_lasi_norms.py path/to/H_LASI_a3.sav
Outputs: data/lasi_cognition.csv   (cleaned respondents, all states, self-report only)
         data/lasi_norms.json      (age-band cognition norms: national + per-state)"""
import json, os, re, sys
import pandas as pd, pyreadstat

SAV = sys.argv[1] if len(sys.argv) > 1 else "H_LASI_a3.sav"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
COLS = ["r1agey", "ragender", "hh1state", "hh1rural", "raeducl", "r1proxy", "r1imrc", "r1dlrc", "r1tr20",
        "r1ser7", "r1orient", "r1bwc20a", "r1draw", "r1shlt", "r1adla", "r1iadla", "r1cesd10",
        "r1hibpe", "r1diabe", "r1stroke", "r1psyche"]
NER = ["Arunachal Pradesh", "Assam", "Manipur", "Meghalaya", "Mizoram", "Nagaland", "Sikkim", "Tripura"]
MIN_N = 60

df, meta = pyreadstat.read_sav(SAV, usecols=COLS, apply_value_formats=True, formats_as_category=False)
for c in ["r1agey", "r1imrc", "r1dlrc", "r1tr20", "r1ser7", "r1orient", "r1adla", "r1iadla", "r1cesd10"]:
    df[c] = pd.to_numeric(df[c], errors="coerce")

df = df[df.r1proxy.astype(str).str.startswith("0")]
df = df[(df.r1agey >= 45) & df.r1imrc.notna() & df.r1dlrc.notna()]
df["state"] = df.hh1state.astype(str).str.replace(r"^\d+\.", "", regex=True).str.strip().replace({"Arunachal": "Arunachal Pradesh"})
df["ner"] = df.state.isin(NER)
df["age_band"] = pd.cut(df.r1agey, [44, 54, 64, 74, 120], labels=["45-54", "55-64", "65-74", "75+"])
df["cog_total"] = df[["r1tr20", "r1ser7", "r1orient"]].sum(axis=1, min_count=3)


def norms(d):
    out = {}
    for b, g in d.groupby("age_band", observed=True):
        if len(g) < 15:
            continue
        out[str(b)] = {
            "n": int(len(g)),
            "immediate_recall_mean": round(float(g.r1imrc.mean()), 2),
            "delayed_recall_mean": round(float(g.r1dlrc.mean()), 2),
            "serial7_mean": round(float(g.r1ser7.mean()), 2),
            "orientation_mean": round(float(g.r1orient.mean()), 2),
            "recall10_pct": {p: round(float((g.r1imrc + g.r1dlrc).quantile(p / 100)) / 2, 1) for p in (10, 25, 50, 75)},
            "cog_total_p10": round(float(g.cog_total.quantile(.10)), 1),
            "cog_total_mean": round(float(g.cog_total.mean()), 1),
        }
    return out


states = sorted(df.state.unique().tolist())
per_state = {}
for st in states:
    g = df[df.state == st]
    n = norms(g)
    if n:
        per_state[st] = {"n": int(len(g)), "ner": bool(g.ner.iloc[0]), "bands": n}

result = {
    "source": "Harmonized LASI Wave 1 (A.3), self-respondents aged 45+, USC Gateway to Global Aging Data",
    "generated_note": "recall10_pct/cog_total are derived scores from LASI's 10-word recall, serial-7s and orientation items",
    "min_n_for_state_norms": MIN_N,
    "national": norms(df),
    "n_national": int(len(df)),
    "ner_states": NER,
    "national_ner_only": norms(df[df.ner]),
    "n_ner": int(df.ner.sum()),
    "states": per_state,
    "state_list": states,
}
json.dump(result, open(os.path.join(OUT, "lasi_norms.json"), "w"), indent=1)

keep = {"state": "state", "r1agey": "age", "ragender": "gender", "hh1rural": "rural", "raeducl": "education",
        "r1imrc": "immediate_recall", "r1dlrc": "delayed_recall", "r1tr20": "total_recall20", "r1ser7": "serial7",
        "r1orient": "orientation", "r1bwc20a": "backward20", "r1draw": "drawing", "r1shlt": "self_health",
        "r1adla": "adl_limits", "r1iadla": "iadl_limits", "r1cesd10": "cesd10_depression", "r1hibpe": "hypertension",
        "r1diabe": "diabetes", "r1stroke": "stroke", "r1psyche": "psych_problem", "cog_total": "cog_total"}
df[list(keep)].rename(columns=keep).to_csv(os.path.join(OUT, "lasi_cognition.csv"), index=False)

old_ner_csv = os.path.join(OUT, "lasi_ner_cognition.csv")
if os.path.exists(old_ner_csv):
    os.remove(old_ner_csv)

print(f"National n = {result['n_national']}  |  states with own norms = {len(per_state)}/{len(states)}  |  NER n = {result['n_ner']}")
