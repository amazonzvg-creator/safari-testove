"""Ръчна проверка на iPhone в симулатора (вместо истински телефон) – 5 точки, с истински докосвания (XCUITest, не JS):
пускане, превъртане 50%/95%, двоен тап ±15 с (+ дали увеличава страницата), мини-плейър при скрол, рийл 9:16.
Кадрите се правят от testove/kadri.py (simctl screenshot), после се КРИПТИРАТ (testove/kriptirai.py) – хранилището е
публично, а на кадрите има съдържание на сайта. Тук – само числа в izhod/rachna.json (с времената на всяка стъпка).

v2 (13.12): докосване на бутоните по ЕТИКЕТА им (native елемент) вместо по сметнати координати; координатите за видеото
се калибрират по истинското място на бутона „Пусни“ на екрана.

  python testove/rachna_iphone.py --udid <UDID> --ime "<устройство>"
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import proverki  # noqa: E402
from pusni import drayver_ios  # noqa: E402

KOREN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
KADRI = "/tmp/kadri"
V = "const v=document.querySelector('video');"
RECT = "const e=document.querySelector(arguments[0]); if(!e) return null; const q=e.getBoundingClientRect(); return [q.left,q.top,q.width,q.height];"


def pusni_pak(drv):
    """Връща на 40% и пуска пак (след 95% видеото свършва). Ако iOS откаже пускане със звук без ново докосване – беззвучно."""
    drv.execute_script(V + "v.currentTime=v.duration*0.4; if(v.paused){v.play().catch(()=>{});}")
    if not proverki.chakai(drv, V + "return !v.paused", 3):
        drv.execute_script(V + "v.muted=true; v.play().catch(()=>{});")
        proverki.chakai(drv, V + "return !v.paused", 5)
    time.sleep(1)


class Ekran:
    """Истински докосвания: по етикет (native елемент) или по координати от страницата, калибрирани по един бутон."""

    def __init__(self, drv):
        self.drv = drv
        w = drv.current_context
        if not (w and str(w).startswith("WEBVIEW")):
            w = next((x for x in drv.contexts if str(x).startswith("WEBVIEW")), w)
        self.web = w
        self.kal = None  # (sx, ox, sy, oy): екран = css*s + o

    def _native(self, fn):
        self.drv.switch_to.context("NATIVE_APP")
        try:
            return fn()
        finally:
            self.drv.switch_to.context(self.web)

    def _nameri(self, chast):
        from appium.webdriver.common.appiumby import AppiumBy

        for el in self.drv.find_elements(AppiumBy.IOS_PREDICATE, f"label CONTAINS[c] '{chast}' AND visible == 1"):
            r = el.rect
            if r["width"] > 5 and r["height"] > 5:
                return r
        return None

    def tap_etiket(self, chast):
        """Истинско докосване в средата на видимия native елемент, чийто етикет съдържа текста (aria-label от страницата)."""
        def f():
            r = self._nameri(chast)
            if r:
                self.drv.execute_script("mobile: tap", {"x": round(r["x"] + r["width"] / 2), "y": round(r["y"] + r["height"] / 2)})
            return r

        return self._native(f)

    def kalibriray(self, sel, etiket):
        """Сравнява мястото на един и същ бутон в страницата (CSS) и на екрана (native) → мащаб и отместване."""
        css = self.drv.execute_script(RECT, sel)
        nat = self._native(lambda: self._nameri(etiket))
        if not css or not nat or css[2] < 2 or css[3] < 2:
            return False
        sx, sy = nat["width"] / css[2], nat["height"] / css[3]
        self.kal = (sx, nat["x"] - css[0] * sx, sy, nat["y"] - css[1] * sy)
        return True

    def snimka(self, etiket):
        """Снимка на целия екран на симулатора през XCUITest (simctl screenshot спира да работи, щом WDA тръгне)."""
        try:
            os.makedirs(KADRI, exist_ok=True)
            with open(os.path.join(KADRI, f"{int(time.time() * 1000)}-{etiket}.png"), "wb") as f:
                f.write(self.drv.get_screenshot_as_png())
        except Exception:
            pass

    def tochka(self, x, y):
        sx, ox, sy, oy = self.kal
        return {"x": round(x * sx + ox), "y": round(y * sy + oy)}

    def dvoen(self, x, y):
        self.drv.execute_script("mobile: doubleTap", self.tochka(x, y))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--udid", required=True)
    ap.add_argument("--ime", default="iPhone симулатор")
    a = ap.parse_args()
    c = proverki.zaredi_config()
    rez = []
    t_start = time.time()

    try:
        drv, _ = drayver_ios(a.udid, a.ime)
    except Exception as ex:  # машината не пусна WebDriverAgent – записваме причината, вместо празен резултат
        os.makedirs(os.path.join(KOREN, "izhod"), exist_ok=True)
        with open(os.path.join(KOREN, "izhod", "rachna.json"), "w", encoding="utf-8") as f:
            json.dump({"rezhim": "rachna-ios", "nachalo": round(t_start, 2), "rezultati": [{"ustroystvo": a.ime, "proverka": "ръчно: старт на iPhone", "ok": False,
                       "belezhka": "сесията с iPhone не тръгна (WebDriverAgent): " + str(ex).split("\n")[0][:200], "sek": round(time.time() - t_start, 1)}]}, f, ensure_ascii=False, indent=1)
        print("::error::сесията с iPhone не тръгна – тестът не е започнал (машината, не сайтът)", flush=True)
        return 0
    e = Ekran(drv)

    def zapishi():
        os.makedirs(os.path.join(KOREN, "izhod"), exist_ok=True)
        with open(os.path.join(KOREN, "izhod", "rachna.json"), "w", encoding="utf-8") as f:
            json.dump({"rezhim": "rachna-ios", "nachalo": round(t_start, 2), "rezultati": rez}, f, ensure_ascii=False, indent=1)

    def zap(ime, fn):
        t0 = time.time()
        e.snimka(f"t{len(rez) + 1}-predi")
        try:
            ok, bel = fn()
        except Exception as ex:
            ok, bel = False, "грешка: " + str(ex).split("\n")[0][:160]
        rez.append({"ustroystvo": a.ime, "proverka": "ръчно: " + ime, "ok": ok, "belezhka": bel, "sek": round(time.time() - t0, 1),
                    "ot": round(t0, 2), "do": round(time.time(), 2)})  # времената – за намиране на мястото в кадрите
        print(f"[{a.ime}] ръчно: {ime}: {'OK' if ok else ('н/п' if ok is None else 'ПРОБЛЕМ')} – {bel}", flush=True)
        e.snimka(f"t{len(rez)}-sled")
        zapishi()  # след всяка стъпка – ако работният процес спре по време, частичният резултат остава
        time.sleep(1.5)  # пауза, за да се вижда на кадрите


    def zaredi_video():
        drv.get(c["baza"] + c["stranitsi"]["video"])
        proverki.chakai(drv, "return document.readyState==='complete'", 40)
        time.sleep(3)
        drv.execute_script("const b=document.querySelector(arguments[0]); if(b) b.scrollIntoView({block:'center'});", c["selektori"]["pusni"])
        time.sleep(1)

    try:
        zaredi_video()

        def pusk():
            kal = e.kalibriray(c["selektori"]["pusni"], "Пусни")
            r = e.tap_etiket("Пусни")
            if not r:
                return False, "няма видим native бутон с етикет „Пусни“"
            t0 = time.time()
            time.sleep(3)
            e.snimka("pusk-3s")
            ok = proverki.chakai(drv, V + "return !!v && v.currentTime>0.3 && !v.paused", 60)  # native HLS в симулатора тръгва за ~30 с
            st = drv.execute_script(V + "return {m:v.muted, h:v.videoHeight, e:(window.__mrDiag||{}).engine||null}")
            sledi = ("върви след %.1f с" % (time.time() - t0)) if ok else "НЕ тръгна за 60 с"
            return ok, f"докосване на бутона „Пусни“ (по етикет) → {sledi}, {st}, калибриране {kal}"

        zap("пускане", pusk)

        def prev():
            if drv.execute_script(V + "return v.paused"):
                pusni_pak(drv)
            out = []
            for f in (0.5, 0.95):
                t0 = time.time()
                drv.execute_script(V + "v.currentTime=v.duration*arguments[0];", f)
                ok = proverki.chakai(drv, V + "return !v.seeking && v.readyState>=3;", 30, 0.2)
                sek = time.time() - t0
                c0 = drv.execute_script(V + "return v.currentTime")
                time.sleep(2)
                e.snimka(f"prev-{round(f * 100)}")
                c1 = drv.execute_script(V + "return v.currentTime")
                out.append(f"{round(f * 100)}%:" + (f"{sek:.1f}s" if ok and c1 > c0 else "СТОИ"))
            pusni_pak(drv)
            return all("СТОИ" not in x for x in out), " ".join(out)

        zap("превъртане 50%/95%", prev)

        def dvoen():
            if not e.kal:
                return None, "без калибриране (няма бутон „Пусни“) – двойният тап не се пробва"
            if drv.execute_script(V + "return v.paused"):
                pusni_pak(drv)
            t = lambda: drv.execute_script(V + "return [v.currentTime, performance.now()/1000, v.paused?0:v.playbackRate]")
            skok = lambda a_, b: round((b[0] - a_[0]) - (b[1] - a_[1]) * (a_[2] or b[2]), 1)
            r = {}
            zum = []
            for ime, fx in (("дясно", 0.85), ("ляво", 0.15)):
                q = drv.execute_script(RECT, "video")
                a0 = t()
                e.dvoen(q[0] + q[2] * fx, q[1] + q[3] * 0.5)
                time.sleep(0.3)
                e.snimka(f"dvoen-{'d' if fx > 0.5 else 'l'}")
                time.sleep(0.9)
                r[ime] = skok(a0, t())
                zum.append(round(drv.execute_script("return window.visualViewport ? visualViewport.scale : 1"), 2))
            uvelichi = any(z > 1.01 for z in zum)
            taps = drv.execute_script("const d=window.__mrDiag||{}; return d.taps ? JSON.stringify(d.taps).slice(0,200) : null;")  # ако плейърът ги записва
            cyal = drv.execute_script(V + "return !!(document.fullscreenElement||document.webkitFullscreenElement||(v&&v.webkitDisplayingFullscreen));")
            if cyal:  # излизаме, иначе Safari спира JS и следващите проверки висят
                drv.execute_script(V + "try{ if(v.webkitExitFullscreen) v.webkitExitFullscreen(); if(document.exitFullscreen) document.exitFullscreen(); }catch(e){}")
                time.sleep(1.5)
            ok = 12 <= r["дясно"] <= 19 and -19 <= r["ляво"] <= -12 and not uvelichi
            bel = f"истински двоен тап: дясно {r['дясно']:+} с, ляво {r['ляво']:+} с; мащаб на страницата след тапа {zum}; цял екран: {cyal}; __mrDiag.taps: {taps}"
            ok = ok and not cyal
            if uvelichi:
                bel += " – СТРАНИЦАТА СЕ УВЕЛИЧАВА при двоен тап"
                zaredi_video()  # за следващата проверка – страница без увеличение
                pusni_pak(drv)
            return ok, bel

        zap("двоен тап ±15 с", dvoen)

        def mini():
            drv.execute_script(V + "try{ if(v && v.webkitDisplayingFullscreen) v.webkitExitFullscreen(); }catch(e){} window.scrollTo(0,0);")
            pusni_pak(drv)
            for _ in range(6):
                drv.execute_script("window.scrollBy(0, 300)")
                time.sleep(0.4)
            time.sleep(2.5)
            e.snimka("mini")
            r = drv.execute_script(V + "const q=v.getBoundingClientRect(); return {w:Math.round(q.width),h:Math.round(q.height),l:Math.round(q.left),t:Math.round(q.top),iw:innerWidth,ih:innerHeight,p:v.paused,z:window.visualViewport?visualViewport.scale:1};")
            ok = 50 < r["w"] < r["iw"] * 0.8 and r["t"] > r["ih"] * 0.3 and r["t"] + r["h"] <= r["ih"] + 2 and not r["p"]
            time.sleep(2)
            drv.execute_script("window.scrollTo(0,0)")
            return ok, f"{r['w']}x{r['h']} @{r['l']},{r['t']} (екран {r['iw']}x{r['ih']}, мащаб {r['z']}), {'пауза' if r['p'] else 'върви'}"

        zap("мини-плейър при скрол", mini)

        def riyl():
            drv.get(c["baza"] + c["stranitsi"].get("marbiton", "/marbiton"))
            if not proverki.chakai(drv, "return !!document.querySelector('[data-mr-clip-box]')", 25):
                return False, "няма рийл в MarbiTon"
            time.sleep(2)
            r = drv.execute_script("const b=document.querySelector('[data-mr-clip-box]').getBoundingClientRect(); return [+(b.width/b.height).toFixed(4), Math.round(b.top), Math.round(b.bottom), innerHeight];")
            lab = "const b=document.querySelector(\"[data-mr-clip-box] button[aria-label*='звука']\"); return b ? b.getAttribute('aria-label') : null;"
            a1 = drv.execute_script(lab)
            e.snimka("riyl")
            t = e.tap_etiket("звука")
            time.sleep(1)
            e.snimka("riyl-zvuk")
            a2 = drv.execute_script(lab)
            drv.execute_script("const f=document.querySelector('[data-mr-feed]'); if(f) f.scrollBy(0, f.clientHeight); else window.scrollBy(0, innerHeight*0.9);")  # следващият рийл (за кадрите)
            time.sleep(3)
            smeni = bool(t) and a1 is not None and a2 is not None and a1 != a2
            ok = abs(r[0] - 9 / 16) < 0.012 and r[2] <= r[3] + 1 and smeni
            sv = "сменя се" if smeni else ("няма native бутон" if not t else "НЕ се сменя")
            return ok, f"пропорция {r[0]} (цел 0.5625), кадър {r[1]}..{r[2]} от {r[3]}, звук с истинско докосване: {sv}"

        zap("рийл 9:16", riyl)
    finally:
        try:
            drv.quit()
        except Exception:
            pass
    os.makedirs(os.path.join(KOREN, "izhod"), exist_ok=True)
    with open(os.path.join(KOREN, "izhod", "rachna.json"), "w", encoding="utf-8") as f:
        json.dump({"rezhim": "rachna-ios", "nachalo": round(t_start, 2), "rezultati": rez}, f, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
