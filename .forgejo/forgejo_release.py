"""Legt ein Forgejo-Release an (oder ersetzt es) und laedt Dateien hoch.

Nur fuer den Workflow windows-exe.yml: Token ist das automatische Job-Token
(GITHUB_TOKEN), Server/Repo kommen aus GITHUB_SERVER_URL/GITHUB_REPOSITORY.

  python3 forgejo_release.py --tag lokal-main --ziel <sha> --vorab \
      --titel "..." --text-datei notiz.md dateien...

--ersetzen: vorhandenes Release samt Tag dieses Namens erst loeschen
(rollierendes Vorab-Release "lokal-main"). Ohne --ersetzen und mit vorhandenem
Release werden nur die Dateien ausgetauscht (Tag-Release v*).

Creates (or replaces) a Forgejo release and uploads assets, using the job's
automatic token. --ersetzen deletes an existing release and tag of that name
first (rolling prerelease); otherwise only the assets are replaced.
"""
import argparse
import json
import mimetypes
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path


def anfrage(methode, url, token, daten=None, kopf=None):
    k = {"Authorization": f"token {token}", "Accept": "application/json"}
    if kopf:
        k.update(kopf)
    if isinstance(daten, (dict, list)):
        daten = json.dumps(daten).encode()
        k["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=daten, method=methode, headers=k)
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            inhalt = r.read()
            return r.status, (json.loads(inhalt) if inhalt else None)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(errors="replace")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--ziel", required=True, help="Commit fuer neuen Tag / target commit")
    ap.add_argument("--titel", required=True)
    ap.add_argument("--text-datei")
    ap.add_argument("--vorab", action="store_true", help="prerelease")
    ap.add_argument("--ersetzen", action="store_true")
    ap.add_argument("dateien", nargs="+")
    a = ap.parse_args()

    token = os.environ["GITHUB_TOKEN"]
    api = (f"{os.environ['GITHUB_SERVER_URL'].rstrip('/')}/api/v1/repos/"
           f"{os.environ['GITHUB_REPOSITORY']}")
    tag_q = urllib.parse.quote(a.tag, safe="")
    text = Path(a.text_datei).read_text(encoding="utf-8") if a.text_datei else ""

    status, rel = anfrage("GET", f"{api}/releases/tags/{tag_q}", token)
    if status == 200 and a.ersetzen:
        s, t = anfrage("DELETE", f"{api}/releases/{rel['id']}", token)
        print(f"altes Release {a.tag} geloescht / old release deleted: {s}")
        if s not in (204, 404):
            sys.exit(f"Loeschen fehlgeschlagen / delete failed: {s} {t}")
        rel = None
    elif status != 200:
        rel = None
    if a.ersetzen:
        s, t = anfrage("DELETE", f"{api}/tags/{tag_q}", token)
        print(f"alter Tag {a.tag} / old tag: {s}")
        if s not in (204, 404):
            sys.exit(f"Tag-Loeschen fehlgeschlagen / tag delete failed: {s} {t}")

    if rel is None:
        s, rel = anfrage("POST", f"{api}/releases", token, {
            "tag_name": a.tag, "target_commitish": a.ziel, "name": a.titel,
            "body": text, "prerelease": a.vorab, "draft": False})
        if s != 201:
            sys.exit(f"Release anlegen fehlgeschlagen / create failed: {s} {rel}")
        print(f"Release {a.tag} angelegt / created: {rel['html_url']}")
    else:
        s, rel = anfrage("PATCH", f"{api}/releases/{rel['id']}", token, {
            "name": a.titel, "body": text, "prerelease": a.vorab})
        if s != 200:
            sys.exit(f"Release aendern fehlgeschlagen / update failed: {s} {rel}")
        print(f"Release {a.tag} vorhanden, Dateien werden ersetzt / exists: {rel['html_url']}")

    vorhanden = {x["name"]: x["id"] for x in rel.get("assets") or []}
    for d in map(Path, a.dateien):
        if d.name in vorhanden:
            anfrage("DELETE", f"{api}/releases/{rel['id']}/assets/{vorhanden[d.name]}", token)
        grenze = uuid.uuid4().hex
        typ = mimetypes.guess_type(d.name)[0] or "application/octet-stream"
        rumpf = (f"--{grenze}\r\nContent-Disposition: form-data; name=\"attachment\"; "
                 f"filename=\"{d.name}\"\r\nContent-Type: {typ}\r\n\r\n").encode() \
            + d.read_bytes() + f"\r\n--{grenze}--\r\n".encode()
        s, t = anfrage("POST", f"{api}/releases/{rel['id']}/assets?name="
                       f"{urllib.parse.quote(d.name)}", token, rumpf,
                       {"Content-Type": f"multipart/form-data; boundary={grenze}"})
        if s != 201:
            sys.exit(f"Hochladen fehlgeschlagen / upload failed: {d.name}: {s} {t}")
        print(f"hochgeladen / uploaded: {d.name} ({d.stat().st_size} Bytes)")


if __name__ == "__main__":
    main()
