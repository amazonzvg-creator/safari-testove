"""Сравнение на две версии на едно и също видео в един и същи браузър: само пускане и превъртане.

  python testove/sravni.py --rezhim mac|ios [--udid …] [--ime …]
Среда: URL_A (етикет A), URL_B (етикет B), KRAGOVE (по подразбиране 5). Двете се редуват, за да е еднакво натоварването на машината.
Без вход, регистрация и форми. Броячите на сайта (гледания, пулс) се спират в страницата – сравнението не пише нищо.
Хранилището е публично: в изхода няма домейни.
"""
import argparse
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import proverki  # noqa: E402
import pusni  # noqa: E402

KOREN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
TOCHKI = (0.5, 0.95, 0.25, 0.75)
BEZ_ZAPIS = """const f=window.fetch.bind(window);
window.fetch=(u,o)=>{const m=((o&&o.method)||(u&&u.method)||'GET').toUpperCase(); return m==='GET'||m==='HEAD'?f(u,o):Promise.resolve(new Response('{}',{status:200,headers:{'content-type':'application/json'}}));};
try{navigator.sendBeacon=()=>true;}catch(e){} return true;"""
VERSIA = "try{const x=new XMLHttpRequest();x.open('GET','/api/version',false);x.send();return JSON.parse(x.responseText).version}catch(e){return '?'}"
SAST = """const v=document.querySelector('.mr-player video')||document.querySelector('video'); const m=window.__mrDiag||{};
return v?{t:v.currentTime,d:v.duration,p:v.paused,s:v.seeking,rs:v.readyState,ns:v.networkState,err:v.error?v.error.code:null,e:m.engine||null,blob:(v.currentSrc||'').startsWith('blob:')}:null;"""


VARVI = "const v=document.querySelector('.mr-player video')||document.querySelector('video'); return !!v && !v.paused && !v.seeking && v.readyState>=3;"


def istinski_varvi(drv, sek):
    """Върви ли наистина: не е на пауза и времето расте. Ако плейърът е върнал „Пусни“ (отказан play) – натиска пак, както човек."""
    kraj, natisk = time.time() + sek, 0
    while time.time() < kraj:
        if drv.execute_script(VARVI):
            a = drv.execute_script(SAST)["t"]
            time.sleep(1)
            if drv.execute_script(SAST)["t"] > a + 0.2:
                return True, natisk
        bl = drv.find_elements("css selector", '[data-mr-blocked="1"]')
        if bl and natisk < 4:
            try:
                bl[0].click()
            except Exception:
                drv.execute_script("arguments[0].click()", bl[0])
            natisk += 1
        time.sleep(0.4)
    return False, natisk


def edin_krag(drv, c, sensoren):
    # всеки кръг е като първо отваряне: запомненото място от предишния кръг лъже, че видеото е тръгнало
    proverki.zarezhdane(drv, c, "/privacy")
    drv.execute_script("try{localStorage.clear();sessionStorage.clear();}catch(e){}")
    ok, bel = proverki.zarezhdane(drv, c, c["stranitsi"]["video"])
    drv.execute_script(BEZ_ZAPIS)
    r = {"versia": drv.execute_script(VERSIA), "seeks": []}
    t0 = time.time()
    tr, bel = proverki.pusni(drv, c, 40)
    if tr:
        tr, r["pak_pusni"] = istinski_varvi(drv, 40)
    r["tragva"] = bool(tr)
    r["start_s"] = round(time.time() - t0, 1)
    if not tr:
        r["diag"] = re.sub(r"(https?:)?//[^\s'\"/]+", "", bel)[:900]
        return r
    s = drv.execute_script(SAST)
    r["dvigatel"], r["blob"] = s["e"], s["blob"]
    for f in TOCHKI:
        t1 = time.time()
        drv.execute_script("const v=document.querySelector('.mr-player video')||document.querySelector('video'); v.currentTime=v.duration*arguments[0];", f)
        gotov = proverki.chakai(drv, VARVI, 30, 0.2)
        sek = round(time.time() - t1, 1)
        a = drv.execute_script(SAST)
        time.sleep(1.5)
        b = drv.execute_script(SAST)
        varvi = gotov and b["t"] > a["t"]
        x = {"f": f, "ok": bool(varvi), "sek": sek}
        if not varvi:
            x["sast"] = b
            x["vid"] = "на пауза" if b["p"] else ("още търси мястото" if b["s"] else "не тече")
            x["posle"] = proverki.chakai(drv, VARVI, 30, 0.5)  # засяда завинаги или само е бавно
            x["posle_s"] = round(time.time() - t1, 1)
            x["ev"] = drv.execute_script("try{return ((window.__mrDiag||{}).ev||[]).slice(-8).map(e=>[Math.round(e.t),e.e,e.p?1:0,e.rs])}catch(e){return null}")
            if not x["posle"]:
                istinski_varvi(drv, 20)
        r["seeks"].append(x)
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rezhim", choices=["mac", "ios"], required=True)
    ap.add_argument("--udid", default="")
    ap.add_argument("--ime", default="iPhone симулатор")
    a = ap.parse_args()
    saitove = [("A", os.environ["URL_A"].rstrip("/")), ("B", os.environ["URL_B"].rstrip("/"))]
    kragove = int(os.environ.get("KRAGOVE") or 5)
    kraj = time.time() + 29 * 60  # задачата има таван 45 мин
    red, air = [], None
    drv, ustr = pusni.drayver_mac() if a.rezhim == "mac" else pusni.drayver_ios(a.udid, a.ime)
    try:
        for k in range(kragove):
            for et, url in (saitove if k % 2 == 0 else saitove[::-1]):
                if time.time() > kraj:
                    print("времето свърши", flush=True)
                    break
                os.environ["TEST_URL"] = url
                c = proverki.zaredi_config()
                try:
                    r = edin_krag(drv, c, a.rezhim == "ios")
                except Exception as e:
                    r = {"versia": "?", "seeks": [], "greshka": re.sub(r"(https?:)?//[^\s'\"/]+", "", str(e).split("\n")[0])[:200]}
                r.update(sait=et, krag=k + 1)
                red.append(r)
                print(json.dumps(r, ensure_ascii=False), flush=True)
                if et == "B" and air is None and r.get("tragva") and all(x["ok"] for x in r["seeks"]):
                    try:
                        air = proverki.airplay(drv, a.rezhim == "ios")
                    except Exception as e:
                        air = (False, "грешка: " + str(e).split("\n")[0][:150])
                    air = (air[0], re.sub(r"(https?:)?//[^\s'\"/]+", "", air[1])[:900])
                    print("AIRPLAY B:", air, flush=True)
    finally:
        try:
            drv.quit()
        except Exception:
            pass
    tab = [f"## {ustr}", "", "Сайт | версия | двигател | тръгва | превъртания ОК | засяда | средно сек | най-бавно", "--- | --- | --- | --- | --- | --- | --- | ---"]
    for et, _ in saitove:
        r = [x for x in red if x["sait"] == et]
        sk = [y for x in r for y in x["seeks"]]
        ok = [y for y in sk if y["ok"]]
        tab.append(" | ".join(str(x) for x in (et, "/".join(sorted({x["versia"] for x in r})), "/".join(sorted({str(x.get("dvigatel")) for x in r})),
                   f"{sum(1 for x in r if x.get('tragva'))}/{len(r)}", f"{len(ok)}/{len(sk)}", len(sk) - len(ok),
                   round(sum(y["sek"] for y in ok) / len(ok), 1) if ok else "–", max((y["sek"] for y in ok), default="–"))))
    zas = [f"- {x['sait']} {x['versia']} кръг {x['krag']}: {int(y['f'] * 100)}% → {json.dumps(y, ensure_ascii=False)}" for x in red for y in x["seeks"] if not y["ok"]]
    nt = [f"- {x['sait']} {x['versia']} кръг {x['krag']}: не тръгна {x.get('greshka') or x.get('diag')}" for x in red if not x.get("tragva")]
    tekst = "\n".join(tab + ["", "Засядания:"] + (zas or ["- няма"]) + (["", "Не тръгнали:"] + nt if nt else []) + (["", f"AirPlay готовност (B): {'ОК' if air[0] else 'ПРОБЛЕМ'} – {air[1]}"] if air else [])) + "\n"
    print(tekst, flush=True)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(tekst)
    os.makedirs(os.path.join(KOREN, "izhod"), exist_ok=True)
    with open(os.path.join(KOREN, "izhod", f"sravni-{a.rezhim}.json"), "w", encoding="utf-8") as f:
        json.dump({"ustroystvo": ustr, "red": red, "airplay": air}, f, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())