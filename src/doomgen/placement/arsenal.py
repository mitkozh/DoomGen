"""What players can shoot with the things that they find."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable

from doomgen.engine.tables import START_ITEMS, SUPPLIES, WEAPONS, Weapon

AMMO = frozenset(weapon.ammo for weapon in WEAPONS.values())
ARMS = frozenset(WEAPONS).union(
    name for name, supply in SUPPLIES.items() if supply.kind in AMMO
)
"""The class names of all weapons and ammo."""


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
        if not count:
            return
        if weapon := WEAPONS.get(item):
            self._weapons.add(item)
            self._ammo[weapon.ammo] += count * weapon.given
        elif supply := SUPPLIES.get(item):
            self._ammo[supply.kind] += count * supply.amount

    @property
    def damage(self) -> float:
        """All that the ammo can do if every shot hits."""
        return sum(
            _damage(weapons, self._ammo[kind])
            for kind, weapons in self._weapons_by_ammo.items()
        )

    def useful_ammo(self) -> dict[str, list[tuple[str, float]]]:
        """The extra damage from each pickup, the largest first."""
        items = {}
        for kind, weapons in sorted(self._weapons_by_ammo.items()):
            amount = self._ammo[kind]
            before = _damage(weapons, amount)
            sizes = [
                (name, _damage(weapons, amount + supply.amount) - before)
                for name, supply in SUPPLIES.items()
                if supply.kind == kind
            ]
            items[kind] = sorted(sizes, key=lambda item: -item[1])
        return items

    @property
    def _weapons_by_ammo(self) -> dict[str, list[Weapon]]:
        """Weapons that share ammo, the most efficient first."""
        groups = defaultdict(list)
        for name in self._weapons:
            weapon = WEAPONS[name]
            groups[weapon.ammo].append(weapon)
        for weapons in groups.values():
            weapons.sort(key=lambda weapon: -weapon.damage / weapon.used)
        return groups


def _damage(weapons: list[Weapon], amount: int) -> float:
    """Best mix of whole shots, with weapons in order of efficiency.

    For every `best.used` shots from another weapon, we can fire `other.used`
    shots from the best one for the same ammo and at least as much damage.
    """
    best = weapons[0]
    if len(weapons) == 1:
        return (amount // best.used) * best.damage
    other = weapons[-1]
    limit = min(amount // other.used, best.used - 1)
    return max(
        shots * other.damage + _damage(weapons[:-1], amount - shots * other.used)
        for shots in range(limit + 1)
    )
