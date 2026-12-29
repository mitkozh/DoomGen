"""What players can shoot with the things that they find."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping

from doomgen.engine.tables import START_ITEMS, SUPPLIES, WEAPONS


class Arsenal:
    """The weapons and the ammo of a player, at first those of a new game.

    What monsters drop is extra.
    """

    def __init__(self, items: Iterable[str] = ()):
        self._weapons = {name for name in START_ITEMS if name in WEAPONS}
        self._ammo: Counter[str] = Counter(
            {name: amount for name, amount in START_ITEMS.items() if name in SUPPLIES}
        )
        for item in items:
            self.add(item)

    def copy(self) -> Arsenal:
        """Try pickups without counting them before they are placed."""
        other = Arsenal()
        other._weapons = self._weapons.copy()
        other._ammo = self._ammo.copy()
        return other

    def add(self, item: str, count: int = 1) -> None:
        """Pick up something, given by its class name."""
        if weapon := WEAPONS.get(item):
            self._weapons.add(item)
            self._ammo[weapon.ammo] += count * weapon.given
        elif supply := SUPPLIES.get(item):
            self._ammo[supply.kind] += count * supply.amount

    @property
    def damage(self) -> float:
        """All that the ammo can do if every shot hits."""
        return sum(
            self._ammo[kind] * damage for kind, damage in self._damage_by_ammo.items()
        )

    def useful_ammo(self) -> dict[str, list[tuple[str, float]]]:
        """The items for each kind of ammo with their damage, the largest first."""
        return {
            kind: sorted(
                (
                    (name, supply.amount * damage)
                    for name, supply in SUPPLIES.items()
                    if supply.kind == kind
                ),
                key=lambda item: -item[1],
            )
            for kind, damage in sorted(self._damage_by_ammo.items())
        }

    @property
    def _damage_by_ammo(self) -> Mapping[str, float]:
        """What one unit does in the weapon that makes the most of it."""
        best: dict[str, float] = {}
        for name in self._weapons:
            weapon = WEAPONS[name]
            by_unit = weapon.damage / weapon.used
            best[weapon.ammo] = max(by_unit, best.get(weapon.ammo, 0))
        return best
