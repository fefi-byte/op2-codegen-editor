# Englische Code-Bezeichner (editor#6)

Der englische Stand der Python-Quellen (`editor/`, `codegen/`, `mapview/`, `tests/`, `.forgejo/*.py` (seit editor#59 teils in `werkzeug/ci/*.py`), `op2editor*.py/.spec`)
ist vollständig aus dem deutschen Stand (main a7c29fb) erzeugt. Von Hand ist nichts geändert, außer was in `nachlauf.tsv` steht
(das Werkzeug wendet es selbst an). Vorbild: op2-ki#6.

## Neu erzeugen

```sh
# deutschen Stand holen (z. B. auf einem neueren main), dann:
export QT_QPA_PLATFORM=offscreen
export FREMD_QUELLEN=<OP2MappingLib>/bindings/python     # Namen des op2maplib-Bindings bleiben (falls Submodul fehlt)
python werkzeug/englisch/umbenennen.py .                  # Bericht, schreibt namen.tsv
python werkzeug/englisch/pruef.py .                       # Kollisionen je Datei, muss "0 Konflikte" melden
python werkzeug/englisch/umbenennen.py . --anwenden       # Quellen umschreiben, Module per git mv, Nachlauf
sh werkzeug/englisch/pruefen.sh                           # Syntax, pytest, ui_smoke (braucht config.ini, OP2MAPLIB_PATH)
```

Python mit PySide6/numpy (z. B. `~/venv/bin/python`), sonst fehlen deren Namen in der Fremdliste.

## Dateien

- `glossar.tsv`: Wortteil deutsch -> englisch. Bezeichner werden an `_` und CamelCase zerlegt, Stil bleibt (snake, Pascal, GROSS).
- `ausnahmen.tsv`: ganze Bezeichner -> Ziel (`=` bleibt). Vor allem Ausweichnamen, wo die Wortübersetzung ein Schlüsselwort,
  ein Builtin, eine Qt-Methode (z. B. `breite` -> `width` würde `QWidget.width()` überschreiben) oder einen in derselben Datei
  schon benutzten Namen ergäbe. Daher manche Namen mit `_` am Ende (`width_`, `path_` ...).
- `namen.tsv`: erzeugte Zuordnung alt -> neu.
- `nachlauf.tsv`: wörtliche Ersetzungen danach (Code in Strings für `python -c`, String-Schlüssel, die zu Feldnamen werden).
- `inventar.py`: Bestandsaufnahme der Namen, Fremdnamen (stdlib, PySide6, numpy, op2maplib-Binding).
- `pruef.py`: Kollisionsprüfung je Datei.
- `projekt_rundreise.py`: Projektdateien laden, Projektdaten + erzeugten Missionscode als JSON; auf altem und neuem Stand
  laufen lassen, Ausgaben vergleichen.

## Was deutsch bleibt

- Alle Strings: Schlüssel in `lang.*.ini`, `config.ini`, Projekt-/JSON-Felder, Nutzertexte, Objektnamen (`setObjectName`).
- Schlüsselwort-Argumente in `dict(...)` und `x.update(...)`: das sind Daten-Schlüssel (op2-ki-Aktionen im Projekt).
- Felder von `PlayerSpec`, die per `asdict` ins Projekt gehen (`op2ki_rolle`, `op2ki_startbasis`).
- Kommentare und Docstrings (nur Pfade umbenannter Module darin sind nachgezogen).
- Datendateien (`kachelgruppen.json`, `pakete.json`, `pakete_eigene.json`).

## Was zusätzlich umgeschrieben wird

- Platzhalter `{name}` in Strings und in den Werten von `lang.*.ini`, damit `tr(key, name=...)` weiter passt.
- Attributnamen als String in `getattr/setattr/hasattr/delattr`, Parameternamen in `pytest.mark.parametrize`.
- Modulpfade in Strings und Build-Dateien (`app.boeden` -> `app.grounds`).
- argparse (editor#28): `add_argument("--text-datei")` legt das Attribut `text_datei` an. Ist es umbenannt, bekommt der Aufruf
  `dest="text_file"` (und `metavar`, damit `--help` gleich bleibt); die Optionen auf der Kommandozeile bleiben deutsch
  (Workflows rufen `--titel`, `--ersetzen` ...). Positionsargumente: Name -> neu, `metavar` = alter Name.
- pytest-Knoten in Strings und Build-Dateien (`tests/test_suiten.py::test_editor_oberflaeche` -> `::test_editor_surface`).
- Attributnamen, die als String an eigene Helfer gehen (z. B. `stopwatch(maplib, "skizze", ...)` in
  `editor/tests/neukarte_messung.py`), erkennt das Werkzeug nicht: dafür `nachlauf.tsv`.
