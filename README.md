# 📦 LU Client Items Sorter

>I would like to thank **u/Terrible-Pop-6705** for rage-baiting me into going back and figuring out how to make a client-side items sorter mod... 😤 And I would like to thank **Xiphoseer** for pointing me in the right direction on which asset to modify! 💖

**LU Client Items Sorter** is the _**client-side**_ sucessor to my [DLU Inventory Sorter Mod](https://github.com/EonTitan277/DLU-Inventory-Sorter-Mod), meaning it works on *any* server!

It adds a **Sort** button to the Items tab of the Backpack. By default, items are sorted in this order:
1. ❤️‍🩹 Healing
2. 🛡️ Armor restoration
3. 💡 Imagination restoration
4. 🧩 Other
5. 👔 Gear
6. ⚔️ Weapons

### Customize the category order

Edit `category_order` in `patcher\inventory_sort_patcher.json` to arrange all six categories. Use these names: `healing`, `armor_restoration`, `imagination_restoration`, `other`, `gear`, and `weapons`. The default list shown above is used when the setting is omitted. Names are case-insensitive; unknown names and duplicates are ignored, while missing required categories produce an error. Rerun the patcher to bake the selected order into the client mod.

## Requirements

- 📂 An unpacked LEGO Universe client containing `inventory.gfx` and `cdclient.fdb`.
- 🐍 Python 3.9 or newer.
- 🔓 FFDec 11 or newer, with script and SWF XML import/export support. The FFDec CLI can be used directly; if using `ffdec.jar`, Java 17 or newer is also required.
- 👷 A local checkout of [LCDR Assembly](../../LCDR/Assembly) with Rust/Cargo installed. The patcher uses its `assembly-fdb` converter to read the client's database and generate category data.

## Install (Windows)

1. **Close LEGO Universe** and any program that may have the client files open.
2. Make sure the requirements above are available on your computer.
3. Open `patcher\`, run PowerShell in that directory, and issue this command:

   ```powershell
   cp inventory_sort_patcher.json.example inventory_sort_patcher.json
   ```
4. Open the newly copied `inventory_sort_patcher.json` and update the paths for your setup:
   - `client_root`: your unpacked LU client directory.
   - `assembly_root`: the LCDR Assembly directory containing `Cargo.toml`.
   - `ffdec`: the FFDec CLI executable, or the `ffdec.jar` path.
   - `java`: the Java executable path if using `ffdec.jar`; otherwise it can be `null`.
5. Open PowerShell in this mod's root directory and validate the paths and target files with:

   ```powershell
   python .\patcher\inventory_sort_patcher.py --dry-run
   ```

6. If validation succeeds, install the mod by running:

   ```powershell
   python .\patcher\inventory_sort_patcher.py
   ```

The patcher backs up each `inventory.gfx` it replaces in this mod's `backup\` folder, updates all detected copies, and verifies the generated GFX before installing it. It displays an animated progress bar in an interactive terminal and phase updates when output is redirected; add `--no-progress` to disable progress output. Keep the backup if you want to restore the original file later.

## How it works

This mod is entirely client-side: it changes your client's `inventory.gfx` and does not require a server-side mod. The patcher reads item-category metadata from your client's `cdclient.fdb` so it can recognize new items added by client patches. It then adds the sorter logic and button to your `inventory.gfx` and checks that the patched file is valid before installation. In-game, the button sorts only the Items tab and sends ordered `MoveItemInInventory` requests; the server applies the slot changes. The patcher does not bundle or cache your database or generated category data.
