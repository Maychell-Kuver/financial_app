# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec: Windows onedir, windowed build of Finanças.

Build with `uv run pyinstaller financas.spec --noconfirm` (or scripts/build_release.ps1).
Output: dist/financas/financas.exe. Data (financas.db, financas.log) is written
next to the .exe by db.session.get_app_dir(), outside `_internal/`.
"""

from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH)
MIGRATIONS = ROOT / "packages" / "db" / "src" / "db" / "migrations"

# Alembic loads env.py and versions/*.py from disk at runtime (not through
# imports), so they ship as data; they in turn import db/core modules that the
# static analysis cannot see, hence the collected submodules below.
datas = [(str(MIGRATIONS), "db/migrations")]
hiddenimports = (
    collect_submodules("db")
    + collect_submodules("core")
    + collect_submodules("ui")
    + collect_submodules("desktop")
    # logging.config: imported only by migrations/env.py, which is loaded as data.
    + ["sqlalchemy.dialects.sqlite", "alembic.ddl.sqlite", "logging.config"]
)

a = Analysis(
    [str(ROOT / "packaging" / "entry.py")],
    pathex=[
        str(ROOT / "packages" / "core" / "src"),
        str(ROOT / "packages" / "db" / "src"),
        str(ROOT / "packages" / "ui" / "src"),
        str(ROOT / "apps" / "desktop" / "src"),
    ],
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["pytest", "hypothesis", "xdist"],
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="financas",
    console=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    name="financas",
)
