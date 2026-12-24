#!/usr/bin/env python3
"""Helpers for the German versions of the logbook posts.

  de_logbook.py check [slug ...]   compare numbers between EN and DE posts
  (import) make_post(...)          build a German post from an English one

The German files live in _posts_de/ and are never touched by the
sailing-trip-logbook skill, which only writes to _posts/.
"""
import hashlib
import os
import re
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
EN_DIR = os.path.join(ROOT, "_posts")
DE_DIR = os.path.join(ROOT, "_posts_de")

MONTHS = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli",
          "August", "September", "Oktober", "November", "Dezember"]
WEEKDAYS = {"Monday": "Montag", "Tuesday": "Dienstag", "Wednesday": "Mittwoch",
            "Thursday": "Donnerstag", "Friday": "Freitag", "Saturday": "Samstag",
            "Sunday": "Sonntag"}
EN_MONTHS = ["January", "February", "March", "April", "May", "June", "July",
             "August", "September", "October", "November", "December"]

LABELS = {
    "Departure": "Abfahrt",
    "Arrival": "Ankunft",
    "Duration": "Dauer",
    "Distance": "Strecke",
    "Average speed": "Durchschnittsgeschwindigkeit",
    "Hours & Distance under Motor": "Stunden und Strecke unter Motor",
    "Miles under Sail": "Seemeilen unter Segeln",
    "Crew": "Crew",
    "Time/distance more than 12 nm offshore": "Zeit/Strecke mehr als 12 sm vor der Küste",
}

# Place names are written the way they are written locally (Catalan in the
# Balearics and Catalonia, Valencian in the Comunitat Valenciana). Ibiza and
# Palma de Mallorca deliberately stay as they are.
LOCAL_NAMES = [
    ("Mahón", "Maó"),
    ("Cuevas del Drach", "Coves del Drac"),
    ("Cuevas dels Hams", "Coves dels Hams"),
    ("Cala Grao", "Es Grau"),
    ("Colonia de Sant Jordi", "Colònia de Sant Jordi"),
]
# Official proper names and quoted brand uses stay as they are.
KEEP = ["Club Marítimo de Mahón", "club marítimo de mahón"]


def local_names(text):
    protected = {}
    for i, k in enumerate(KEEP):
        key = f"\x00{i}\x00"
        protected[key] = k
        text = text.replace(k, key)
    for en, loc in LOCAL_NAMES:
        text = text.replace(en, loc).replace(en.lower(), loc.lower())
    for key, k in protected.items():
        text = text.replace(key, k)
    return text


NUM = re.compile(r"\d+(?:[.,]\d+)?")


def de_number(text):
    """7.5 -> 7,5 (only digits around a dot are touched)."""
    return re.sub(r"(\d)\.(\d)", r"\1,\2", text)


def de_date(text):
    """'Monday, April 28, 2025 at 07:57 UTC' -> 'Montag, 28. April 2025 um 07:57 UTC'."""
    m = re.fullmatch(r"(\w+), (\w+) (\d+), (\d{4}) at (\d\d:\d\d UTC)", text)
    if not m:
        raise ValueError("unexpected date format: " + text)
    wd, mo, day, year, clock = m.groups()
    return f"{WEEKDAYS[wd]}, {int(day)}. {MONTHS[EN_MONTHS.index(mo)]} {year} um {clock}"


def render_line(line):
    m = re.fullmatch(r"- ([^:]+): (.*)", line)
    if not m or m.group(1) not in LABELS:
        raise ValueError("unexpected logbook line: " + line)
    label, value = m.groups()
    if label in ("Departure", "Arrival"):
        pm = re.fullmatch(r"(.*) \((-?[\d.]+), (-?[\d.]+)\), (.*)", value)
        place, lat, lon, when = pm.groups()
        value = f"{place} ({lat}, {lon}), {de_date(when)}"
    elif label == "Crew":
        pass
    else:
        value = de_number(value).replace(" nm", " sm")
    return f"- {LABELS[label]}: {value}"


def split_post(text):
    _, fm, body = text.split("---\n", 2)
    return fm, body


def make_post(en_name, narrative, alts, title=None, overwrite=False):
    """Write _posts_de/<en_name> from the English post.

    narrative: German text replacing the English narrative paragraph(s).
    alts: German alt texts for the images, in order of appearance.
    title: German title (defaults to the English one, which is mostly place names).
    overwrite: replace an existing German post. Off by default, so that hand
        edits are not lost.
    """
    de_path = os.path.join(DE_DIR, en_name)
    if os.path.exists(de_path) and not overwrite:
        raise FileExistsError(f"{de_path} exists; pass overwrite=True to replace it")
    en = open(os.path.join(EN_DIR, en_name)).read()
    fm, body = split_post(en)
    get = lambda k: re.search(rf"^{k}: (.*)$", fm, re.M).group(1)
    slug = re.match(r"\d{4}-\d\d-\d\d-(.*)\.md", en_name).group(1)

    blocks = [b.strip() for b in body.strip("\n").split("\n\n")]
    assert blocks[0] == "**Logbook**", en_name
    logbook = [local_names(render_line(l)) for l in blocks[1].split("\n")]
    narrative = local_names(narrative)
    alts = [local_names(a) for a in alts]

    images = [b for b in blocks[3:] if b.startswith("![")]
    assert len(images) == len(alts), f"{en_name}: {len(images)} images, {len(alts)} alts"
    new_images = []
    for img, alt in zip(images, alts):
        m = re.fullmatch(r"!\[[^\]]*\](\(.*)", img, re.S)
        rest = m.group(1)
        path = re.match(r"\((/img/[^)]+)\)", rest).group(1)
        if not os.path.exists(os.path.join(ROOT, path.lstrip("/"))):
            # English posts reference some maps under another spelling
            fixed = path.replace("andratx", "andraitx").replace("porto cristo", "portocristo")
            assert os.path.exists(os.path.join(ROOT, fixed.lstrip("/"))), path
            rest = rest.replace(path, fixed)
        new_images.append(f"![{alt}]{rest}")

    out = ["---",
           f"title: {local_names(title if title else get('title'))}",
           f"date: {get('date')}",
           f"categories: {get('categories')}",
           f"location: {local_names(get('location'))}",
           f"en_slug: {slug}",
           f"en_hash: {hashlib.sha256(en.encode()).hexdigest()[:12]}",
           f"permalink: /de{get('permalink')}",
           "---", "",
           "**Logbuch**", "", "\n".join(logbook), "", narrative.strip(), ""]
    for img in new_images:
        out += [img, ""]
    with open(de_path, "w") as f:
        f.write("\n".join(out).rstrip("\n") + "\n")


def numbers(text, german):
    text = re.sub(r"^---\n.*?\n---\n", "", text, flags=re.S)
    text = re.sub(r"\(/img/[^)]*\)", "", text)
    text = re.sub(r"\{:[^}]*\}", "", text)
    # compare with a dot as the decimal sign on both sides
    text = re.sub(r"(\d),(\d)", r"\1.\2", text) if german else text
    return sorted(NUM.findall(text))


def check(names):
    bad = 0
    for name in names:
        de_path = os.path.join(DE_DIR, name)
        if not os.path.exists(de_path):
            continue
        en = open(os.path.join(EN_DIR, name)).read()
        de = open(de_path).read()
        a, b = numbers(en, False), numbers(de, True)
        if a != b:
            bad += 1
            only_en = [x for x in a if a.count(x) > b.count(x)]
            only_de = [x for x in b if b.count(x) > a.count(x)]
            print(f"{name}: only in EN {sorted(set(only_en))}, only in DE {sorted(set(only_de))}")
        if "\u2014" in de:
            bad += 1
            print(f"{name}: contains an em dash")
        m = re.search(r"^en_hash: (\w+)$", de, re.M)
        if m and m.group(1) != hashlib.sha256(en.encode()).hexdigest()[:12]:
            bad += 1
            print(f"{name}: English source changed since translation")
    return bad


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "check":
        names = sys.argv[2:] or sorted(
            n for n in os.listdir(DE_DIR)
            if n.endswith(".md") and "\nen_hash:" in open(os.path.join(DE_DIR, n)).read())
        names = [n if n.endswith(".md") else n + ".md" for n in names]
        sys.exit(1 if check(names) else 0)
    print(__doc__)
