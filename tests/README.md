# Inventory Sorter Tests

These tests protect the sorter’s release patcher and its inventory-button GFX edits. They run locally with Python and use small in-memory/temp fixtures; they do **not** launch LEGO Universe, contact a server, or modify the installed client.

If you’re using the mod rather than contributing to its development, you can ignore the test files; they are only for checking code changes.

## Test files

- [`test_inventory_button_gfx.py`](./test_inventory_button_gfx.py) checks the GFX button-tree transformation: reuse of existing icon/highlight assets, expected interaction-state labels and placement, idempotent patching, and rejection of an incomplete pre-existing button.
- [`test_inventory_sort_patcher.py`](./test_inventory_sort_patcher.py) checks patcher behavior: configuration path round-trips and errors, safe/idempotent source injection and refresh, category metadata extraction and validation, built-in button/resize wiring, and backup/replacement handling (including read-only destinations). It does not run FFDec against a real client or prove that the generated GFX works in-game.
- [`test_phase1_swaps.py`](./test_phase1_swaps.py) is a standalone check of category priority, alphabetical ordering and deterministic fallbacks, plus the simulated server-swap sequence across permutations. It exhaustively checks sizes 1–7 (5,913 permutations). Run it when changing sort ordering or swap-queue planning; it is not part of unittest discovery.

## Running the unit tests

From the `LU_Client_Inventory_Sorter` mod root, make the patcher and dev modules importable and run unittest discovery:

```powershell
$env:PYTHONPATH = (Join-Path (Get-Location) 'patcher')
python -m unittest discover -s dev/tests -v
```

Run this after changing the release patcher, its GFX button transformation, or related tests. To run only one test module, use its filename as the discovery pattern, for example:

```powershell
python -m unittest discover -s dev/tests -p 'test_inventory_button_gfx.py' -v
```

For the standalone ordering/swap check, still from the mod root:

```powershell
python .\dev\tests\test_phase1_swaps.py
```

Run the standalone check whenever item category ordering, sort tie-breaks, or move-sequence generation changes. It prints the checks and permutation counts as it runs; a failed assertion or nonzero exit code means a regression.

## What these checks do not replace

Passing Python tests does not validate FFDec export/import, patching against a particular client’s `inventory.gfx` and `cdclient.fdb`, installation, or live behavior. For a configured local release workflow, use the patcher’s non-installing validation first from the mod root:

```powershell
python .\patcher\inventory_sort_patcher.py --dry-run
```

Only run the patcher without `--dry-run` when you intend to install/update the client files and have closed the game. Visual button behavior and sorter operation still require in-game testing when those changes are in scope.
