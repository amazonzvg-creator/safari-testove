"""Криптира файл (записа от симулатора) с публичния ключ от kluch/zapis-pub.pem: случаен AES-256-GCM ключ,
криптиран с RSA-OAEP. Частният ключ НЕ е в хранилището (пази се при проверяващия). Изход: <файл>.enc
Формат: 2 байта дължина на криптирания ключ | криптиран ключ | 12 байта nonce | шифротекст+tag.

  python testove/kriptirai.py izhod/iphone.mp4 zapis/iphone.mp4.enc
"""
import os
import sys

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

KOREN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def main(vhod, izhod):
    with open(os.path.join(KOREN, "kluch", "zapis-pub.pem"), "rb") as f:
        pub = serialization.load_pem_public_key(f.read())
    k = AESGCM.generate_key(bit_length=256)
    n = os.urandom(12)
    with open(vhod, "rb") as f:
        ct = AESGCM(k).encrypt(n, f.read(), None)
    ek = pub.encrypt(k, padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None))
    os.makedirs(os.path.dirname(os.path.abspath(izhod)), exist_ok=True)
    with open(izhod, "wb") as f:
        f.write(len(ek).to_bytes(2, "big") + ek + n + ct)
    print(f"криптирано: {os.path.getsize(izhod)} байта")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
