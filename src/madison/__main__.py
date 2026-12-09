"""Shim temporal: ``python -m madison`` lanza Artificial Nirvana."""

from __future__ import annotations

from artificial_nirvana.bootstrap import main

if __name__ == "__main__":
    raise SystemExit(main())
