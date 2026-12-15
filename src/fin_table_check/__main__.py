"""Module entrypoint for `python -m fin_table_check`."""

from __future__ import annotations

import sys

from fin_table_check.cli import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
