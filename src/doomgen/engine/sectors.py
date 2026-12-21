"""Sector types in Doom and Boom, and the numbers that ZDoom has for them.

Boom puts a type into the lowest bits. The bits above can add damage, a secret,
friction and wind to it.
"""

from doomgen.engine.tables import SECTOR_BITS, SECTOR_DAMAGE, SECTOR_TYPES

_ALL_BITS = sum(SECTOR_BITS)
_KNOWN_BITS = sum(mask for mask, factor in SECTOR_BITS.items() if factor)
_NUMBERS = {0: 0} | {kind.special: number for number, kind in SECTOR_TYPES.items()}
[_SECRET] = (kind.special for kind in SECTOR_TYPES.values() if not kind.allows_bits)


def is_sector_type(number: int) -> bool:
    """Whether ZDoom knows this number of Doom or Boom."""
    kind, bits = _split(number)
    if bits & ~_KNOWN_BITS or kind and kind not in SECTOR_TYPES:
        return False
    return not (bits and kind) or SECTOR_TYPES[kind].allows_bits


def to_zdoom(number: int) -> int:
    """The number in Hexen format and UDMF; types that ZDoom does not know get 0."""
    kind, bits = _split(number)
    moved = sum((bits & mask) * factor for mask, factor in SECTOR_BITS.items())
    found = SECTOR_TYPES.get(kind)
    if found is None or bits and not found.allows_bits:
        return moved
    return found.special | moved


def from_zdoom(special: int) -> int | None:
    """The number in Doom and Boom, which some types of ZDoom do not have."""
    if special in _NUMBERS:
        return _NUMBERS[special]
    bits = sum(
        special // factor & mask for mask, factor in SECTOR_BITS.items() if factor
    )
    kind = _NUMBERS.get(special - to_zdoom(bits))
    return None if kind is None else kind | bits


def with_secret(number: int) -> int:
    """The same type, which also counts as a secret."""
    found = from_zdoom(to_zdoom(number) | _SECRET)
    assert found is not None, "secrets can be added to every type"
    return found


def sector_damage(number: int) -> int:
    """Health that players lose every time."""
    kind, bits = _split(number)
    if damage := SECTOR_DAMAGE.get(bits & max(SECTOR_DAMAGE)):
        return damage
    return SECTOR_TYPES[kind].damage if kind in SECTOR_TYPES else 0


def _split(number: int) -> tuple[int, int]:
    """The type without its bits, and the bits."""
    bits = number & _ALL_BITS
    return number - bits, bits
