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


def api_request(method_, url, token, data_=None, head_=None):
    k = {"Authorization": f"token {token}", "Accept": "application/json"}
    if head_:
        k.update(head_)
    if isinstance(data_, (dict, list)):
        data_ = json.dumps(data_).encode()
        k["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data_, method=method_, headers=k)
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            content = r.read()
            return r.status, (json.loads(content) if content else None)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(errors="replace")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--ziel", dest="target_", metavar="ZIEL", required=True, help="Commit fuer neuen Tag / target commit")
    ap.add_argument("--titel", dest="title_", metavar="TITEL", required=True)
    ap.add_argument("--text-datei", dest="text_file", metavar="TEXT_DATEI")
    ap.add_argument("--vorab", dest="ahead", action="store_true", help="prerelease")
    ap.add_argument("--ersetzen", dest="replace_", action="store_true")
    ap.add_argument("file_list", metavar="dateien", nargs="+")
    a = ap.parse_args()

    token = os.environ["GITHUB_TOKEN"]
    api = (f"{os.environ['GITHUB_SERVER_URL'].rstrip('/')}/api/v1/repos/"
           f"{os.environ['GITHUB_REPOSITORY']}")
    tag_q = urllib.parse.quote(a.tag, safe="")
    text = Path(a.text_file).read_text(encoding="utf-8") if a.text_file else ""

    status, rel = api_request("GET", f"{api}/releases/tags/{tag_q}", token)
    if status == 200 and a.replace_:
        s, t = api_request("DELETE", f"{api}/releases/{rel['id']}", token)
        print(f"altes Release {a.tag} geloescht / old release deleted: {s}")
        if s not in (204, 404):
            sys.exit(f"Loeschen fehlgeschlagen / delete failed: {s} {t}")
        rel = None
    elif status != 200:
        rel = None
    if a.replace_:
        s, t = api_request("DELETE", f"{api}/tags/{tag_q}", token)
        print(f"alter Tag {a.tag} / old tag: {s}")
        if s not in (204, 404):
            sys.exit(f"Tag-Loeschen fehlgeschlagen / tag delete failed: {s} {t}")

    if rel is None:
        s, rel = api_request("POST", f"{api}/releases", token, {
            "tag_name": a.tag, "target_commitish": a.target_, "name": a.title_,
            "body": text, "prerelease": a.ahead, "draft": False})
        if s != 201:
            sys.exit(f"Release anlegen fehlgeschlagen / create failed: {s} {rel}")
        print(f"Release {a.tag} angelegt / created: {rel['html_url']}")
    else:
        s, rel = api_request("PATCH", f"{api}/releases/{rel['id']}", token, {
            "name": a.title_, "body": text, "prerelease": a.ahead})
        if s != 200:
            sys.exit(f"Release aendern fehlgeschlagen / update failed: {s} {rel}")
        print(f"Release {a.tag} vorhanden, Dateien werden ersetzt / exists: {rel['html_url']}")

    present = {x["name"]: x["id"] for x in rel.get("assets") or []}
    for d in map(Path, a.file_list):
        if d.name in present:
            api_request("DELETE", f"{api}/releases/{rel['id']}/assets/{present[d.name]}", token)
        limit = uuid.uuid4().hex
        type_name = mimetypes.guess_type(d.name)[0] or "application/octet-stream"
        body = (f"--{limit}\r\nContent-Disposition: form-data; name=\"attachment\"; "
                 f"filename=\"{d.name}\"\r\nContent-Type: {type_name}\r\n\r\n").encode() \
            + d.read_bytes() + f"\r\n--{limit}--\r\n".encode()
        s, t = api_request("POST", f"{api}/releases/{rel['id']}/assets?name="
                       f"{urllib.parse.quote(d.name)}", token, body,
                       {"Content-Type": f"multipart/form-data; boundary={limit}"})
        if s != 201:
            sys.exit(f"Hochladen fehlgeschlagen / upload failed: {d.name}: {s} {t}")
        print(f"hochgeladen / uploaded: {d.name} ({d.stat().st_size} Bytes)")


if __name__ == "__main__":
    main()
