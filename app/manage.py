#!/usr/bin/env python
# trace: NFR-EN-01, NFR-EN-09, FR-060
"""Django command-line entry point (also used by the operator to run FR-060 load_initial_data)."""

import os
import sys


def main() -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
