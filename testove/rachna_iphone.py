"""Ръчна проверка на iPhone в симулатора (вместо истински телефон) – 5 точки, с истински докосвания (XCUITest, не JS):
пускане, превъртане 50%/95%, мини-плейър при скрол, двоен тап ±15 с, рийл 9:16.
Екранът се записва от работния процес (xcrun simctl io recordVideo); записът се КРИПТИРА (testove/kriptirai.py) преди да
напусне машината – хранилището е публично, а на записа има съдържание на сайта. Тук – само числа в izhod/rachna.json.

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
V = "const v=document.querySelector('video');"


def pusni_pak(drv):
    """Връща на 40% и пуска пак (след 95% видеото свършва). Ако iOS откаже пускане със звук без ново докосване – беззвучно."""
    drv.execute_script(V + "v.currentTime=v.duration*0.4; if(v.paused){v.play().catch(()=>{});}")
    if not proverki.chakai(drv, V + "return !v.paused", 3):
        drv.execute_script(V + "v.muted=true; v.play().catch(()=>{});")
        proverki.chakai(drv, V + "return !v.paused", 5)
    time.sleep(1)


class Ekran:
    """Превръща координати от страницата (CSS px) в точки на екрана на симулатора – през рамката на уеб изгледа."""

    def __init__(self, drv):
        self.drv = drv
        w = drv.current_context
        if not (w and str(w).startswith("WEBVIEW")):
            w = next((x for x in drv.contexts if str(x).startswith("WEBVIEW")), w)
        self.web = w
        self.wv = None

    def _ramka(self):
        from appium.webdriver.common.appiumby import AppiumBy

        self.drv.switch_to.context("NATIVE_APP")
        try:
            self.wv = self.drv.find_element(AppiumBy.CLASS_NAME, "XCUIElementTypeWebView").rect
        finally:
            self.drv.switch_to.context(self.web)

    def tochka(self, x, y):
        self._ramka()  # всеки път наново – лентата с адреса на Safari се свива при скрол
        iw, ih = self.drv.execute_script("return [innerWidth, innerHeight]")
        return {"x": round(self.wv["x"] + x * self.wv["width"] / iw), "y": round(self.wv["y"] + y * self.wv["height"] / ih)}

    def tap(self, x, y):
        self.drv.execute_script("mobile: tap", self.tochka(x, y))

    def dvoen(self, x, y):
        self.drv.execute_script("mobile: doubleTap", self.tochka(x, y))

    def element(self, sel, fx=0.5, fy=0.5):
        r = self.drv.execute_script(
            "const e=document.querySelector(arguments[0]); if(!e) return null; e.scrollIntoView({block:'center'});"
            " const q=e.getBoundingClientRect(); return [q.left,q.top,q.width,q.height];", sel)
        if not r:
            return None
        time.sleep(0.6)
        r = self.drv.execute_script("const q=document.querySelector(arguments[0]).getBoundingClientRect(); return [q.left,q.top,q.width,q.height];", sel)
        return r[0] + r[2] * fx, r[1] + r[3] * fy


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--udid", required=True)
    ap.add_argument("--ime", default="iPhone симулатор")
    a = ap.parse_args()
    c = proverki.zaredi_config()
    rez = []

    def zap(ime, fn):
        t0 = time.time()
        try:
            ok, bel = fn()
        except Exception as e:
            ok, bel = False, "грешка: " + str(e).split("\n")[0][:160]
        rez.append({"ustroystvo": a.ime, "proverka": "ръчно: " + ime, "ok": ok, "belezhka": bel, "sek": round(time.time() - t0, 1)})
        print(f"[{a.ime}] ръчно: {ime}: {'OK' if ok else ('н/п' if ok is None else 'ПРОБЛЕМ')} – {bel}", flush=True)
        time.sleep(1.5)  # пауза, за да се вижда на записа

    drv, _ = drayver_ios(a.udid, a.ime)
    e = Ekran(drv)
    try:
        drv.get(c["baza"] + c["stranitsi"]["video"])
        proverki.chakai(drv, "return document.readyState==='complete'", 40)
        time.sleep(3)

        def pusk():
            p = e.element(c["selektori"]["pusni"])
            if not p:
                return False, "няма бутон „Пусни“"
            e.tap(*p)
            t0 = time.time()
            ok = proverki.chakai(drv, V + "return !!v && v.currentTime>0.3 && !v.paused", 30)
            st = drv.execute_script(V + "return {m:v.muted, h:v.videoHeight, e:(window.__mrDiag||{}).engine||null}")
            return ok, f"истинско докосване на „Пусни“ → върви след {time.time() - t0:.1f} с, {st}"

        zap("пускане", pusk)

        def prev():
            out = []
            for f in (0.5, 0.95):
                drv.execute_script(V + "v.currentTime=v.duration*arguments[0];", f)
                ok = proverki.chakai(drv, V + "return !v.seeking && v.readyState>=3;", 30, 0.2)
                c0 = drv.execute_script(V + "return v.currentTime")
                time.sleep(2)
                c1 = drv.execute_script(V + "return v.currentTime")
                out.append(f"{round(f * 100)}%:" + ("върви" if ok and c1 > c0 else "СТОИ"))
            pusni_pak(drv)
            return all("СТОИ" not in x for x in out), " ".join(out)

        zap("превъртане 50%/95%", prev)

        def dvoen():
            t = lambda: drv.execute_script(V + "return [v.currentTime, performance.now()/1000, v.paused?0:v.playbackRate]")
            skok = lambda a_, b: round((b[0] - a_[0]) - (b[1] - a_[1]) * (a_[2] or b[2]), 1)
            r = {}
            for ime, fx in (("дясно", 0.85), ("ляво", 0.15)):
                p = e.element("video", fx, 0.5)
                a0 = t()
                e.dvoen(*p)
                time.sleep(1.2)
                r[ime] = skok(a0, t())
            ok = 12 <= r["дясно"] <= 19 and -19 <= r["ляво"] <= -12
            return ok, f"истински двоен тап: дясно {r['дясно']:+} с, ляво {r['ляво']:+} с"

        zap("двоен тап ±15 с", dvoen)

        def mini():
            drv.execute_script("window.scrollTo(0,0)")
            pusni_pak(drv)
            for _ in range(6):
                drv.execute_script("window.scrollBy(0, 300)")
                time.sleep(0.4)
            time.sleep(2.5)
            r = drv.execute_script(V + "const q=v.getBoundingClientRect(); return {w:Math.round(q.width),h:Math.round(q.height),l:Math.round(q.left),t:Math.round(q.top),iw:innerWidth,ih:innerHeight,p:v.paused};")
            ok = 50 < r["w"] < r["iw"] * 0.75 and r["t"] > r["ih"] * 0.3 and r["t"] + r["h"] <= r["ih"] + 2 and not r["p"]
            time.sleep(2)
            drv.execute_script("window.scrollTo(0,0)")
            return ok, f"{r['w']}x{r['h']} @{r['l']},{r['t']} (екран {r['iw']}x{r['ih']}), {'пауза' if r['p'] else 'върви'}"

        zap("мини-плейър при скрол", mini)

        def riyl():
            drv.get(c["baza"] + c["stranitsi"].get("marbiton", "/marbiton"))
            if not proverki.chakai(drv, "return !!document.querySelector('[data-mr-clip-box]')", 25):
                return False, "няма рийл в MarbiTon"
            time.sleep(2)
            r = drv.execute_script("const b=document.querySelector('[data-mr-clip-box]').getBoundingClientRect(); return [+(b.width/b.height).toFixed(4), Math.round(b.top), Math.round(b.bottom), innerHeight];")
            z = e.element("[data-mr-clip-box] button[aria-label*='звука']")
            a1 = drv.execute_script("return document.querySelector(\"[data-mr-clip-box] button[aria-label*='звука']\").getAttribute('aria-label')")
            e.tap(*z)
            time.sleep(1)
            a2 = drv.execute_script("return document.querySelector(\"[data-mr-clip-box] button[aria-label*='звука']\").getAttribute('aria-label')")
            drv.execute_script("window.scrollBy(0, innerHeight*0.9)")  # следващият рийл (за записа)
            time.sleep(3)
            ok = abs(r[0] - 9 / 16) < 0.012 and r[2] <= r[3] + 1 and a1 != a2
            return ok, f"пропорция {r[0]} (цел 0.5625), кадър {r[1]}..{r[2]} от {r[3]}, звук с истинско докосване {a1 != a2}"

        zap("рийл 9:16", riyl)
    finally:
        try:
            drv.quit()
        except Exception:
            pass
    os.makedirs(os.path.join(KOREN, "izhod"), exist_ok=True)
    with open(os.path.join(KOREN, "izhod", "rachna.json"), "w", encoding="utf-8") as f:
        json.dump({"rezhim": "rachna-ios", "rezultati": rez}, f, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
