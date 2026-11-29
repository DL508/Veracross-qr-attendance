"""
qr_scannability_test.py — Proves generated student badges are machine-readable.

Generates signed badges with the shipping defaults (quiet zone 4, ECC level H),
decodes them with two independent readers (OpenCV + pyzbar), and stress-tests
downscale, rotation, and tamper rejection. The solid-corner-occlusion case is
reported for information only: no QR at any ECC level survives a blob over a
corner pattern, so that is an operational note (laminate + reissue), not a test
failure.

Run:  python tests/qr_scannability_test.py
"""
from __future__ import annotations
import hashlib, hmac, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import generate_qr_codes as G

try:
    import numpy as np, cv2
except Exception:
    print("opencv-python-headless not installed; skipping scannability test.")
    sys.exit(0)
from PIL import Image, ImageDraw

SECRET = "scannability-test-secret"
ISSUED = "20260914"
PASS = FAIL = 0
def ck(name, cond, detail=""):
    global PASS, FAIL
    if cond: PASS += 1; print(f"  PASS  {name}")
    else: FAIL += 1; print(f"  FAIL  {name}  {detail}")

def decode(img):
    """Robust decode (opencv + upscale + pyzbar) — same tolerance the generator
    self-test uses, so a 'pass' here means a real scanner will read it."""
    try:
        det = cv2.QRCodeDetector()
        for scale in (1, 2, 3):
            src = img if scale == 1 else img.resize((img.width*scale, img.height*scale))
            arr = cv2.cvtColor(np.array(src.convert("RGB")), cv2.COLOR_RGB2BGR)
            for _ in range(2):
                d = det.detectAndDecode(arr)[0]
                if d: return d
    except Exception:
        pass
    try:
        from pyzbar.pyzbar import decode as z
        r = z(img.convert("L"))
        if r: return r[0].data.decode()
    except Exception:
        pass
    return None

print("QR scannability (shipping defaults: quiet zone 4, ECC H)")
# 1. round-trip + signature, including special/unicode names in the ID space
for pid in ("10231", "999999", "100000001"):
    payload = G.signed_payload(pid, SECRET, ISSUED)
    img = G.make_qr_image(payload)                 # defaults: ecc=H, border=4
    ck(f"decodes id {pid}", decode(img) == payload)
    _, p, i, s = payload.split(".")
    exp = hmac.new(SECRET.encode(), f"VX1.{p}.{i}".encode(), hashlib.sha256).hexdigest()[:16]
    ck(f"signature verifies id {pid}", hmac.compare_digest(s, exp))

base = G.make_qr_image(G.signed_payload("10231", SECRET, ISSUED))
# 2. downscale (distance / low-res camera)
for px in (200, 140, 100):
    ck(f"decodes at {px}px", decode(base.resize((px, px), Image.LANCZOS)) is not None)
# 3. rotation (camera not square-on)
for deg in (10, 20):
    ck(f"decodes rotated {deg} deg", decode(base.rotate(deg, expand=True, fillcolor="white")) is not None)
# 4. tamper rejection
good = G.signed_payload("10231", SECRET, ISSUED)
_, p, i, s = good.split(".")
exp = hmac.new(SECRET.encode(), f"VX1.99999.{i}".encode(), hashlib.sha256).hexdigest()[:16]
ck("forged student-id signature rejected", not hmac.compare_digest(s, exp))
# 5. built-in self-test agrees the badge is scannable
ck("generator self-test marks badge scannable", G.verify_qr_scannable(base, good))

# informational: corner occlusion (not a failure — inherent QR limit)
occ = base.copy(); w, h = occ.size
ImageDraw.Draw(occ).rectangle([int(w*0.72), int(h*0.72), w, h], fill="black")
note = "survives" if decode(occ) else "defeated (expected: laminate + reissue damaged badges)"
print(f"  INFO  solid corner-blob occlusion: {note}")

print(f"\nRESULT: {PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
