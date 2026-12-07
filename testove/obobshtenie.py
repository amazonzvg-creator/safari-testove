"""Събира izhod/*.json в една таблица (GitHub Step Summary + izhod/obobshtenie.json)."""
import glob
import json
import os

KOREN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
redove, vsichki = [], []
for f in sorted(glob.glob(os.path.join(KOREN, "izhod", "*.json"))):
    if f.endswith("obobshtenie.json"):
        continue
    with open(f, encoding="utf-8") as fh:
        d = json.load(fh)
    vsichki += d["rezultati"]

ok = sum(1 for r in vsichki if r["ok"] is True)
np_ = sum(1 for r in vsichki if r["ok"] is None)
problemi = [r for r in vsichki if r["ok"] is False]
proverimi = len(vsichki) - np_
prots = round(100 * ok / proverimi) if proverimi else 0

md = [f"## Safari тестове: {prots}% ({ok}/{proverimi} ОК, {len(problemi)} проблема, {np_} н/п)", "", "| Устройство | Проверка | Резултат | Бележка |", "|---|---|---|---|"]
for r in vsichki:
    zn = "✅" if r["ok"] is True else ("⚪ н/п" if r["ok"] is None else "❌")
    md.append(f"| {r['ustroystvo']} | {r['proverka']} | {zn} | {r['belezhka'].replace('|', '/')} |")
md.append("")
md.append("Ограничение: iPhone симулаторът не е 100% истински iPhone (картина в картина, батерия, хардуерно декодиране) – последната ръчна проба на истинско устройство остава.")
tekst = "\n".join(md)
print(tekst)
if os.environ.get("GITHUB_STEP_SUMMARY"):
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
        fh.write(tekst + "\n")
with open(os.path.join(KOREN, "izhod", "obobshtenie.json"), "w", encoding="utf-8") as fh:
    json.dump({"protsent": prots, "ok": ok, "proverimi": proverimi, "problemi": problemi, "np": np_}, fh, ensure_ascii=False, indent=1)
