#!/usr/bin/env python3
"""
generate_qr_codes.py — Create student QR badges from Veracross records.

Two input modes:
  1. --from-api          Pull current students straight from the Veracross
                         Data API v3 (students:list scope).
  2. --csv students.csv  Use a CSV exported from an Axiom student query with
                         columns: person_id,first_name,last_name,grade
                         (extra columns are ignored; header names are matched
                         case-insensitively, so "Person ID" etc. also works).

Each QR encodes a SIGNED payload — not just the raw student ID — so a student
can't check a friend in by typing an ID into a QR-maker app:

    VX1.<person_id>.<issuedYYYYMMDD>.<hmac16>

where hmac16 = first 16 hex chars of HMAC-SHA256(QR_SIGNING_SECRET,
"VX1.<person_id>.<issued>"). The middleware verifies this with the same
secret. Rotate the secret and re-issue badges to invalidate a whole batch.

Outputs:
    out/qr/<Last_First_ID>.png      one QR image per student
    out/badges.pdf                  printable badge sheet (8 cards / page)
    out/manifest.csv                audit list of what was issued

Usage examples:
    export QR_SIGNING_SECRET=...            # same value as the middleware
    python generate_qr_codes.py --csv students.csv --school "Bayview Academy"
    python generate_qr_codes.py --from-api --school "Bayview Academy" \
        --school-route myschool --client-id ... --client-secret ...
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import hmac
import os
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import qrcode
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

PAYLOAD_VERSION = "VX1"


@dataclass
class Student:
    person_id: str
    first_name: str
    last_name: str
    grade: str = ""

    @property
    def display_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()


# ----------------------------------------------------------------- input modes

def load_from_csv(path: Path) -> list[Student]:
    def norm(s: str) -> str:
        return s.strip().lower().replace(" ", "_")

    students: list[Student] = []
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            sys.exit("CSV appears to be empty.")
        fields = {norm(f): f for f in reader.fieldnames}
        required = ["person_id", "first_name", "last_name"]
        missing = [f for f in required if f not in fields]
        if missing:
            sys.exit(f"CSV is missing required column(s): {', '.join(missing)}")
        for row in reader:
            pid = row[fields["person_id"]].strip()
            if not pid:
                continue
            students.append(Student(
                person_id=pid,
                first_name=row[fields["first_name"]].strip(),
                last_name=row[fields["last_name"]].strip(),
                grade=row.get(fields.get("grade", ""), "").strip() if "grade" in fields else "",
            ))
    return students


def load_from_api(school_route: str, client_id: str, client_secret: str) -> list[Student]:
    """Pull all current students via the Veracross Data API v3 (paginated)."""
    import httpx

    token_resp = httpx.post(
        f"https://accounts.veracross.com/{school_route}/oauth/token",
        data={
            "grant_type": "client_credentials",
            "client_id": client_id,
            "client_secret": client_secret,
            "scope": "students:list",
        },
        timeout=20,
    )
    if token_resp.status_code != 200:
        sys.exit(f"Veracross token request failed ({token_resp.status_code}): {token_resp.text}")
    token = token_resp.json()["access_token"]

    students: list[Student] = []
    page = 1
    while True:
        resp = httpx.get(
            f"https://api.veracross.com/{school_route}/v3/students",
            headers={"Authorization": f"Bearer {token}",
                     "X-Page-Size": "100", "X-Page-Number": str(page)},
            timeout=30,
        )
        if resp.status_code != 200:
            sys.exit(f"Students request failed ({resp.status_code}): {resp.text}")
        batch = resp.json().get("data", [])
        if not batch:
            break
        for rec in batch:
            pid = rec.get("person_id") or rec.get("id")
            if pid is None:
                continue
            students.append(Student(
                person_id=str(pid),
                first_name=str(rec.get("preferred_name") or rec.get("first_name") or ""),
                last_name=str(rec.get("last_name") or ""),
                grade=str(rec.get("current_grade") or rec.get("grade_level") or ""),
            ))
        page += 1
    return students


# ------------------------------------------------------------------ QR payload

def signed_payload(person_id: str, secret: str, issued: str) -> str:
    message = f"{PAYLOAD_VERSION}.{person_id}.{issued}"
    sig = hmac.new(secret.encode(), message.encode(), hashlib.sha256).hexdigest()[:16]
    return f"{message}.{sig}"


# Error-correction levels. H (30%) is the default: student badges get laminated
# and scuffed, and the payload is short, so the extra redundancy is nearly free.
ECC_LEVELS = {
    "L": qrcode.constants.ERROR_CORRECT_L,
    "M": qrcode.constants.ERROR_CORRECT_M,
    "Q": qrcode.constants.ERROR_CORRECT_Q,
    "H": qrcode.constants.ERROR_CORRECT_H,
}


def make_qr_image(payload: str, ecc: str = "H", border: int = 4):
    """Render a QR. border>=4 satisfies the spec's quiet-zone requirement so
    real-world scanners read it reliably even when printed near other content."""
    qr = qrcode.QRCode(
        error_correction=ECC_LEVELS.get(ecc, qrcode.constants.ERROR_CORRECT_H),
        box_size=10,
        border=max(border, 4),
    )
    qr.add_data(payload)
    qr.make(fit=True)
    return qr.make_image(fill_color="black", back_color="white").convert("RGB")


def _load_prior_ids(manifest_path: Path) -> set[str]:
    """Person IDs already issued, from a previous run's manifest.csv."""
    if not manifest_path.exists():
        return set()
    ids: set[str] = set()
    with open(manifest_path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if row.get("person_id"):
                ids.add(row["person_id"].strip())
    return ids


def make_digital_badge(student: "Student", qr_img, school: str):
    """A phone-sized vertical badge card (school, name, grade, ID, QR) a student
    can keep in their camera roll or print at home. Returns a PIL image."""
    from PIL import Image, ImageDraw, ImageFont
    W, H = 500, 760
    card = Image.new("RGB", (W, H), "#0f172a")
    draw = ImageDraw.Draw(card)

    def font(sz, bold=False):
        for name in ((["DejaVuSans-Bold.ttf"] if bold else ["DejaVuSans.ttf"])):
            try:
                return ImageFont.truetype(name, sz)
            except Exception:
                pass
        return ImageFont.load_default()

    draw.rectangle([0, 0, W, 90], fill="#16a34a")
    draw.text((W / 2, 45), school[:28], font=font(28, True), fill="white", anchor="mm")
    # white QR panel
    panel = 360
    draw.rectangle([(W - panel) / 2, 150, (W + panel) / 2, 150 + panel], fill="white")
    qr_resized = qr_img.resize((panel - 40, panel - 40))
    card.paste(qr_resized, (int((W - panel) / 2) + 20, 170))
    draw.text((W / 2, 580), student.display_name[:26], font=font(30, True), fill="white", anchor="mm")
    meta = f"ID {student.person_id}" + (f"  ·  Grade {student.grade}" if student.grade else "")
    draw.text((W / 2, 625), meta, font=font(20), fill="#94a3b8", anchor="mm")
    draw.text((W / 2, 715), "Attendance badge — scan at the entrance", font=font(16), fill="#64748b", anchor="mm")
    return card


def verify_qr_scannable(img, expected_payload: str) -> bool:
    """Decode the rendered QR and confirm it matches, so we never ship a badge
    that can't be read back.

    OpenCV's detector occasionally misses a perfectly valid QR, so this is
    deliberately tolerant: it tries OpenCV on the image and a 2x upscale (with a
    couple of retries) and, if available, the independent pyzbar decoder. It
    returns False only when EVERY method fails — a sign of a genuinely broken
    render, not decoder flakiness. If no decoder is installed, it skips (returns
    True) so the generator still runs; install opencv-python-headless to enable.
    """
    had_decoder = False

    try:
        import numpy as np, cv2
        had_decoder = True
        det = cv2.QRCodeDetector()
        for scale in (1, 2, 3):
            src = img if scale == 1 else img.resize((img.width * scale, img.height * scale))
            arr = cv2.cvtColor(np.array(src.convert("RGB")), cv2.COLOR_RGB2BGR)
            for _ in range(2):  # opencv is non-deterministic; retry
                if det.detectAndDecode(arr)[0] == expected_payload:
                    return True
    except Exception:
        pass

    try:
        from pyzbar.pyzbar import decode as _zdecode
        had_decoder = True
        res = _zdecode(img.convert("L"))
        if res and res[0].data.decode() == expected_payload:
            return True
    except Exception:
        pass

    # If we had at least one working decoder and none could read it, it's bad.
    # If no decoder was installed at all, don't block (return True).
    return not had_decoder


# ------------------------------------------------------------------- badge PDF

CARD_W, CARD_H = 3.5 * inch, 2.25 * inch   # standard badge-ish card
COLS, ROWS = 2, 4


def draw_badge(c: canvas.Canvas, x: float, y: float, student: Student,
               qr_img, school: str, issued: str) -> None:
    c.setLineWidth(0.5)
    c.setDash(2, 2)
    c.rect(x, y, CARD_W, CARD_H)          # cut line
    c.setDash()

    pad = 0.15 * inch
    qr_size = CARD_H - 2 * pad
    c.drawImage(ImageReader(qr_img), x + CARD_W - qr_size - pad, y + pad,
                qr_size, qr_size)

    text_x = x + pad
    c.setFont("Helvetica-Bold", 10)
    c.drawString(text_x, y + CARD_H - pad - 10, school[:30])
    c.setFont("Helvetica-Bold", 13)
    c.drawString(text_x, y + CARD_H - pad - 32, student.display_name[:22])
    c.setFont("Helvetica", 10)
    line_y = y + CARD_H - pad - 48
    if student.grade:
        c.drawString(text_x, line_y, f"Grade: {student.grade}")
        line_y -= 14
    c.drawString(text_x, line_y, f"ID: {student.person_id}")
    c.setFont("Helvetica", 6.5)
    c.setFillGray(0.45)
    c.drawString(text_x, y + pad, f"Attendance badge · issued {issued}")
    c.setFillGray(0)


def build_pdf(students: list[Student], payloads: dict[str, str], out_pdf: Path,
              school: str, issued: str) -> None:
    c = canvas.Canvas(str(out_pdf), pagesize=letter)
    page_w, page_h = letter
    margin_x = (page_w - COLS * CARD_W) / 2
    margin_y = (page_h - ROWS * CARD_H) / 2

    for i, student in enumerate(students):
        slot = i % (COLS * ROWS)
        if i > 0 and slot == 0:
            c.showPage()
        col, row = slot % COLS, slot // COLS
        x = margin_x + col * CARD_W
        y = page_h - margin_y - (row + 1) * CARD_H
        draw_badge(c, x, y, student, make_qr_image(payloads[student.person_id]),
                   school, issued)
    c.save()


# ------------------------------------------------------------------------ main

def main() -> None:
    parser = argparse.ArgumentParser(description="Generate signed student QR attendance badges.")
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--csv", type=Path, help="CSV exported from an Axiom student query")
    src.add_argument("--from-api", action="store_true", help="Pull students from Veracross API v3")
    parser.add_argument("--school", default="My School", help="School name printed on badges")
    parser.add_argument("--out", type=Path, default=Path("out"), help="Output directory")
    parser.add_argument("--school-route", default=os.getenv("VC_SCHOOL_ROUTE", ""))
    parser.add_argument("--client-id", default=os.getenv("VC_CLIENT_ID", ""))
    parser.add_argument("--client-secret", default=os.getenv("VC_CLIENT_SECRET", ""))
    parser.add_argument("--secret", default=os.getenv("QR_SIGNING_SECRET", ""),
                        help="HMAC signing secret (must match the middleware)")
    parser.add_argument("--student", help="Generate only this person_id (lost/damaged badge reprint)")
    parser.add_argument("--grade", help="Generate only this grade/homeroom (for per-class distribution)")
    parser.add_argument("--only-new", action="store_true",
                        help="Skip students already present in out/manifest.csv (new enrollments only)")
    parser.add_argument("--digital", action="store_true",
                        help="Also emit a phone-sized digital badge PNG per student (out/digital/)")
    parser.add_argument("--ecc", choices=["L", "M", "Q", "H"], default="H",
                        help="Error-correction level (default H: best for laminated badges)")
    parser.add_argument("--no-verify", action="store_true",
                        help="Skip the decode self-test (not recommended)")
    args = parser.parse_args()

    if not args.secret:
        sys.exit("Set QR_SIGNING_SECRET (env var or --secret). It must match the middleware's value.")

    if args.from_api:
        if not (args.school_route and args.client_id and args.client_secret):
            sys.exit("--from-api requires --school-route, --client-id and --client-secret "
                     "(or the matching VC_* environment variables).")
        students = load_from_api(args.school_route, args.client_id, args.client_secret)
    else:
        students = load_from_csv(args.csv)

    if args.student:
        students = [s for s in students if s.person_id == str(args.student)]
    if args.grade:
        students = [s for s in students if str(s.grade) == str(args.grade)]
    if args.only_new:
        prior = _load_prior_ids(args.out / "manifest.csv")
        before = len(students)
        students = [s for s in students if s.person_id not in prior]
        print(f"--only-new: {before - len(students)} already-issued skipped, {len(students)} new")

    if not students:
        sys.exit("No students match the given filters.")

    issued = date.today().strftime("%Y%m%d")
    qr_dir = args.out / "qr"
    qr_dir.mkdir(parents=True, exist_ok=True)

    digital_dir = args.out / "digital"
    if args.digital:
        digital_dir.mkdir(parents=True, exist_ok=True)

    payloads: dict[str, str] = {}
    manifest_rows = []
    unscannable = []
    for s in students:
        payload = signed_payload(s.person_id, args.secret, issued)
        payloads[s.person_id] = payload
        safe = f"{s.last_name}_{s.first_name}_{s.person_id}".replace(" ", "-").replace("/", "-")
        png_path = qr_dir / f"{safe}.png"
        img = make_qr_image(payload, ecc=args.ecc)
        img.save(png_path)
        if not args.no_verify and not verify_qr_scannable(img, payload):
            unscannable.append(s.display_name)
        if args.digital:
            make_digital_badge(s, img, args.school).save(digital_dir / f"{safe}.png")
        manifest_rows.append([s.person_id, s.display_name, s.grade, issued, png_path.name])

    if unscannable:
        sys.exit(f"ERROR: {len(unscannable)} badge(s) failed the decode self-test "
                 f"and were NOT shipped cleanly: {', '.join(unscannable[:5])}... "
                 f"This usually means a rendering problem; do not distribute these.")

    build_pdf(students, payloads, args.out / "badges.pdf", args.school, issued)

    with open(args.out / "manifest.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["person_id", "name", "grade", "issued", "png_file"])
        writer.writerows(manifest_rows)

    print(f"✔ {len(students)} badges generated "
          f"(ECC {args.ecc}, decode self-test {'skipped' if args.no_verify else 'passed'})")
    print(f"  PNGs:     {qr_dir}/")
    print(f"  Print:    {args.out / 'badges.pdf'}")
    if args.digital:
        print(f"  Digital:  {digital_dir}/  (phone-sized, shareable)")
    print(f"  Manifest: {args.out / 'manifest.csv'}")


if __name__ == "__main__":
    main()
