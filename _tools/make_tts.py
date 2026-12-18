#!/usr/bin/env python3
"""Build ElevenLabs text-to-speech scripts from the German Skipper's Notes.

  make_tts.py            write _tts/de/skippers-notes/{plain,breaks}/*.txt
                         and _tts/de/pronunciation.pls

plain/   punctuation only, for Eleven v3 / v4 (no <break> tags there)
breaks/  with <break time="..." /> pauses, for Multilingual v2, Flash, Turbo

Each script starts with a spoken header (series, title, place, date), then the
note with digits and abbreviations spelled out. Place and person names that a
German voice tends to misread are listed in pronunciation.pls as aliases;
upload it as a pronunciation dictionary and adjust after listening.
"""
import glob
import os
import re

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SRC = os.path.join(ROOT, "_posts_de")
OUT = os.path.join(ROOT, "_tts", "de")

MONTHS = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli",
          "August", "September", "Oktober", "November", "Dezember"]
ONES = ["", "ein", "zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht",
        "neun", "zehn", "elf", "zwölf", "dreizehn", "vierzehn", "fünfzehn",
        "sechzehn", "siebzehn", "achtzehn", "neunzehn"]
TENS = ["", "", "zwanzig", "dreißig", "vierzig", "fünfzig", "sechzig",
        "siebzig", "achtzig", "neunzig"]
ORD = {1: "ersten", 2: "zweiten", 3: "dritten", 7: "siebten", 8: "achten"}


def cardinal(n):
    """1..99 as one German word."""
    if n < 20:
        return ONES[n]
    t, o = divmod(n, 10)
    return TENS[t] if o == 0 else f"{ONES[o]}und{TENS[t]}"


def ordinal_dative(n):
    if n in ORD:
        return ORD[n]
    if n < 20:
        return ONES[n] + "ten"
    return cardinal(n) + "sten"


def date_words(iso):
    y, m, d = (int(x) for x in iso[:10].split("-"))
    return f"am {ordinal_dative(d)} {MONTHS[m - 1]} zweitausend{cardinal(y - 2000)}"


# Spelled out so the voice does not guess; keyed on the exact source strings.
REPLACE = [
    ("38-mm-Schlauch", "achtunddreißig-Millimeter-Schlauch"),
    ("65-Fuß-Katamaran", "fünfundsechzig-Fuß-Katamaran"),
    ("um 16 Uhr", "um sechzehn Uhr"),
    ("UKW", "U-K-W"),
]

# Best-effort respellings for a German voice; please listen and adjust.
ALIASES = [
    ("Pollença", "Pollensa"),
    ("Andratx", "Andratsch"),
    ("Alcúdia", "Alkudia"),
    ("Sóller", "Solje"),
    ("Maó", "Ma-oh"),
    ("Ratjada", "Ratschada"),
    ("Portinatx", "Portinatsch"),
    ("Vila Joiosa", "Wila Dschojosa"),
    ("Escullos", "Eskujos"),
    ("Águilas", "Agilas"),
    ("Astilleros", "Astiljeros"),
    ("Jabsco", "Dschabsko"),
    ("Gaviota", "Gawiota"),
    ("Revisor", "Rewisor"),
    ("invernaje", "Inwernache"),
    ("Melusina One", "Melusina Wan"),
    ("Tofiño", "Tofinjo"),
]


def notes():
    for path in sorted(glob.glob(os.path.join(SRC, "*.md"))):
        text = open(path).read()
        _, fm, body = text.split("---\n", 2)
        if "\nen_hash:" in text:  # logbook legs are not part of the series
            continue
        get = lambda k: re.search(rf'^{k}: "?(.*?)"?$', fm, re.M).group(1)
        yield os.path.basename(path)[:-3], get("title"), get("location"), get("date"), body


def clean_body(body):
    paras = [re.sub(r"\s*\n\s*", " ", p.strip()) for p in body.strip().split("\n\n")]
    out = []
    for p in paras:
        if p.startswith("!["):
            continue
        p = p.replace("*", "")
        for a, b in REPLACE:
            p = p.replace(a, b)
        out.append(p)
    return out


def build(title, location, date, body, breaks):
    header = f"Die Notizen des Skippers. {title}. {location}, {date_words(date)}."
    paras = clean_body(body)
    if breaks:
        parts = [header, '<break time="1.5s" />'] + [
            x for p in paras for x in (p, '<break time="1.0s" />')][:-1]
        return " ".join(parts) + "\n"
    return header + "\n\n" + "\n\n".join(paras) + "\n"


def pls():
    rows = "\n".join(
        f"  <lexeme>\n    <grapheme>{g}</grapheme>\n    <alias>{a}</alias>\n  </lexeme>"
        for g, a in ALIASES)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<lexicon version="1.0" xmlns="http://www.w3.org/2005/01/pronunciation-lexicon"\n'
            '         alphabet="ipa" xml:lang="de">\n' + rows + "\n</lexicon>\n")


def main():
    for sub in ("plain", "breaks"):
        os.makedirs(os.path.join(OUT, "skippers-notes", sub), exist_ok=True)
    count = 0
    for name, title, location, date, body in notes():
        for sub in ("plain", "breaks"):
            path = os.path.join(OUT, "skippers-notes", sub, name + ".txt")
            with open(path, "w") as f:
                f.write(build(title, location, date, body, sub == "breaks"))
        count += 1
    with open(os.path.join(OUT, "pronunciation.pls"), "w") as f:
        f.write(pls())
    print(f"{count} notes, {len(ALIASES)} pronunciation aliases -> {os.path.relpath(OUT, ROOT)}")


if __name__ == "__main__":
    main()
