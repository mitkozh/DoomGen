# Changelog

## 0.2.0 (not released yet)

This version is a new start. A map is now a list of parts, and `Map` replaces most of the old builder. [MIGRATION.md](MIGRATION.md) shows what became of the old names.

### Added

- Walls follow the exact outlines you give. Voronoi walls are now a style for a map or for single areas.
- Maps are checked before they are built. DoomGen knows how players move, which doors are locked and what each engine can do. Keys and ammo are checked for each skill and game mode, so a key that is only there on Hard does not count on Easy.
- New parts such as lifts, ramps, bridges, water, crushers, conveyors, teleporters, switches, patrols and moving walls.
- Whole layouts such as mazes, a hub with spokes, missions with keys, and arenas that are the same for every team.
- The common algorithms for generating levels, which can be combined freely. There are ways to find and link rooms, carve caves, make noise, spread things, grow missions, fit tiles and search for the best map. The [README](README.md#algorithms) lists them.
- Hills with `Terrain`.
- The name of a layout such as a maze stands for all of its rooms. `AreaGroup` gives other areas a name together.
- `Encounters` puts monsters on a map that get stronger on the way to the exit, with the ammo and health to beat them. `EnoughAmmo` checks that on any map.
- `RoomDetails` gives rooms skylights, lamps, stages, pits, columns and balconies. Layouts can have `frames` between rooms.
- `ThemeRegions` gives neighbouring rooms the same look.
- Rooms of a layout can `climb` from one to the next, with `drops` where players can only jump down. Doors and locks also work before stairs.
- Paths keep away from ledges that players would get stuck at.
- Batches of maps that get harder, with a manifest and a config for ViZDoom.
- `Batch.stream` makes maps in the background while agents train. It gives absolute paths and does not replace files with other contents: if a map from an earlier run is in the way, it raises `FileExistsError`. Use a new folder, or delete the old maps, when you change the settings.
- `repair` changes the parts of a map that do not work.
- Maps can be saved as JSON, and there is a JSON schema for language models and editors.
- Maps for GZDoom, Boom and vanilla Doom, not only for ViZDoom.
- Storeys above each other in GZDoom, with `Shaft` and `Elevator`.
- Mirrors, skies with a room behind them, and single walls with a look or an action of their own.
- Archives (`.pk3`) and ZScript for GZDoom.
- Names for tags, ids and script numbers. Scripts see them as constants and arrays.
- `ScatteredThings` and `SpawnSpots` can stay `near` another thing, such as the start of player 1.
- `may_overlap` for spawn spots in tight places that are used one at a time.
- Pictures of maps as SVG, also in notebooks, with a mark for every problem.
- `read_map` opens maps from any WAD, and `Map.from_wad` those that DoomGen made.
- The `doomgen` command. It only replaces the map it reads if `generate` gets the same `.wad` or `.pk3` with `-o`.
- Docs with a picture of every part, layout and algorithm.

### Changed

- Facts about actions, things and textures are read from the source code of ZDoom, GZDoom, Boom and Doom.
- Python 3.13 and 3.14 work, too.
- The same seed gives the same file on Windows, Linux and macOS. The bundled ZDBSP was built again for that, with fixes that `bin/zdbsp/build.py` lists.
- Nodes are also right on computers with ARM processors.
- Maps for Boom and vanilla Doom are only saved with nodes, because these engines cannot load them otherwise. If ZDBSP is missing or fails, `save`, `to_bytes`, `write_wad` and `doomgen generate` raise `CompilerError` and leave an existing file as it was. Maps for ViZDoom and GZDoom are still saved without nodes, with a warning.
- DoomGen reads and writes maps on its own and does not need `omgifol` any more.

### Removed

- The old builder methods, `Scenario`, `BatchGenerator`, `VoronoiMesh` and `MapTranslator`.
