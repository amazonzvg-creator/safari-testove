"""Кадри от екрана на симулатора (simctl io screenshot) докато го има файлът-спирачка; после ги смалява (sips) и ги
архивира в izhod/kadri.tar (име = време в ms → съвпада с „ot“/„do“ в rachna.json). Записът с recordVideo в GitHub VM
дава само 2 кадъра – затова снимки. Архивът се криптира отделно (kriptirai.py) – има съдържание на сайта.

  python testove/kadri.py <UDID> start | stop
"""
import os
import subprocess
import sys
import tarfile
import time

KOREN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PAPKA = "/tmp/kadri"
SPRI = "/tmp/kadri.spri"


def snimai(udid):
    os.makedirs(PAPKA, exist_ok=True)
    kray = time.time() + 40 * 60  # предпазител
    while not os.path.exists(SPRI) and time.time() < kray:
        ime = os.path.join(PAPKA, f"{int(time.time() * 1000)}.jpg")
        subprocess.run(["xcrun", "simctl", "io", udid, "screenshot", "--type=jpeg", ime], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.3)


def priklyuchi():
    open(SPRI, "w").close()
    time.sleep(3)
    kadri = sorted(f for f in os.listdir(PAPKA) if f.endswith(".jpg")) if os.path.isdir(PAPKA) else []
    for f in kadri:  # 900 px по дългата страна, качество 60
        subprocess.run(["sips", "-Z", "900", "-s", "formatOptions", "60", os.path.join(PAPKA, f)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    os.makedirs(os.path.join(KOREN, "izhod"), exist_ok=True)
    with tarfile.open(os.path.join(KOREN, "izhod", "kadri.tar"), "w") as t:
        for f in kadri:
            t.add(os.path.join(PAPKA, f), arcname=f)
    print(f"кадри: {len(kadri)}")


if __name__ == "__main__":
    if sys.argv[2] == "start":
        snimai(sys.argv[1])
    else:
        priklyuchi()
