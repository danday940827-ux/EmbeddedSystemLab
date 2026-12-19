# Pinned upstream game for the BLE experiment

Imported unchanged from [EmbeddedSystemLab at 8745b08](https://github.com/danday940827-ux/EmbeddedSystemLab/tree/8745b084e3c65c95034bed719ced43d447dfcaf3/final_project/SwingDetection/host)
on 2026-12-19. Exact file hashes and source revision are in `UPSTREAM.json`.

Includes the upstream game/core, regression tests, four charts and the shared song.
The song's original attribution is retained in `songs/CREDITS.md` (Pixel-boy,
Superpowers, CC0). The game was developed from the EmbeddedSystemLab project;
this snapshot does not claim new authorship of upstream work.

Relevant upstream changes:

- `ddb5562`: 1,000,000-point scoring, Hard (105 notes), Extreme (140 notes).
- `12950c1`: judge delayed/out-of-order swings in their swing-time order and
  recompute note disappearance consistently.

The BLE launcher places this snapshot before the stable host directory on its
Python module search path. Unchanged support modules such as `taiko_board`,
`board_events` and audio synthesis are imported from the stable host tree.
The upstream TCP restart change (`8745b08`, for macOS/Linux) is not needed by
BLE and is not copied over the stable `board_transport.py`.

No original Wi-Fi file is overwritten. `host/ble_game.py` supplies BLE status,
isolated configuration/logging and chart loading with the current Peak V1
80 ms accepted-peak spacing instead of the old detector's 500 ms warning.
This spacing is a detector constraint, not a promise of successful 125 ms play.
