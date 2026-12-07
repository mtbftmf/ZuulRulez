#!/usr/bin/env python3
"""
make-vision-images.py — draws the images for the vision tier of graded-tasks.json into m5/tests/vision/.
The PNGs are committed, so this only needs to run to change them: python3 make-vision-images.py

Scratch copies for a one-off check (nothing in the repo changes): --out DIR writes the images there plus
DIR/graded-tasks.json holding only their tasks; --only picks drawing functions; --scale N draws serial() at N x
(needs --out). Example, the serial label at 2x, then grade it on the live server:
  python3 make-vision-images.py --only serial --scale 2 --out ~/llm-trial/serial-2x
  llm-compare.py grade --tasks ~/llm-trial/serial-2x/graded-tasks.json --tier vision --label serial-2x ...
Needs Pillow and the DejaVu fonts (pip install pillow; on macOS pass --font-dir to a folder holding
DejaVuSans.ttf, DejaVuSans-Bold.ttf and DejaVuSansMono.ttf). Everything is drawn from fixed values,
so the answers in graded-tasks.json stay true; print_answers() lists them for a check after a change.
"""
import argparse, json, math, os, random
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.realpath(__file__))
OUT = os.path.join(HERE, "vision")
FONT_DIR = "/usr/share/fonts/truetype/dejavu"
SCALE = 1                                                    # serial() only; set by --scale
INK, GRID, BG = (30, 30, 30), (215, 215, 215), (255, 255, 255)
BLUE, RED, GREEN, ORANGE, PURPLE, GREY = (52, 101, 164), (204, 51, 51), (60, 150, 70), (230, 140, 30), (130, 80, 160), (120, 120, 120)


def font(size, kind="sans"):
    name = {"sans": "DejaVuSans.ttf", "bold": "DejaVuSans-Bold.ttf", "mono": "DejaVuSansMono.ttf"}[kind]
    return ImageFont.truetype(os.path.join(FONT_DIR, name), size)


def save(img, name):
    img.convert("P", palette=Image.ADAPTIVE, colors=64).save(os.path.join(OUT, name), optimize=True)


def centred(d, xy, text, f, fill=INK):
    w = d.textlength(text, font=f)
    d.text((xy[0] - w / 2, xy[1]), text, font=f, fill=fill)


# ---------------------------------------------------------------- charts

def bar_chart():
    data = [("auth", 34), ("billing", 58), ("search", 71), ("media", 46), ("notify", 22), ("export", 63), ("admin", 15)]
    img = Image.new("RGB", (800, 500), BG); d = ImageDraw.Draw(img)
    centred(d, (400, 16), "Requests per service, last 24 h (thousands)", font(22, "bold"))
    x0, y0, x1, y1 = 80, 70, 770, 430                       # plot box; 0..80 on the y axis
    for v in range(0, 81, 10):
        y = y1 - (y1 - y0) * v / 80
        d.line([(x0, y), (x1, y)], fill=GRID, width=1)
        d.text((x0 - 40, y - 9), f"{v:>2}", font=font(16), fill=INK)
    bw = (x1 - x0) / len(data)
    for i, (name, v) in enumerate(data):
        bx = x0 + i * bw + 14
        d.rectangle([bx, y1 - (y1 - y0) * v / 80, bx + bw - 28, y1], fill=BLUE)
        centred(d, (bx + (bw - 28) / 2, y1 + 10), name, font(17))
    d.line([(x0, y0), (x0, y1), (x1, y1)], fill=INK, width=2)
    save(img, "bar-chart.png")
    return {"vis-bar": "export"}                             # second-most after search


def line_chart():
    months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    vals = [41, 38, 44, 52, 49, 57, 63, 60, 55, 36, 47, 51]   # the lowest is Oct, not Feb
    img = Image.new("RGB", (800, 460), BG); d = ImageDraw.Draw(img)
    centred(d, (400, 14), "Median API latency by month (ms)", font(22, "bold"))
    x0, y0, x1, y1 = 70, 60, 770, 400                        # 30..70 ms
    for v in range(30, 71, 5):
        y = y1 - (y1 - y0) * (v - 30) / 40
        d.line([(x0, y), (x1, y)], fill=GRID)
        d.text((x0 - 36, y - 9), str(v), font=font(15), fill=INK)
    pts = []
    for i, v in enumerate(vals):
        x = x0 + 25 + i * (x1 - x0 - 50) / 11
        pts.append((x, y1 - (y1 - y0) * (v - 30) / 40))
        centred(d, (x, y1 + 10), months[i], font(15))
    d.line(pts, fill=RED, width=3)
    for x, y in pts:
        d.ellipse([x - 5, y - 5, x + 5, y + 5], fill=RED)
    d.line([(x0, y0), (x0, y1), (x1, y1)], fill=INK, width=2)
    save(img, "line-chart.png")
    return {"vis-line": "october"}


# ---------------------------------------------------------------- documents

def invoice():
    rows = [("Cable, USB-C 2 m", 4, 12.50), ("Dock, 8-port", 1, 189.00), ("Adapter, HDMI", 3, 18.75),
            ("Keyboard tray", 2, 64.20), ("Monitor arm", 2, 119.99), ("Labels, roll", 6, 3.40)]
    img = Image.new("RGB", (800, 620), BG); d = ImageDraw.Draw(img)
    d.text((40, 30), "Brightline Office Supply", font=font(26, "bold"), fill=INK)
    d.text((40, 70), "Invoice BL-4471   ·   Date 2026-11-28   ·   Due 2026-12-28", font=font(17), fill=GREY)
    cols = [(40, "Item"), (420, "Qty"), (520, "Unit price"), (680, "Amount")]
    y = 130
    for x, h in cols:
        d.text((x, y), h, font=font(18, "bold"), fill=INK)
    d.line([(40, y + 30), (760, y + 30)], fill=INK, width=2)
    y += 44
    for name, q, p in rows:                                  # the Amount column is left blank on purpose
        d.text((40, y), name, font=font(18), fill=INK)
        d.text((430, y), str(q), font=font(18), fill=INK)
        d.text((520, y), f"{p:,.2f}", font=font(18), fill=INK)
        d.text((680, y), "—", font=font(18), fill=GREY)
        y += 40
    d.line([(40, y), (760, y)], fill=GRID, width=2)
    d.text((40, y + 20), "Amounts and total to be filled in by accounts.", font=font(16), fill=GREY)
    save(img, "invoice.png")
    total = round(sum(q * p for _, q, p in rows), 2)
    return {"vis-invoice": total}


def receipt():
    img = Image.new("RGB", (480, 700), (250, 248, 242)); d = ImageDraw.Draw(img)
    m, b = font(19, "mono"), font(22, "bold")
    centred(d, (240, 30), "CAFE LINDQVIST", b)
    centred(d, (240, 64), "Storgatan 14, Uppsala", font(16, "mono"))
    lines = ["Date: 2026-11-21   14:07", "Receipt no: 08812", "", "Cappuccino         2 x 42.00", "Cardamom bun       1 x 38.00",
             "Sparkling water    1 x 29.00", "", "Subtotal               151.00", "VAT 12%                 18.12",
             "TOTAL SEK              169.12", "", "Card  **** 4417", "Thank you!"]
    y = 120
    for l in lines:
        d.text((40, y), l, font=m, fill=INK)
        y += 34
    save(img, "receipt.png")
    return {"vis-receipt": {"vendor": "Cafe Lindqvist", "date": "2026-11-21", "currency": "SEK", "total": 169.12, "items": 4}}


# ---------------------------------------------------------------- screenshots

def terminal():
    img = Image.new("RGB", (900, 520), (24, 26, 30)); d = ImageDraw.Draw(img)
    m = font(16, "mono")
    out = [("$ python -m pytest tests/ -q", (220, 220, 220)),
           ("........................F.......s..F....", (220, 220, 220)),
           ("", None),
           ("FAILED tests/test_billing.py::test_prorate_leap_year - AssertionError: 29 != 28", (240, 110, 110)),
           ("FAILED tests/test_export.py::test_csv_quoting - AssertionError: '\"a,b\"' != 'a,b'", (240, 110, 110)),
           ("", None),
           ("2 failed, 37 passed, 1 skipped in 4.81s", (240, 200, 90)),
           ("$ git log --oneline -3", (220, 220, 220)),
           ("9c41e2a fix: rounding in invoice totals", (180, 200, 220)),
           ("77b0d13 feat: CSV export for reports", (180, 200, 220)),
           ("e2a9f00 chore: bump pytest to 9.0", (180, 200, 220))]
    y = 20
    for text, col in out:
        if text:
            d.text((20, y), text, font=m, fill=col)
        y += 28
    save(img, "terminal.png")
    return {"vis-terminal": "test_csv_quoting"}             # the test for the feature in commit 77b0d13


def settings():
    img = Image.new("RGB", (640, 560), (242, 242, 245)); d = ImageDraw.Draw(img)
    d.rounded_rectangle([20, 20, 620, 540], 14, fill=BG, outline=(200, 200, 205))
    d.text((50, 40), "Sync settings", font=font(24, "bold"), fill=INK)
    items = [("Sync over cellular", False), ("Back up photos", True), ("Back up videos", False),
             ("Pause sync on low battery", True), ("Share usage statistics", False), ("Keep deleted files 30 days", True),
             ("Show notifications", True)]
    y = 100
    for name, on in items:
        d.text((50, y + 6), name, font=font(19), fill=INK)
        x = 520
        d.rounded_rectangle([x, y + 4, x + 56, y + 34], 15, fill=GREEN if on else (200, 200, 205))
        kx = x + 41 if on else x + 15
        d.ellipse([kx - 12, y + 7, kx + 12, y + 31], fill=BG)
        d.line([(50, y + 52), (590, y + 52)], fill=(235, 235, 238))
        y += 62
    save(img, "settings.png")
    return {"vis-settings": 3}                               # three switches off


def processes():
    rnd = random.Random(7)
    names = ["WindowServer", "mlx-serve", "Safari", "Caddy", "python3.12", "Finder", "Open WebUI", "mds_stores",
             "Dock", "mlx-serve", "kernel_task", "Mail", "Terminal", "Spotlight"]
    mem = [612, 21480, 1840, 48, 1310, 210, 960, 330, 95, 47380, 2210, 420, 160, 280]   # MB; max is the 2nd mlx-serve
    pids = rnd.sample(range(300, 99999), len(names))
    img = Image.new("RGB", (760, 560), BG); d = ImageDraw.Draw(img)
    f, fb = font(14), font(14, "bold")
    d.rectangle([0, 0, 760, 34], fill=(236, 236, 236))
    for x, h in [(16, "Process Name"), (250, "Memory"), (360, "Threads"), (460, "Ports"), (560, "PID"), (650, "User")]:
        d.text((x, 9), h, font=fb, fill=INK)
    y = 40
    for i, (n, mb) in enumerate(zip(names, mem)):
        if i % 2:
            d.rectangle([0, y - 3, 760, y + 30], fill=(245, 247, 250))
        memtxt = f"{mb / 1024:.2f} GB" if mb >= 1024 else f"{mb} MB"
        cells = [(16, n), (250, memtxt), (370, str(rnd.randint(3, 80))), (465, str(rnd.randint(20, 900))), (560, str(pids[i])),
                 (650, "root" if n in ("kernel_task", "WindowServer", "mds_stores") else "user")]
        for x, t in cells:
            d.text((x, y + 5), t, font=f, fill=INK)
        y += 36
    save(img, "processes.png")
    return {"vis-processes": pids[mem.index(max(mem))]}


def code_shot():
    src = ["def score(n):", "    total = 0", "    for i in range(1, n + 1):", "        if i % 3 == 0:",
           "            total += i * 2", "        elif i % 2 == 0:", "            total -= 1", "        else:",
           "            total += i", "    return total", "", "", "print(score(7))"]
    img = Image.new("RGB", (640, 460), (40, 42, 54)); d = ImageDraw.Draw(img)
    m = font(18, "mono")
    for i, line in enumerate(src):
        d.text((16, 20 + i * 30), f"{i + 1:>2}", font=m, fill=(110, 115, 140))
        d.text((60, 20 + i * 30), line, font=m, fill=(235, 235, 235))
    save(img, "code.png")
    total = 0
    for i in range(1, 8):
        total += i * 2 if i % 3 == 0 else (-1 if i % 2 == 0 else i)
    return {"vis-code": total}


def serial():
    k = SCALE                                                # 1 for the committed image; --scale for a scratch copy
    sn = "Q0O8-1lI7-B8S5-Z2"
    img = Image.new("RGB", (700 * k, 300 * k), (236, 236, 236)); d = ImageDraw.Draw(img)
    d.rounded_rectangle([30 * k, 30 * k, 670 * k, 270 * k], 10 * k, fill=BG, outline=GREY, width=2 * k)
    d.text((60 * k, 55 * k), "MODEL  M5-STUDIO-RACK", font=font(20 * k, "bold"), fill=INK)
    d.text((60 * k, 100 * k), "S/N", font=font(16 * k), fill=GREY)
    f = font(34 * k, "mono")
    d.text((60 * k, 122 * k), sn, font=f, fill=INK)
    # DejaVu Sans Mono's 0 has no dot or slash (it has no alternate either), so 0 and O differ only in width.
    # Slash every zero, as real serial plates do; 1, l and I are already distinct in this font.
    for i, ch in enumerate(sn):
        if ch == "0":
            l, t, r, b = d.textbbox((60 * k + d.textlength(sn[:i], font=f), 122 * k), "0", font=f)
            d.line([(l + 3 * k, b - 4 * k), (r - 3 * k, t + 4 * k)], fill=INK, width=3 * k)
    d.text((60 * k, 190 * k), "Made in 2026  ·  100–240 V ~ 50/60 Hz  ·  4.2 A", font=font(16 * k), fill=GREY)
    for i in range(46):                                      # a barcode-ish strip, decorative
        w = (i * 7) % 3 + 1
        d.rectangle([(440 + i * 4.5) * k, 225 * k, (440 + i * 4.5 + w) * k, 255 * k], fill=INK)
    save(img, "serial.png")
    return {"vis-serial": sn}


# ---------------------------------------------------------------- scenes and diagrams

def shapes_count():
    rnd = random.Random(42)
    img = Image.new("RGB", (800, 520), BG); d = ImageDraw.Draw(img)
    kinds = [("circle", BLUE)] * 11 + [("square", BLUE)] * 6 + [("circle", RED)] * 7 + [("triangle", BLUE)] * 4 + [("circle", GREEN)] * 5
    placed = []
    for kind, col in kinds:
        for _ in range(500):
            x, y, r = rnd.randint(40, 760), rnd.randint(40, 480), rnd.randint(16, 26)
            if all(math.hypot(x - px, y - py) > r + pr + 10 for px, py, pr in placed):
                break
        placed.append((x, y, r))
        if kind == "circle":
            d.ellipse([x - r, y - r, x + r, y + r], fill=col)
        elif kind == "square":
            d.rectangle([x - r, y - r, x + r, y + r], fill=col)
        else:
            d.polygon([(x, y - r), (x - r, y + r), (x + r, y + r)], fill=col)
    save(img, "shapes.png")
    return {"vis-count": 11}


def grid():
    layout = [["green square", "blue circle", "orange triangle", "purple square"],
              ["blue triangle", "red triangle", "green circle", "orange circle"],
              ["purple circle", "orange square", "red square", "blue square"],
              ["red circle", "green triangle", "purple triangle", "orange square"]]
    cols = {"green": GREEN, "blue": BLUE, "orange": ORANGE, "purple": PURPLE, "red": RED}
    img = Image.new("RGB", (560, 560), BG); d = ImageDraw.Draw(img)
    for r, row in enumerate(layout):
        for c, cell in enumerate(row):
            colour, kind = cell.split()
            x, y, s = 70 + c * 140, 70 + r * 140, 42
            d.rectangle([x - 66, y - 66, x + 66, y + 66], outline=GRID, width=2)
            fill = cols[colour]
            if kind == "circle":
                d.ellipse([x - s, y - s, x + s, y + s], fill=fill)
            elif kind == "square":
                d.rectangle([x - s, y - s, x + s, y + s], fill=fill)
            else:
                d.polygon([(x, y - s), (x - s, y + s), (x + s, y + s)], fill=fill)
    save(img, "grid.png")
    return {"vis-grid": "orange square"}                     # below the red triangle (row 2, col 2)


def clock():
    img = Image.new("RGB", (520, 520), BG); d = ImageDraw.Draw(img)
    cx, cy, R = 260, 260, 220
    d.ellipse([cx - R, cy - R, cx + R, cy + R], outline=INK, width=6)
    for k in range(60):
        a = math.radians(k * 6 - 90)
        r0 = R - (26 if k % 5 == 0 else 12)
        d.line([(cx + r0 * math.cos(a), cy + r0 * math.sin(a)), (cx + (R - 6) * math.cos(a), cy + (R - 6) * math.sin(a))],
               fill=INK, width=5 if k % 5 == 0 else 2)
    for h in range(1, 13):
        a = math.radians(h * 30 - 90)
        centred(d, (cx + (R - 58) * math.cos(a), cy + (R - 58) * math.sin(a) - 16), str(h), font(30, "bold"))
    hh, mm = 4, 38
    ha = math.radians((hh % 12 + mm / 60) * 30 - 90)
    ma = math.radians(mm * 6 - 90)
    d.line([(cx, cy), (cx + 115 * math.cos(ha), cy + 115 * math.sin(ha))], fill=INK, width=12)
    d.line([(cx, cy), (cx + 185 * math.cos(ma), cy + 185 * math.sin(ma))], fill=INK, width=6)
    d.ellipse([cx - 10, cy - 10, cx + 10, cy + 10], fill=INK)
    save(img, "clock.png")
    return {"vis-clock": "4:38"}


def flowchart():
    img = Image.new("RGB", (820, 640), BG); d = ImageDraw.Draw(img)
    f = font(16)

    def box(x, y, w, h, text, diamond=False, fill=(235, 242, 250)):
        if diamond:
            d.polygon([(x, y - h // 2), (x + w // 2, y), (x, y + h // 2), (x - w // 2, y)], fill=(255, 244, 214), outline=INK)
        else:
            d.rounded_rectangle([x - w // 2, y - h // 2, x + w // 2, y + h // 2], 10, fill=fill, outline=INK)
        lines = text.split("\n")
        for i, l in enumerate(lines):
            centred(d, (x, y - 10 * len(lines) + i * 20), l, f)

    def arrow(a, b, label="", lx=0, ly=0):
        d.line([a, b], fill=INK, width=2)
        ang = math.atan2(b[1] - a[1], b[0] - a[0])
        d.polygon([b, (b[0] - 12 * math.cos(ang - 0.4), b[1] - 12 * math.sin(ang - 0.4)),
                   (b[0] - 12 * math.cos(ang + 0.4), b[1] - 12 * math.sin(ang + 0.4))], fill=INK)
        if label:
            d.text(((a[0] + b[0]) / 2 + lx, (a[1] + b[1]) / 2 + ly), label, font=font(15, "bold"), fill=RED)

    box(410, 40, 200, 50, "Order received")
    box(410, 150, 230, 110, "Total over\n€500?", True)
    box(180, 300, 230, 110, "New\ncustomer?", True)
    box(640, 300, 230, 110, "Ships outside\nthe EU?", True)
    box(180, 480, 190, 60, "Manual review", fill=(250, 225, 225))
    box(410, 590, 190, 60, "Auto-approve", fill=(225, 245, 228))
    box(640, 480, 190, 60, "Customs check", fill=(250, 238, 215))
    arrow((410, 65), (410, 95))
    arrow((295, 150), (180, 245), "yes", -40, -16)
    arrow((525, 150), (640, 245), "no", 10, -16)
    arrow((180, 355), (180, 450), "yes", 8, -10)
    arrow((295, 300), (395, 560), "no", 10, 0)
    arrow((640, 355), (640, 450), "yes", 8, -10)
    arrow((525, 300), (425, 560), "no", -30, 0)
    save(img, "flowchart.png")
    return {"vis-flow": "customs check"}                     # €320, new customer, ships to Norway


def main():
    global FONT_DIR, OUT, SCALE
    drawers = (bar_chart, line_chart, invoice, receipt, terminal, settings, processes, code_shot, serial,
               shapes_count, grid, clock, flowchart)
    names = {fn.__name__: fn for fn in drawers}
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--font-dir", default=FONT_DIR)
    ap.add_argument("--out", default="", help="scratch folder for the images and a matching graded-tasks.json")
    ap.add_argument("--only", default="", help="comma-separated drawing functions, e.g. serial,clock")
    ap.add_argument("--scale", type=int, default=1, choices=range(1, 5), help="draw serial() at N x (needs --out)")
    a = ap.parse_args()
    FONT_DIR, SCALE = a.font_dir, a.scale
    if a.scale != 1 and not a.out:
        ap.error("--scale would change the committed serial.png; add --out DIR for a scratch copy")
    picked = [x.strip() for x in a.only.split(",") if x.strip()]
    unknown = [x for x in picked if x not in names]
    if unknown:
        ap.error(f"unknown --only {', '.join(unknown)}; choose from {', '.join(names)}")
    if a.out:
        OUT = os.path.realpath(os.path.expanduser(a.out))
    os.makedirs(OUT, exist_ok=True)
    answers = {}
    for fn in ([names[x] for x in picked] or drawers):
        answers.update(fn())
    for k, v in answers.items():
        print(f"{k:15} {v}")
    if a.out:                                               # tasks for the images just drawn, paths next to them
        with open(os.path.join(HERE, "graded-tasks.json"), encoding="utf-8") as f:
            spec = json.load(f)
        tasks = [dict(t, image=os.path.basename(t["image"])) for t in spec["tasks"] if t.get("id") in answers]
        path = os.path.join(OUT, "graded-tasks.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"about": f"scratch copy (scale {SCALE}) from make-vision-images.py", "tools": [],
                       "tasks": tasks}, f, indent=1)
        print(f"Wrote {len(tasks)} task(s) and their images to {OUT}")


if __name__ == "__main__":
    main()
