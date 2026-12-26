"""Playing built maps in ViZDoom."""

from __future__ import annotations

import math
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import vizdoom
from numpy.typing import NDArray
from vizdoom import Button, GameVariable

from doomgen import BuiltMap, write_wad

NEAR = 16
"""When a corner of a route counts as reached."""
DOOR_TICS = 140

BUTTONS = ["MOVE_FORWARD", "USE", "TURN_LEFT_RIGHT_DELTA", "ATTACK"]

FREEDOOM = Path(vizdoom.__file__).parent / "freedoom2.wad"

# Games that start at the same time crash when they all try to make this folder.
Path("_vizdoom").mkdir(exist_ok=True)

Position = tuple[float, float]


class Game:
    """One running map with a player that can be steered.

    With `inspect`, `state` also lists the sectors and things of the map.
    """

    def __init__(self, built: BuiltMap, folder: Path, inspect: bool = False):
        path = folder / "map.wad"
        assert write_wad(path, [built])
        self._game = game = vizdoom.DoomGame()
        game.set_doom_scenario_path(str(path))
        game.set_doom_game_path(str(FREEDOOM))
        game.set_doom_map(built.data.name)
        game.set_window_visible(False)
        game.set_seed(1)
        game.set_screen_resolution(vizdoom.ScreenResolution.RES_160X120)
        game.set_sectors_info_enabled(inspect)
        game.set_objects_info_enabled(inspect)
        game.set_available_buttons([getattr(Button, name) for name in BUTTONS])
        game.set_map_exit_reward(1)
        game.init()
        self.state = game.get_state()

    def __enter__(self) -> Game:
        return self

    def __exit__(self, *_: object) -> None:
        self._game.close()

    @property
    def position(self) -> Position:
        read = self._game.get_game_variable
        return read(GameVariable.POSITION_X), read(GameVariable.POSITION_Y)

    @property
    def height(self) -> float:
        height: float = self._game.get_game_variable(GameVariable.POSITION_Z)
        return height

    @property
    def health(self) -> float:
        health: float = self._game.get_game_variable(GameVariable.HEALTH)
        return health

    @property
    def damage_dealt(self) -> float:
        damage: float = self._game.get_game_variable(GameVariable.DAMAGECOUNT)
        return damage

    @property
    def ammo(self) -> float:
        """That of the weapon in the player's hands."""
        ammo: float = self._game.get_game_variable(GameVariable.SELECTED_WEAPON_AMMO)
        return ammo

    @property
    def reward(self) -> float:
        reward: float = self._game.get_total_reward()
        return reward

    @property
    def is_over(self) -> bool:
        """Whether the player left the map or died."""
        return bool(self._game.is_episode_finished())

    @property
    def objects(self) -> list[str]:
        """Names of the things that are left, with `inspect`."""
        return [thing.name for thing in self._game.get_state().objects]

    def positions(self, name: str) -> list[Position]:
        """Where all things of a class are now, with `inspect`."""
        return [
            (thing.position_x, thing.position_y)
            for thing in self._game.get_state().objects
            if thing.name == name
        ]

    def heights(self, sector: int) -> tuple[float, float]:
        """Where floor and ceiling of a sector are now, with `inspect`."""
        found = self._game.get_state().sectors[sector]
        return found.floor_height, found.ceiling_height

    @property
    def secrets_found(self) -> int:
        return int(self._game.get_game_variable(GameVariable.SECRETCOUNT))

    @property
    def picture(self) -> NDArray[Any]:
        """What the player sees."""
        picture: NDArray[Any] = self._game.get_state().screen_buffer
        return picture

    def wait(self, tics: int) -> None:
        self._game.set_action([])
        self._game.advance_action(tics, True)

    def shoot(self, tics: int) -> None:
        self._game.set_action([0, 0, 0, 1])
        self._game.advance_action(tics, True)

    def walk(self, route: Sequence[Position], tics: int = 1500) -> bool:
        """Follow `route`, opening doors on the way; False if the map or the time ends."""
        is_stuck = False
        door_opens = 0
        for target in route:
            while (distance := math.dist(self.position, target)) > NEAR:
                if tics <= 0 or self.is_over:
                    return False
                use = is_stuck and door_opens <= 0
                before = self.position
                steps = min(8, 1 + int(distance / 32))
                self._step_towards(target, steps, use)
                is_stuck = math.dist(before, self.position) < 0.5
                door_opens = DOOR_TICS if use else door_opens - steps - 2
                tics -= steps + 2
        return True

    def move_to(self, place: Position) -> None:
        """Appear at another place in the next tic."""
        self._game.send_game_command("warp {:.0f} {:.0f}".format(*place))

    def step(self, *buttons: str) -> None:
        """Hold some buttons for a single tic."""
        self._game.set_action([button in buttons for button in BUTTONS])
        self._game.advance_action(1, True)

    def _step_towards(self, target: Position, steps: int, use: bool) -> None:
        x, y = self.position
        wanted = math.degrees(math.atan2(target[1] - y, target[0] - x))
        turn = (wanted - self._game.get_game_variable(GameVariable.ANGLE) + 180) % 360
        self._game.set_action([0, 0, 180 - turn])
        self._game.advance_action(1, True)
        if self.is_over:
            return
        self._game.set_action([1, int(use), 0])
        self._game.advance_action(steps + 1, True)
