#!/usr/bin/env python
# trace: FR-060, NFR-OM-04
"""Django command line entry point (working directory: app/)."""

import os
import sys


def main() -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
