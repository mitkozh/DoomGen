"""The interface of all playability checks."""

from __future__ import annotations

from abc import ABC, abstractmethod

from doomgen.construction.finished import FinishedSite
from doomgen.construction.movement import Movement


class Check(ABC):
    """Looks for one kind of mistake and reports it to the site."""

    @abstractmethod
    def run(self, site: FinishedSite, movement: Movement) -> None: ...
