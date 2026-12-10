"""Zahra's Apparel - weekly Instagram content system.

Usage (from this folder):
    python zahras.py week              # build the next Mon-Fri pack
    python zahras.py week 2026-12-14   # build a pack for a given Monday
    python zahras.py colours           # fill blank colours in designs.csv
    python zahras.py colours --reset   # re-detect ALL colours (overwrites your edits)

Drop new photos into the catalogue/ folder, run again, and they are queued first.
Colours are auto-detected and can be corrected by hand in designs.csv.
"""
import csv, json, os, random, shutil, subprocess, sys, tempfile, datetime as dt
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = os.path.dirname(os.path.abspath(__file__))
CAT = os.path.join(ROOT, "catalogue")
OUT = os.path.join(ROOT, "output")
STATE = os.path.join(ROOT, "state.json")
SHEET = os.path.join(ROOT, "designs.csv")
FONT = os.path.join(ROOT, "fonts", "Lora-Variable.ttf")
CREAM = (253, 249, 238)
GOLD = (190, 150, 70)
NAVY = (45, 95, 160)
EXTS = (".jpg", ".jpeg", ".png", ".webp")

NAMES = {
    "Pink": (236, 150, 180), "Baby Pink": (244, 194, 210), "Hot Pink": (225, 40, 130),
    "Magenta": (190, 30, 120), "Rose": (200, 90, 110), "Peach": (246, 190, 160),
    "Orange": (235, 120, 40), "Rust": (170, 80, 40), "Red": (190, 30, 40),
    "Maroon": (110, 20, 40), "Burgundy": (90, 25, 50), "Gold": (200, 160, 70),
    "Mustard": (200, 160, 40), "Yellow": (240, 210, 70), "Olive": (110, 115, 55),
    "Green": (50, 130, 70), "Emerald": (10, 95, 70), "Bottle Green": (15, 65, 45),
    "Mint": (170, 220, 200), "Teal": (20, 120, 125), "Turquoise": (60, 190, 190),
    "Sky Blue": (150, 200, 230), "Blue": (50, 100, 190), "Royal Blue": (35, 55, 150),
    "Navy": (25, 35, 80), "Lavender": (190, 170, 220), "Purple": (110, 50, 140),
    "Mauve": (160, 120, 150), "Brown": (110, 75, 50), "Coffee": (80, 55, 40),
    "Beige": (215, 195, 165), "Cream": (240, 230, 205), "Ivory": (248, 244, 232),
    "Sage": (160, 185, 150), "Powder Blue": (176, 205, 225), "Steel Blue": (70, 130, 160),
    "Lilac": (200, 180, 225), "Mehndi": (140, 140, 60),
    "Off White": (235, 232, 225), "White": (250, 250, 250), "Silver": (190, 190, 195),
    "Grey": (130, 130, 135), "Charcoal": (60, 60, 65), "Black": (20, 20, 20),
}


def font(size):
    f = ImageFont.truetype(FONT, size)
    try:
        f.set_variation_by_axes([400])
    except Exception:
        pass
    return f


def all_files():
    return sorted(f for f in os.listdir(CAT) if f.lower().endswith(EXTS))


def catalogue_files():
    """Designs that are switched on (include column in designs.csv is not 'no')."""
    rows = load_sheet()
    return [f for f in all_files() if rows.get(f, {}).get("include", "yes").strip().lower() != "no"]


# ---------- colours ----------
def name_colour(rgb):
    best, bd = None, 1e9
    r, g, b = rgb
    for n, (R, G, B) in NAMES.items():
        d = 2 * (r - R) ** 2 + 4 * (g - G) ** 2 + 3 * (b - B) ** 2
        if d < bd:
            best, bd = n, d
    return best


def dominant_colours(path, k=6, want=3):
    im = Image.open(path).convert("RGB")
    im = ImageOps.exif_transpose(im)
    im.thumbnail((220, 220))
    w, h = im.size
    # outfit usually sits in the lower-centre of the photo
    im = im.crop((int(w * .22), int(h * .38), int(w * .78), int(h * .92)))
    px = np.asarray(im).reshape(-1, 3).astype(float)
    mx, mn = px.max(1), px.min(1)
    sat = (mx - mn) / np.maximum(mx, 1)
    wgt = 1 + 2.5 * sat
    rng = np.random.default_rng(1)
    cent = px[rng.choice(len(px), k, replace=False)]
    for _ in range(15):
        lab = np.argmin(((px[:, None] - cent[None]) ** 2).sum(2), 1)
        for i in range(k):
            if (lab == i).any():
                cent[i] = np.average(px[lab == i], axis=0, weights=wgt[lab == i])
    share = np.array([wgt[lab == i].sum() for i in range(k)])
    share = share / share.sum()
    out = []
    for i in np.argsort(-share):
        if share[i] < 0.10 and out:
            break
        n = name_colour(tuple(int(v) for v in cent[i]))
        if n not in out:
            out.append(n)
        if len(out) == want:
            break
    return out


def swatch_rgb(name):
    return NAMES.get(name, (200, 200, 200))


def load_sheet():
    rows = {}
    if os.path.exists(SHEET):
        with open(SHEET, newline="", encoding="utf-8-sig") as fh:
            for r in csv.DictReader(fh):
                rows[r["file"]] = r
    return rows


def sync_sheet(force=False):
    rows = load_sheet()
    files = all_files()
    changed = False
    for i, f in enumerate(files):
        r = rows.get(f)
        if r is None:
            r = {"file": f, "name": "", "colours": "", "details": "", "include": "yes"}
            rows[f] = r
            changed = True
        if force or not r["colours"].strip():
            r["colours"] = " | ".join(dominant_colours(os.path.join(CAT, f)))
            changed = True
        if not r.get("include", "").strip():
            r["include"] = "yes"
            changed = True
        if not r["name"].strip():
            r["name"] = "Design %03d" % (i + 1)
            changed = True
    if changed or not os.path.exists(SHEET):
        with open(SHEET, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.DictWriter(fh, fieldnames=["file", "name", "colours", "details", "include"])
            w.writeheader()
            for f in files:
                w.writerow(rows[f])
    return rows


# ---------- images ----------
_logo = None


def logo(height):
    global _logo
    if _logo is None:
        _logo = Image.open(os.path.join(ROOT, "logo.png")).convert("RGB")
    return _logo.resize((height, height), Image.LANCZOS)


def centred(draw, y, text, f, fill, W):
    w = draw.textlength(text, font=f)
    draw.text(((W - w) / 2, y), text, font=f, fill=fill)


def make_post(src, row, dest, size=(1080, 1350)):
    W, H = size
    canvas = Image.new("RGB", size, CREAM)
    L = 300
    canvas.paste(logo(L), ((W - L) // 2, 10))
    d = ImageDraw.Draw(canvas)
    top = L + 20
    bottom = H - 150
    ph = Image.open(src).convert("RGB")
    ph = ImageOps.exif_transpose(ph)
    box = (W - 120, bottom - top - 20)
    ph = ImageOps.contain(ph, box, Image.LANCZOS)
    x = (W - ph.width) // 2
    y = top + (bottom - top - ph.height) // 2
    d.rectangle((x - 8, y - 8, x + ph.width + 7, y + ph.height + 7), outline=GOLD, width=3)
    canvas.paste(ph, (x, y))
    cols = [c.strip() for c in row["colours"].split("|") if c.strip()]
    cy = bottom + 22
    # swatches + names
    f = font(34)
    items = []
    for c in cols:
        items.append((c, d.textlength(c, font=f)))
    total = sum(26 + 12 + t for _, t in items) + 40 * (len(items) - 1)
    cx = (W - total) / 2
    for c, t in items:
        d.ellipse((cx, cy + 6, cx + 26, cy + 32), fill=swatch_rgb(c), outline=GOLD, width=2)
        d.text((cx + 38, cy), c, font=f, fill=NAVY)
        cx += 26 + 12 + t + 40
    centred(d, cy + 62, "Customised Rida  •  Bridal & Semi Bridal Jodis", font(28), NAVY, W)
    canvas.save(dest, quality=93)


HOOKS = [
    "{a} and {b}, made to be noticed \u2728",
    "A little {a_l}, a little {b_l}, a lot of grace \U0001F90D",
    "Soft {a_l} for your most special evenings \u2728",
    "{a} dreams, stitched with care \U0001F338",
    "When {a_l} meets {b_l} \u2728",
    "Dressed in {a_l}, made for the moments that matter \U0001F90D",
    "Your next favourite rida is in {a_l} \U0001F338",
    "{a} elegance, made for you \u2728",
    "Quietly beautiful in {a_l} and {b_l} \U0001F90D",
    "Some looks speak softly. This one speaks in {a_l} \u2728",
    "Pure {a_l} charm, ready for your occasion \U0001F338",
    "{a} with a touch of {b_l} \u2728",
]
BODIES = [
    "A rida in shades of {cols}, designed for weddings, family gatherings and festive days.",
    "{cols} come together in this piece, made to feel special from every angle.",
    "Soft colours, careful detailing and a graceful fall. This one is in {cols}.",
    "Choose it as it is, or ask us to customise the colours and details just for you. Shown here in {cols}.",
    "Made for the days you want to feel beautifully dressed, in {cols}.",
]
CTAS = [
    "Available at Zahra's Apparel. WhatsApp us on {wa} to enquire.",
    "To enquire or customise it in your own colours, WhatsApp us on {wa}.",
    "WhatsApp {wa} to book yours, or to design your own combination.",
    "Find it at Zahra's Apparel. WhatsApp us on {wa} for details.",
]
WHATSAPP = "+92 333 3619916"
BRAND_TAGS = ["#ZahrasApparel", "#BohraDesigners", "#CustomisedRida"]
TAG_POOL = ["#RidaStyle", "#BridalJodi", "#SemiBridalJodi", "#ModestFashion", "#BohraFashion",
            "#DawoodiBohra", "#RidaDesigns", "#CustomRida", "#OccasionWear", "#WeddingWear",
            "#EmbroideredRida", "#BridalWear", "#ModestWear", "#BohraBride", "#RidaInspiration",
            "#FestiveWear", "#EthnicWear", "#HandcraftedFashion", "#CustomisedJodi"]


def _rng(row, salt=""):
    import zlib
    return random.Random(zlib.crc32((row["file"] + salt).encode()))


def _cols(row):
    return [c.strip() for c in row["colours"].split("|") if c.strip()]


def _hashtags(row, rng):
    cols = _cols(row)
    ctags = ["#" + c.replace(" ", "") + "Rida" for c in cols[:2]]
    others = rng.sample(TAG_POOL, 6)
    return " ".join(BRAND_TAGS + ctags + others)


def _join(cols):
    if len(cols) <= 1:
        return "".join(cols)
    return ", ".join(cols[:-1]) + " and " + cols[-1]


def caption(row, kind="post"):
    rng = _rng(row)
    cols = _cols(row) or ["Soft"]
    a = cols[0]
    b = cols[1] if len(cols) > 1 else cols[0]
    hook = rng.choice(HOOKS).format(a=a, b=b, a_l=a.lower(), b_l=b.lower())
    body = rng.choice(BODIES).format(cols=_join([c.lower() for c in cols]))
    lines = [hook, body]
    if row.get("details", "").strip():
        lines.append(row["details"].strip())
    lines += ["", rng.choice(CTAS).format(wa=WHATSAPP), "", "Hashtags", _hashtags(row, rng), "",
              "SEO", "%s rida by Zahra's Apparel. Customised rida, bridal and semi bridal jodis by Bohra designers."
              % _join(cols)]
    return "\n".join(lines)


def carousel_caption(rows, files):
    rng = random.Random(len(files) * 7 + len(rows))
    intro = rng.choice(["Swipe for five new looks \u2728", "Five looks, five moods. Swipe to find yours \U0001F90D",
                        "This week's picks from Zahra's Apparel \U0001F338"])
    items = "\n".join("%d. %s" % (i, _join([c.lower() for c in _cols(rows[f])])) for i, f in enumerate(files, 1))
    tags = " ".join(BRAND_TAGS + rng.sample(TAG_POOL, 9))
    return ("%s\n\nColours in this set:\n%s\n\nWhatsApp us on %s to enquire, or to customise any of them in your own colours.\n\n"
            "Hashtags\n%s\n\nSEO\nNew rida designs by Zahra's Apparel. Customised rida, bridal and semi bridal jodis by Bohra designers."
            % (intro, items, WHATSAPP, tags))


def reel_caption(kind):
    rng = random.Random(len(kind))
    intro = rng.choice(["A quick look at what's new \u2728", "Every design, one fast look \U0001F90D"])
    tags = " ".join(BRAND_TAGS + rng.sample(TAG_POOL, 9))
    return ("%s\n\nWhich one is your favourite? WhatsApp us on %s to enquire, or to customise it in your own colours.\n\n"
            "Hashtags\n%s\n\nSEO\nRida collection by Zahra's Apparel. Customised rida, bridal and semi bridal jodis by Bohra designers."
            % (intro, WHATSAPP, tags))


# ---------- reel ----------
def make_reel(files, rows, dest, tmp, per=0.45):
    os.makedirs(tmp, exist_ok=True)
    frames = []
    for i, f in enumerate(files):
        p = os.path.join(tmp, "f%03d.jpg" % i)
        make_post(os.path.join(CAT, f), rows[f], p, size=(1080, 1920))
        frames.append(p)
    lst = os.path.join(tmp, "list.txt")
    with open(lst, "w") as fh:
        for p in frames:
            fh.write("file '%s'\nduration %.2f\n" % (p.replace("\\", "/"), per))
        fh.write("file '%s'\n" % frames[-1].replace("\\", "/"))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
                    "-vf", "fps=30,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                    dest], check=True)
    shutil.rmtree(tmp, ignore_errors=True)


# ---------- queue / state ----------
def load_state():
    if os.path.exists(STATE):
        return json.load(open(STATE))
    return {"queue": [], "seen": [], "weeks": 0, "cycle": 1}


def save_state(s):
    json.dump(s, open(STATE, "w"), indent=1)


def take(state, n, files):
    got = []
    while len(got) < n:
        if not state["queue"]:
            # whole catalogue used: start a new cycle with a fresh shuffle
            q = list(files)
            random.shuffle(q)
            state["queue"] = [f for f in q if f not in got]
            state["cycle"] += 1
        got.append(state["queue"].pop(0))
    return got


def build_week(monday=None):
    rows = sync_sheet()
    files = catalogue_files()
    state = load_state()
    new = [f for f in files if f not in state["seen"]]
    first_run = not state["seen"]
    if new:
        if first_run:
            random.Random(7).shuffle(new)
        state["queue"] = new + [f for f in state["queue"] if f not in new]
        state["seen"] += new
    state["queue"] = [f for f in state["queue"] if f in files]
    if monday is None:
        t = dt.date.today()
        monday = t + dt.timedelta(days=(7 - t.weekday()) % 7 or 7)
    else:
        monday = dt.date.fromisoformat(monday)
    if os.path.isdir(OUT) and any(d.endswith(monday.isoformat()) for d in os.listdir(OUT)):
        print("A pack for", monday.isoformat(), "already exists - nothing to do.")
        return
    state["weeks"] += 1
    wk = "week-%02d_%s" % (state["weeks"], monday.isoformat())
    out = os.path.join(OUT, wk)
    os.makedirs(out, exist_ok=True)
    picks = take(state, 8, files)
    mon, tue, wed, fri = picks[0], picks[1:6], picks[6], picks[7]
    plan = []

    def single(day, off, f):
        d = monday + dt.timedelta(days=off)
        base = "%s_%s_post" % (d.isoformat(), day)
        make_post(os.path.join(CAT, f), rows[f], os.path.join(out, base + ".jpg"))
        open(os.path.join(out, base + ".txt"), "w", encoding="utf-8").write(caption(rows[f], "post"))
        plan.append((d.isoformat(), day, "Post", f))

    single("Mon", 0, mon)
    d = monday + dt.timedelta(days=1)
    base = "%s_Tue_carousel" % d.isoformat()
    for i, f in enumerate(tue, 1):
        make_post(os.path.join(CAT, f), rows[f], os.path.join(out, "%s_%d.jpg" % (base, i)))
    open(os.path.join(out, base + ".txt"), "w", encoding="utf-8").write(carousel_caption(rows, tue))
    plan.append((d.isoformat(), "Tue", "Carousel (5)", ", ".join(tue)))
    single("Wed", 2, wed)
    # Thursday reel: glimpses of all designs when new photos arrived, else this week's picks
    d = monday + dt.timedelta(days=3)
    if new and not first_run:
        reel_files = new + [f for f in files if f not in new]
        kind = "Reel: new arrivals + full catalogue glimpses"
    else:
        reel_files = list(files)
        kind = "Reel: fast glimpses of the whole catalogue"
    base = "%s_Thu_reel" % d.isoformat()
    make_reel(reel_files, rows, os.path.join(out, base + ".mp4"), tempfile.mkdtemp(prefix="zahras_"))
    open(os.path.join(out, base + ".txt"), "w", encoding="utf-8").write(reel_caption(kind))
    plan.append((d.isoformat(), "Thu", kind, "%d designs" % len(reel_files)))
    single("Fri", 4, fri)
    with open(os.path.join(out, "plan.csv"), "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["date", "day", "type", "designs"])
        w.writerows(plan)
    save_state(state)
    left = len(state["queue"])
    print("Built", wk, "| designs left before repeat:", left)
    for p in plan:
        print("  ", *p)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "week"
    if cmd == "colours":
        sync_sheet(force="--reset" in sys.argv); print("designs.csv updated")
    elif cmd == "week":
        build_week(sys.argv[2] if len(sys.argv) > 2 else None)
    else:
        print(__doc__)
