"""PyInstaller entry script: the frozen app has no console_scripts, so the spec
points here and this calls the same `main()` that `uv run financas` uses."""

from desktop.main import main

if __name__ == "__main__":
    raise SystemExit(main())
