"""Desktop app — entrypoint, startup bootstrap, and the PySide6 main window.

This is the top of the dependency chain (`desktop → core ← db`): it wires the
database bootstrap and logging to the Qt UI. It is the only package allowed to
import both Qt and SQLAlchemy-backed collaborators.
"""

__version__ = "0.15.0"
