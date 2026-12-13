"""Кадри от екрана на iPhone симулатора: rachna_iphone.py ги снима през XCUITest (Ekran.snimka) в /tmp/kadri
(simctl screenshot/recordVideo в GitHub VM спират, щом WDA тръгне). Тук: смаляване (sips) и архив izhod/kadri.tar
(име = време в ms + стъпка → съвпада с „ot“/„do“ в rachna.json). Архивът се криптира отделно (kriptirai.py).

  python testove/kadri.py <UDID> start | stop
"""
import os
import subprocess
import sys
import tarfile

KOREN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PAPKA = "/tmp/kadri"


def priklyuchi():
    kadri = sorted(f for f in os.listdir(PAPKA) if f.endswith(".png")) if os.path.isdir(PAPKA) else []
    gotovi = []
    for f in kadri:  # PNG → JPEG, 900 px по дългата страна, качество 60
        src = os.path.join(PAPKA, f)
        dst = src[:-4] + ".jpg"
        subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "60", "-Z", "900", src, "--out", dst], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if os.path.exists(dst):
            gotovi.append(dst)
    os.makedirs(os.path.join(KOREN, "izhod"), exist_ok=True)
    with tarfile.open(os.path.join(KOREN, "izhod", "kadri.tar"), "w") as t:
        for f in gotovi:
            t.add(f, arcname=os.path.basename(f))
    print(f"кадри: {len(gotovi)}")


if __name__ == "__main__":
    if sys.argv[2] == "start":
        os.makedirs(PAPKA, exist_ok=True)
    else:
        priklyuchi()
