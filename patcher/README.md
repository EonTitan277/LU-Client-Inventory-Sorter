# Items Sorter Release Patcher

This patcher modifies a user's own `inventory.gfx`. It does not contain or distribute the original GFX.

## Requirements

- Python 3.9 or newer
- FFDec 11 or newer with script export/import and SWF XML import/export support
- Java 17 or newer when using `ffdec.jar`

FFDec `ffdec-cli.exe` on Windows can be used directly. On Linux and macOS, use `ffdec.jar` with a Java runtime or provide an FFDec executable/launcher.

## Configuration

The patcher stores successful selections in `inventory_sort_patcher.json` beside this script. Set `assembly_root` to the LCDR Assembly checkout directory containing `Cargo.toml`; the patcher runs its `assembly-fdb` converter on each run. Rust/Cargo must be installed and able to build that checkout. JSON support is built into Python, so no additional Python package is needed.

The patcher displays an animated progress bar in interactive terminals and phase-by-phase progress lines when output is redirected. Use `--no-progress` to disable it.

Set `category_order` to all six category names in the desired order: `healing`, `armor_restoration`, `imagination_restoration`, `other`, `gear`, and `weapons`. The default list preserves the original order. Category names are case-insensitive; unknown names and duplicates are ignored, but omitting a required category is an error. The patcher embeds the resulting order as numeric ranks in the GFX, so changing the config requires rerunning the patcher.

Command-line options override the saved values:

```text
--client-root PATH
--assembly-root PATH
--ffdec PATH
--java PATH
--config PATH
--dry-run
--no-progress
```

Example:

```pwsh
python .\inventory_sort_patcher.py --client-root "C:\Games\LEGO Universe\LEGO Universe (unpacked)" --assembly-root "C:\Games\LEGO Universe\LCDR\Assembly" --ffdec "C:\Games\LEGO Universe\ffdec_26.6.0_nightly3768\ffdec-cli.exe"
```

Example on Linux/macOS:

```sh
python ./inventory_sort_patcher.py --client-root /path/to/LUClient(unpacked) --assembly-root /path/to/LCDR/Assembly --ffdec /path/to/ffdec.jar --java /path/to/java
```

## Behavior

The patcher:

1. Detects `inventory.gfx` in `client/res/ui/ingame` and `res/ui/ingame`.
2. Locates and validates `cdclient.fdb`, then uses LCDR Assembly's `fdb-to-sqlite` example to derive restoration LOT categories on every run. The database and generated metadata are temporary; neither is bundled or cached.
3. Exports the two target scripts with FFDec.
4. Requires each insertion anchor to occur exactly once.
5. Injects maintainable mod-owned fragments with stable begin/end markers, including category metadata generated from the current FDB. Re-running the patcher refreshes that metadata in an already-patched GFX when the FDB has changed.
6. Imports the scripts, then uses `inventory_button_gfx.py` and FFDec's `-swf2xml`/`-xml2swf` commands to add a built-in button Sprite to the InventoryWindow timeline. The new Sprite reuses Image 20 and Shape 21 and is placed as the named `buttonSort` instance.
7. Exports the result again to verify the generated category metadata, original surrounding code, and built-in button structure.
8. Preserves each destination GFX as a timestamped backup inside the mod root's `backup/` directory. If the destination is read-only, temporarily clears its read-only attribute for replacement and restores it on the patched GFX.
9. Synchronizes every detected duplicate `inventory.gfx` copy.
10. Cleans temporary database, export, XML, and verification files.

If the selected GFX is already fully patched, the patcher reports that no changes are needed. A partially patched GFX is rejected rather than guessed.
If installation still fails, close the game and any other program using the GFX, then check that the destination and its parent directory are writable.
