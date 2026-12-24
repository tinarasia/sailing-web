#!/usr/bin/env python3
"""Voice the German Skipper's Notes with the ElevenLabs text-to-speech API.

Reads the scripts made by make_tts.py (_tts/de/skippers-notes/{plain,breaks}/)
and writes one MP3 per note to _tts/out/ (git-ignored, not published).

  python _tools/tts_elevenlabs.py --voice-id <ID>                 # plan only
  python _tools/tts_elevenlabs.py --voice-id <ID> --run           # voice the 3 pilot notes
  python _tools/tts_elevenlabs.py --voice-id <ID> --notes all --run

Nothing is sent and no credits are used unless --run is given.

The API key is read from the environment variable ELEVENLABS_API_KEY. It is
never printed, written to a file or passed on the command line. Standard
library only, so it runs on Windows without installing anything.

Variants: "breaks" uses <break> pauses (Multilingual v2, Flash, Turbo);
"plain" is punctuation-only (Eleven v3 / v4, which do not support <break>).
The default follows the model.
"""
import argparse
import http.client
import json
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.request
import uuid

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
TTS_DIR = os.path.join(ROOT, "_tts", "de")
PILOT = [
    "2025-05-06-on-a-long-carried-package-and-a-long-suffering-toilet",
    "2025-05-27-on-small-feet-and-a-companionway-conquered",
    "2026-04-24-on-heavy-weather-and-being-owed-an-apology",
]


def die(msg):
    sys.exit("error: " + msg)


def pick_notes(variant, which):
    folder = os.path.join(TTS_DIR, "skippers-notes", variant)
    available = sorted(f[:-4] for f in os.listdir(folder) if f.endswith(".txt"))
    if which == ["all"]:
        return available
    names = PILOT if which == ["pilot"] else which
    missing = [n for n in names if n not in available]
    if missing:
        die("unknown note(s): " + ", ".join(missing))
    return names


def request(url, api_key, *, data=None, headers=None, retries=4):
    hdrs = {"xi-api-key": api_key, **(headers or {})}
    for attempt in range(retries):
        req = urllib.request.Request(url, data=data, headers=hdrs, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                return resp.read(), resp.headers
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")[:400]
            if e.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                time.sleep(2 ** (attempt + 1))
                continue
            die(f"HTTP {e.code} from the API: {body}")
        except urllib.error.URLError as e:
            if attempt < retries - 1:
                time.sleep(2 ** (attempt + 1))
                continue
            die(f"could not reach the API: {e.reason}")
        except (OSError, http.client.HTTPException) as e:
            # The request went out but the reply broke off. Sending it again
            # could be billed twice, so stop and let the user decide.
            die(f"connection lost while waiting for the reply ({e!r}); "
                "check your ElevenLabs history before running again")


def upload_dictionary(api, api_key, path, name):
    boundary = uuid.uuid4().hex
    body = b""
    for field, value in (("name", name),):
        body += (f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"\r\n\r\n{value}\r\n').encode()
    with open(path, "rb") as f:
        content = f.read()
    ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
    body += (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
             f'filename="{os.path.basename(path)}"\r\nContent-Type: {ctype}\r\n\r\n').encode()
    body += content + f"\r\n--{boundary}--\r\n".encode()
    raw, _ = request(f"{api}/v1/pronunciation-dictionaries/add-from-file", api_key, data=body,
                     headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    info = json.loads(raw)
    return info["id"], info["version_id"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--voice-id", required=True, help="ElevenLabs voice ID (from your voice library)")
    ap.add_argument("--model", default="eleven_multilingual_v2")
    ap.add_argument("--variant", choices=["plain", "breaks"], help="default: plain for v3/v4, else breaks")
    ap.add_argument("--notes", nargs="+", default=["pilot"],
                    help='"pilot" (3 notes, default), "all", or file names without .txt')
    ap.add_argument("--out", default=os.path.join(ROOT, "_tts", "out"))
    ap.add_argument("--stability", type=float, help="default 0.45 (v3/v4: 0.5)")
    ap.add_argument("--similarity", type=float, default=0.75)
    ap.add_argument("--style", type=float, default=0.0)
    ap.add_argument("--speed", type=float, default=0.93)
    ap.add_argument("--no-speaker-boost", action="store_true")
    ap.add_argument("--dictionary-id", help="existing pronunciation dictionary ID")
    ap.add_argument("--dictionary-version", help="its version ID")
    ap.add_argument("--upload-dictionary", action="store_true",
                    help="upload _tts/de/pronunciation.pls first and use it (only with --run)")
    ap.add_argument("--output-format", default="mp3_44100_128")
    ap.add_argument("--force", action="store_true", help="overwrite existing MP3 files")
    ap.add_argument("--run", action="store_true", help="really call the API (uses credits)")
    ap.add_argument("--api-base", default="https://api.elevenlabs.io", help=argparse.SUPPRESS)
    args = ap.parse_args()

    v3 = args.model.startswith(("eleven_v3", "eleven_v4"))
    variant = args.variant or ("plain" if v3 else "breaks")
    if v3 and variant == "breaks":
        print("warning: v3/v4 do not support <break> tags; use --variant plain", file=sys.stderr)
    names = pick_notes(variant, args.notes)
    folder = os.path.join(TTS_DIR, "skippers-notes", variant)
    texts = {n: open(os.path.join(folder, n + ".txt"), encoding="utf-8").read().strip() for n in names}
    chars = sum(len(t) for t in texts.values())

    stability = args.stability if args.stability is not None else (0.5 if v3 else 0.45)
    settings = {"stability": stability, "similarity_boost": args.similarity,
                "style": args.style, "use_speaker_boost": not args.no_speaker_boost}
    if not v3:
        settings["speed"] = args.speed

    print(f"model {args.model}, variant {variant}, voice {args.voice_id}")
    print(f"settings {json.dumps(settings)}")
    print(f"{len(names)} note(s), {chars} characters (about {chars} credits):")
    for n in names:
        done = os.path.exists(os.path.join(args.out, n + ".mp3")) and not args.force
        print(f"  {n}  {len(texts[n])} chars" + ("  [exists, skipped]" if done else ""))
    if not args.run:
        print("\nplan only, nothing sent. Add --run to voice them.")
        return

    api_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not api_key:
        die("ELEVENLABS_API_KEY is not set in the environment")
    os.makedirs(args.out, exist_ok=True)

    locators = []
    if args.upload_dictionary:
        did, ver = upload_dictionary(args.api_base, api_key, os.path.join(TTS_DIR, "pronunciation.pls"),
                                     "skippers-notes-de")
        print(f"uploaded pronunciation dictionary {did} (version {ver})")
        locators = [{"pronunciation_dictionary_id": did, "version_id": ver}]
    elif args.dictionary_id and args.dictionary_version:
        locators = [{"pronunciation_dictionary_id": args.dictionary_id, "version_id": args.dictionary_version}]

    for n in names:
        path = os.path.join(args.out, n + ".mp3")
        if os.path.exists(path) and not args.force:
            continue
        payload = {"text": texts[n], "model_id": args.model, "voice_settings": settings}
        if locators:
            payload["pronunciation_dictionary_locators"] = locators
        url = f"{args.api_base}/v1/text-to-speech/{args.voice_id}?output_format={args.output_format}"
        audio, headers = request(url, api_key, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json", "Accept": "audio/mpeg"})
        # Write beside the target first, so a cut-off write is never taken
        # for a finished MP3 and skipped next time.
        with open(path + ".part", "wb") as f:
            f.write(audio)
        os.replace(path + ".part", path)
        used = headers.get("character-cost", "")
        # One line per note, written at once, so spent credits stay on record
        # even if a later note fails.
        entry = {"note": n, "chars": len(texts[n]), "bytes": len(audio), "character_cost": used}
        with open(os.path.join(args.out, "manifest.json"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"model": args.model, "variant": variant, "voice_id": args.voice_id,
                                "settings": settings, "notes": [entry]}, ensure_ascii=False) + "\n")
        print(f"  wrote {os.path.relpath(path, ROOT)} ({len(audio) // 1024} KB)")

    print("done.")


if __name__ == "__main__":
    main()
