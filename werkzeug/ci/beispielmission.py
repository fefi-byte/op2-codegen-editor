"""Baut eine Beispielmission ohne Oberflaeche (fuer Forgejo Actions).

Weg wie im Editor: Demo-Mission -> generate_levelmain -> Missionsordner
(mission_project.write_mission_folder, mit Briefing) -> build.build_folder
(unter Linux clang-cl + xwin). Aufruf:

    python werkzeug/ci/beispielmission.py <zielordner>

Builds an example mission headlessly (for Forgejo Actions), the same way the
editor does: demo mission -> generated mission.cpp -> mission folder -> DLL.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "codegen"))
sys.path.insert(0, str(ROOT / "editor"))

from build import build_folder  # noqa: E402
from codegen import generate_levelmain  # noqa: E402
from demo_mission import build_demo  # noqa: E402
from app import mission_project  # noqa: E402


def main() -> int:
    target_ = Path(sys.argv[1] if len(sys.argv) > 1 else "beispielmission").resolve()
    cpp = generate_levelmain(build_demo())
    mission_project.write_mission_folder(
        target_,
        mission_name="CI Beispiel",
        map_name="on1_01.map",
        project_data={},
        level_main_cpp=cpp,
        map_source=None,
        dll_basename="cCIBeispiel",
        briefing="Beispielmission aus Forgejo Actions.\nExample mission from Forgejo Actions.",
    )
    dll = build_folder(target_)
    print(f"DLL {dll} {dll.stat().st_size} Bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
