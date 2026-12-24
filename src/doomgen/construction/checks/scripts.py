"""Checks on scripts."""

from __future__ import annotations

from doomgen.construction.checks.base import Check
from doomgen.construction.finished import FinishedSite
from doomgen.construction.movement import Movement
from doomgen.tools.compilers import CompilerError


class StarterCheck(Check):
    """Reports actions that start a script which is not in the map."""

    def run(self, site: FinishedSite, movement: Movement) -> None:
        for part, action in site.actions:
            options = action.options()
            number = options.get("script")
            if number and not options.get("map") and number not in site.scripts.numbers:
                site.warn(part, f"there is no script {number} for its action")


class ScriptCheck(Check):
    def run(self, site: FinishedSite, movement: Movement) -> None:
        if site.scripts.is_empty:
            return
        for numbers in site.numbers.values():
            for constant in numbers.collisions:
                message = f"several names become {constant}"
                site.problems.error("Scripts", message, "Rename one of them.")
        try:
            site.compile_scripts()
        except CompilerError as error:
            message, _, details = str(error).partition("\n")
            site.problems.error("Scripts", message.rstrip("."), details)
