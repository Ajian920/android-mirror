"""Helper executable entry point used by the in-app auto updater."""

from __future__ import annotations

import sys

from src.selfupdate import updater_main

if __name__ == "__main__":
    sys.exit(updater_main(sys.argv[1:]))
