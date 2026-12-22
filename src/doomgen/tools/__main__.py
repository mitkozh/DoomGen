"""Command line for the optional tools."""

from __future__ import annotations

import argparse

from doomgen.tools.acc import Acc


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m doomgen.tools")
    commands = parser.add_subparsers(dest="command", required=True)
    install = commands.add_parser("install", help="download an optional tool")
    install.add_argument("tool", choices=[Acc.name])
    install.add_argument(
        "--force", action="store_true", help="download it again if it is there"
    )
    arguments = parser.parse_args()
    print(f"acc is installed at {Acc().install(arguments.force)}")


if __name__ == "__main__":
    main()
