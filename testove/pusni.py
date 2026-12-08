"""Пуска проверките в истински Safari за Mac (safaridriver) или в мобилен Safari на iPhone симулатор (Appium).

  python testove/pusni.py --rezhim mac
  python testove/pusni.py --rezhim ios --udid <UDID>
Резултатът: izhod/<rezhim>.json + снимки в izhod/<rezhim>/
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import proverki  # noqa: E402

KOREN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def drayver_mac():
    from selenium import webdriver

    opt = webdriver.SafariOptions()
    drv = webdriver.Safari(options=opt)
    drv.set_window_rect(0, 0, 1440, 900)
    return drv, "Safari Mac"


def drayver_ios(udid, ime_ustr):
    from appium import webdriver
    from appium.options.ios import XCUITestOptions

    o = XCUITestOptions()
    o.platform_name = "iOS"
    o.automation_name = "XCUITest"
    o.browser_name = "Safari"
    o.udid = udid
    o.device_name = ime_ustr
    o.new_command_timeout = 300
    o.set_capability("appium:wdaLaunchTimeout", 240000)
    o.set_capability("appium:wdaConnectionTimeout", 240000)
    o.set_capability("appium:safariInitialUrl", "about:blank")
    o.set_capability("appium:safariAllowPopups", True)
    o.set_capability("appium:showSafariConsoleLog", True)  # за диагностика на грешки в страницата
    # На по-бавните macOS машини първото пускане (строеж на WebDriverAgent) понякога къса връзката –
    # до 3 опита; ако Appium е паднал, се пуска наново.
    import subprocess
    import urllib.request

    posledna = None
    for opit in range(1, 4):
        try:
            urllib.request.urlopen("http://127.0.0.1:4723/status", timeout=5).read()
        except Exception:
            print(f"Appium не отговаря – пускам го наново (опит {opit})", flush=True)
            subprocess.Popen(["appium", "--log-level", "warn"], stdout=open("/tmp/appium.log", "a"), stderr=subprocess.STDOUT)
            for _ in range(60):
                try:
                    urllib.request.urlopen("http://127.0.0.1:4723/status", timeout=2).read()
                    break
                except Exception:
                    time.sleep(1)
        try:
            drv = webdriver.Remote("http://127.0.0.1:4723", options=o)
            return drv, ime_ustr
        except Exception as e:
            posledna = e
            print(f"Сесия с iPhone: опит {opit} неуспешен – {str(e).splitlines()[0][:150]}", flush=True)
            time.sleep(20)
    raise posledna


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rezhim", choices=["mac", "ios"], required=True)
    ap.add_argument("--udid", default="")
    ap.add_argument("--ime", default="iPhone симулатор")
    a = ap.parse_args()

    c = proverki.zaredi_config()
    papka = os.path.join(KOREN, "izhod", a.rezhim)
    t0 = time.time()
    drv = None
    rez = []
    try:
        drv, ustr = drayver_mac() if a.rezhim == "mac" else drayver_ios(a.udid, a.ime)
        rez = proverki.pusni_vsichko(drv, c, ustr, papka, sensoren=(a.rezhim == "ios"))
    except Exception as e:
        rez.append({"ustroystvo": a.rezhim, "proverka": "пускане на браузъра", "ok": False, "belezhka": str(e).split("\n")[0][:200], "sek": 0})
        print("ГРЕШКА при пускане:", str(e).split("\n")[0][:200], flush=True)
    finally:
        if drv:
            try:
                drv.quit()
            except Exception:
                pass
    os.makedirs(os.path.join(KOREN, "izhod"), exist_ok=True)
    with open(os.path.join(KOREN, "izhod", a.rezhim + ".json"), "w", encoding="utf-8") as f:
        json.dump({"rezhim": a.rezhim, "sek": round(time.time() - t0), "rezultati": rez}, f, ensure_ascii=False, indent=1)
    # кодът на изхода не спира работния процес – обобщението решава
    return 0


if __name__ == "__main__":
    sys.exit(main())
