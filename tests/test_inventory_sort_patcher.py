import unittest
import io
import tempfile
import time
import json
import sqlite3
import stat
from pathlib import Path

import inventory_sort_patcher as patcher


def category_metadata(healing=None, armor=None, imagination=None):
    return {
        "healing": [] if healing is None else healing,
        "armor_restoration": [] if armor is None else armor,
        "imagination_restoration": [] if imagination is None else imagination,
    }


def create_category_database(path):
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        CREATE TABLE BehaviorTemplateName (templateID INTEGER, name TEXT);
        CREATE TABLE BehaviorTemplate (behaviorID INTEGER, templateID INTEGER);
        CREATE TABLE BehaviorParameter (
            behaviorID INTEGER, parameterID TEXT, value REAL
        );
        CREATE TABLE ObjectSkills (
            objectTemplate INTEGER, skillID INTEGER, castOnType INTEGER
        );
        CREATE TABLE SkillBehavior (skillID INTEGER, behaviorID INTEGER);

        INSERT INTO BehaviorTemplateName VALUES
            (1, 'Heal'), (2, 'RepairArmor'), (3, 'Imagination');
        INSERT INTO BehaviorTemplate VALUES
            (100, 1), (200, 2), (300, 3);
        INSERT INTO BehaviorParameter VALUES
            (10, 'action', 100), (20, 'action', 200),
            (30, 'action', 300), (40, 'action', 100),
            (40, 'behavior 1', 200);
        INSERT INTO ObjectSkills VALUES
            (700, 1, 3), (701, 2, 4), (702, 3, 3),
            (703, 4, 3), (704, 5, 2), (705, 6, 3);
        INSERT INTO SkillBehavior VALUES
            (1, 10), (2, 20), (3, 30), (4, 40), (5, 10), (6, 999);
        """
    )
    connection.commit()
    connection.close()


class PatcherTests(unittest.TestCase):
    def test_progress_reporter_shows_phases_without_terminal_carriage_returns(self):
        output = io.StringIO()
        progress = patcher.ProgressReporter(
            stages=("first", "second", "Complete"),
            stream=output,
            enabled=True,
        )
        progress.start()
        progress.advance(1)
        progress.finish(True)

        rendered = output.getvalue()
        self.assertIn("Progress: 0% - first", rendered)
        self.assertIn("Progress: 33% - second", rendered)
        self.assertIn("Progress: 100% - Complete", rendered)
        self.assertNotIn("\r", rendered)

    def test_progress_reporter_animates_on_tty_and_finishes(self):
        class TTYStream(io.StringIO):
            def isatty(self):
                return True

        output = TTYStream()
        progress = patcher.ProgressReporter(
            stages=("working", "Complete"),
            stream=output,
            interval=0.01,
        )
        progress.start()
        time.sleep(0.03)
        progress.advance(1)
        progress.finish(True)

        self.assertIn("working", output.getvalue())
        self.assertIn("100% Complete", output.getvalue())

    def test_progress_can_be_disabled(self):
        output = io.StringIO()
        progress = patcher.ProgressReporter(
            stages=("working",), stream=output, enabled=False
        )
        progress.start()
        progress.advance(0)
        progress.finish(True)

        self.assertEqual(output.getvalue(), "")

    def test_json_config_round_trips_paths(self):
        with tempfile.TemporaryDirectory() as temp:
            config_path = Path(temp) / "config.json"
            values = {
                "client_root": Path(r"G:\LEGO Universe\client"),
                "assembly_root": Path(r"G:\LEGO Universe\LCDR\Assembly"),
                "ffdec": Path(r"G:\tools\ffdec-cli.exe"),
                "java": Path(r"C:\Program Files\Java\bin\java.exe"),
                "category_order": [
                    "weapons", "gear", "other", "imagination_restoration",
                    "armor_restoration", "healing",
                ],
            }
            patcher.save_config(config_path, values)

            self.assertEqual(
                json.loads(config_path.read_text(encoding="utf-8")),
                {
                    key: str(value) for key, value in values.items()
                    if key != "category_order"
                } | {"category_order": values["category_order"]},
            )
            self.assertEqual(patcher.load_config(config_path), json.loads(
                config_path.read_text(encoding="utf-8")
            ))

    def test_category_order_defaults_and_normalizes_entries(self):
        self.assertEqual(
            patcher.normalize_category_order(),
            patcher.DEFAULT_CATEGORY_ORDER,
        )
        self.assertEqual(
            patcher.normalize_category_order([
                " WEAPONS ", "unknown", "gear", "gear", "other",
                "imagination_restoration", "armor_restoration", "healing",
            ]),
            [
                "weapons", "gear", "other", "imagination_restoration",
                "armor_restoration", "healing",
            ],
        )

    def test_category_order_rejects_missing_categories_and_invalid_types(self):
        with self.assertRaisesRegex(patcher.PatcherError, "missing required categories"):
            patcher.normalize_category_order(["healing"])
        with self.assertRaisesRegex(patcher.PatcherError, "expected a list"):
            patcher.normalize_category_order("healing")
        with self.assertRaisesRegex(patcher.PatcherError, "must be strings"):
            patcher.normalize_category_order([1])

    def test_category_order_generates_hard_coded_rank_mapping(self):
        self.assertEqual(
            patcher.render_category_order([
                "weapons", "gear", "other", "imagination_restoration",
                "armor_restoration", "healing",
            ]),
            "var INVENTORY_SORT_CATEGORY_ORDER = [5,4,3,2,1,0];",
        )

    def test_invalid_json_config_is_reported(self):
        with tempfile.TemporaryDirectory() as temp:
            config_path = Path(temp) / "config.json"
            config_path.write_text("{invalid", encoding="utf-8")
            with self.assertRaisesRegex(patcher.PatcherError, "JSON config"):
                patcher.load_config(config_path)

    def test_frame_injection_is_idempotent_and_anchor_bound(self):
        original = (
            "function init(params)\n"
            "{\n"
            "   inventoryWindow.init(invParams);\n"
            "   inventoryWindow.selectTab(params.default_tab == undefined ? \"my_stuff\" : params.default_tab);\n"
            "   inventoryWindow.addEventListener(\"Close\",function()\n"
            "   {\n"
            "   }\n"
            "   );\n"
            "   inventoryWindow.addEventListener(\"TabActivated\",function(event)\n"
            "   {\n"
            "   }\n"
            "   );\n"
            "   _root.addEventListener(\"Deactivate\",function()\n"
            "   {\n"
            "   }\n"
            "   );\n"
        )
        custom_order = [
            "weapons", "gear", "other", "imagination_restoration",
            "armor_restoration", "healing",
        ]
        patched, already = patcher.patch_frame_action(
            original, category_metadata(healing=[700]), custom_order
        )
        self.assertFalse(already)
        self.assertIn(
            "var INVENTORY_SORT_CATEGORY_ORDER = [5,4,3,2,1,0];", patched
        )
        self.assertIn(patcher.MARKER_BEGIN + "frame_sort_definitions", patched)
        self.assertIn(patcher.MARKER_BEGIN + "frame_deactivate_guard", patched)
        self.assertIn("registerItemsSortLots([700],0);", patched)
        initial_tab = patched.index(
            'inventoryWindow.selectTab(params.default_tab == undefined ? "my_stuff" : params.default_tab);'
        )
        first_refresh = patched.index("updateItemsSortButton();", initial_tab)
        drag_listener = patched.index(
            '_root.addMessageListener("UpdateItemDragState",function(args)',
            initial_tab,
        )
        self.assertLess(initial_tab, first_refresh)
        self.assertLess(first_refresh, drag_listener)

        again, already = patcher.patch_frame_action(
            patched, category_metadata(healing=[700]), custom_order
        )
        self.assertTrue(already)
        self.assertEqual(patched, again)
        reordered, already = patcher.patch_frame_action(
            patched, category_metadata(healing=[700])
        )
        self.assertFalse(already)
        self.assertIn(
            "var INVENTORY_SORT_CATEGORY_ORDER = [0,1,2,3,4,5];",
            reordered,
        )

    def test_initial_sort_button_refresh_accepts_ffdec_line_wrapping(self):
        exported = (
            'inventoryWindow.selectTab(params.default_tab == undefined ? "my_stuff" : params.default_tab);\n'
            'var __LU_INVENTORY_SORTER_BEGIN_frame_drag_stack = "marker";\n'
            'updateItemsSortButton();\n'
            'inventoryWindow.addEventListener("TabActivated",function(event)\n'
        )

        self.assertTrue(
            patcher.has_initial_inventory_sort_button_refresh(exported)
        )

    def test_initial_sort_button_refresh_must_precede_tab_listener(self):
        exported = (
            'inventoryWindow.selectTab(params.default_tab == undefined ? "my_stuff" : params.default_tab);\n'
            'inventoryWindow.addEventListener("TabActivated",function(event)\n'
            'updateInventorySortButton();\n'
        )

        self.assertFalse(
            patcher.has_initial_inventory_sort_button_refresh(exported)
        )

    def test_dynamic_categories_refresh_for_changed_database_metadata(self):
        original = (
            "function init(params)\n"
            "{\n"
            "   inventoryWindow.init(invParams);\n"
            "   inventoryWindow.selectTab(params.default_tab == undefined ? \"my_stuff\" : params.default_tab);\n"
            "   inventoryWindow.addEventListener(\"Close\",function()\n   {\n"
            "   }\n"
            "   );\n"
            "   inventoryWindow.addEventListener(\"TabActivated\",function(event)\n   {\n"
            "   }\n"
            "   );\n"
            "   _root.addEventListener(\"Deactivate\",function()\n   {\n"
            "   }\n"
            "   );\n"
        )
        custom_order = [
            "weapons", "gear", "other", "imagination_restoration",
            "armor_restoration", "healing",
        ]
        patched, _already = patcher.patch_frame_action(
            original, category_metadata(healing=[700]), custom_order
        )
        exported = "\n".join(
            line for line in patched.splitlines()
            if not line.startswith(patcher.MARKER_BEGIN)
            and not line.startswith(patcher.MARKER_END)
        ) + "\n"
        same, already = patcher.patch_frame_action(
            exported, category_metadata(healing=[700]), custom_order
        )
        self.assertTrue(already)
        self.assertEqual(exported, same)
        refreshed, already = patcher.patch_frame_action(
            exported, category_metadata(healing=[700, 706]), custom_order
        )
        self.assertFalse(already)
        self.assertIn("registerItemsSortLots([700,706],0);", refreshed)
        self.assertNotIn("registerItemsSortLots([700],0);", refreshed)
        unchanged, already = patcher.patch_frame_action(
            refreshed, category_metadata(healing=[700, 706]), custom_order
        )
        self.assertTrue(already)
        self.assertEqual(refreshed, unchanged)

    def test_sort_action_uses_the_built_in_inventory_button(self):
        original = (
            "function init(params)\n"
            "{\n"
            "   inventoryWindow.init(invParams);\n"
            "   inventoryWindow.selectTab(params.default_tab == undefined ? \"my_stuff\" : params.default_tab);\n"
            "   inventoryWindow.addEventListener(\"Close\",function()\n   {\n"
            "   }\n"
            "   );\n"
            "   inventoryWindow.addEventListener(\"TabActivated\",function(event)\n   {\n"
            "   }\n"
            "   );\n"
            "   _root.addEventListener(\"Deactivate\",function()\n   {\n"
            "   }\n"
            "   );\n"
        )
        patched, _already = patcher.patch_frame_action(
            original, category_metadata()
        )

        self.assertIn(
            "ItemsSortButton = inventoryWindow.buttonSort;", patched
        )
        self.assertIn(
            "ItemsSortButton.hitArea = ItemsSortButton.hitRegion;",
            patched,
        )
        self.assertIn(
            "ItemsSortButton._visible = visibleOnTab;",
            patched,
        )
        self.assertNotIn("!widgetAnimator.isOut()", patched)
        self.assertIn(
            'inventoryWindow.buttonClose.gotoAndStop("rollout");', patched
        )
        self.assertIn('this.gotoAndPlay("rollover");', patched)
        self.assertNotIn(
            'createEmptyMovieClip("inventorySortButton"', patched
        )
        self.assertNotIn("drawInventorySortButtonHitArea", patched)

    def test_legacy_overlay_fragments_are_refreshed_to_timeline_button(self):
        original = (
            "function init(params)\n"
            "{\n"
            "   inventoryWindow.init(invParams);\n"
            "   inventoryWindow.selectTab(params.default_tab == undefined ? \"my_stuff\" : params.default_tab);\n"
            "   inventoryWindow.addEventListener(\"Close\",function()\n   {\n"
            "   }\n"
            "   );\n"
            "   inventoryWindow.addEventListener(\"TabActivated\",function(event)\n   {\n"
            "   }\n"
            "   );\n"
            "   _root.addEventListener(\"Deactivate\",function()\n   {\n"
            "   }\n"
            "   );\n"
        )
        patched, _already = patcher.patch_frame_action(
            original, category_metadata()
        )
        legacy = patched.replace(
            "ItemsSortButton = inventoryWindow.buttonSort;",
            'ItemsSortButton = inventoryWindow.createEmptyMovieClip("inventorySortButton",'
            "inventoryWindow.getNextHighestDepth());",
        )

        refreshed, already = patcher.patch_frame_action(
            legacy, category_metadata()
        )

        self.assertFalse(already)
        self.assertIn(
            "ItemsSortButton = inventoryWindow.buttonSort;", refreshed
        )
        self.assertNotIn(
            'createEmptyMovieClip("inventorySortButton"', refreshed
        )

    def test_category_metadata_uses_current_lots_cast_types_and_priority(self):
        with tempfile.TemporaryDirectory() as temp:
            database = Path(temp) / "cdclient.sqlite"
            create_category_database(database)

            self.assertEqual(
                patcher.load_category_metadata(database),
                {
                    "healing": [700, 703],
                    "armor_restoration": [701],
                    "imagination_restoration": [702],
                },
            )

            connection = sqlite3.connect(database)
            connection.execute(
                "INSERT INTO ObjectSkills VALUES (706, 7, 3)"
            )
            connection.execute("INSERT INTO SkillBehavior VALUES (7, 10)")
            connection.commit()
            connection.close()

            refreshed = patcher.load_category_metadata(database)
            self.assertEqual(refreshed["healing"], [700, 703, 706])

    def test_missing_restoration_behavior_is_reported(self):
        with tempfile.TemporaryDirectory() as temp:
            database = Path(temp) / "cdclient.sqlite"
            create_category_database(database)
            connection = sqlite3.connect(database)
            connection.execute(
                "DELETE FROM BehaviorTemplateName WHERE name = 'Heal'"
            )
            connection.commit()
            connection.close()

            with self.assertRaisesRegex(
                patcher.PatcherError, "no behavior templates.*heal"
            ):
                patcher.load_category_metadata(database)

    def test_partial_patch_is_rejected(self):
        original = (
            "function init(params)\n"
            "{\n"
        )
        original = patcher.MARKER_BEGIN + "frame_sort_definitions\n" + original
        with self.assertRaises(patcher.PatcherError):
            patcher.patch_frame_action(original, category_metadata())

    def test_ambiguous_anchor_is_rejected(self):
        original = (
            "function init(params)\n"
            "{\n"
            "function init(params)\n"
            "{\n"
        )
        with self.assertRaises(patcher.PatcherError):
            patcher.patch_frame_action(original, category_metadata())

    def test_strip_mod_blocks_ignores_only_explicit_generated_lines(self):
        source = "var buttonSort;\nvar buttonClose;\n"

        stripped = patcher.strip_mod_blocks(
            source, ignore_lines=("var buttonSort;",)
        )

        self.assertEqual(stripped, "var buttonClose;\n")

    def test_inventory_resize_injection_is_idempotent(self):
        original = (
            "function resize(width, height)\n"
            "{\n"
            "      this.trashCan._y = this.bg._height;\n"
            "   }\n"
        )
        patched, already = patcher.patch_inventory_window(original)
        self.assertFalse(already)
        self.assertIn(patcher.MARKER_BEGIN + "inventory_resize", patched)
        self.assertIn(
            "this.buttonSort._x = this.buttonClose._x;", patched
        )
        self.assertIn(
            "this.buttonSort._y = this.buttonClose._y + 28;",
            patched,
        )
        again, already = patcher.patch_inventory_window(patched)
        self.assertTrue(already)
        self.assertEqual(patched, again)

    def test_fdb_validation_requires_real_size_and_header(self):
        with self.assertRaises(patcher.PatcherError):
            patcher.validate_fdb(None)

    def test_backup_is_placed_in_mod_backup_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            temp_root = Path(temp)
            client_root = temp_root / "client"
            destination = client_root / "res" / "ui" / "ingame" / "inventory.gfx"
            replacement = temp_root / "replacement.gfx"
            destination.parent.mkdir(parents=True)
            destination.write_bytes(b"original")
            replacement.write_bytes(b"patched")

            original_backup_root = patcher.BACKUP_ROOT
            patcher.BACKUP_ROOT = temp_root / "backup"
            try:
                backup = patcher.backup_and_replace(
                    destination, replacement, client_root
                )
                self.assertEqual(backup.parent, temp_root / "backup")
                self.assertEqual(backup.read_bytes(), b"original")
                self.assertEqual(destination.read_bytes(), b"patched")
            finally:
                patcher.BACKUP_ROOT = original_backup_root

    def test_read_only_destination_is_replaced_and_attribute_restored(self):
        with tempfile.TemporaryDirectory() as temp:
            temp_root = Path(temp)
            client_root = temp_root / "client"
            destination = client_root / "res" / "ui" / "ingame" / "inventory.gfx"
            replacement = temp_root / "replacement.gfx"
            destination.parent.mkdir(parents=True)
            destination.write_bytes(b"original")
            replacement.write_bytes(b"patched")
            destination.chmod(destination.stat().st_mode & ~stat.S_IWRITE)

            original_backup_root = patcher.BACKUP_ROOT
            patcher.BACKUP_ROOT = temp_root / "backup"
            backup = None
            try:
                backup = patcher.backup_and_replace(
                    destination, replacement, client_root
                )
                self.assertEqual(destination.read_bytes(), b"patched")
                self.assertEqual(backup.read_bytes(), b"original")
                self.assertFalse(destination.stat().st_mode & stat.S_IWRITE)
            finally:
                patcher.BACKUP_ROOT = original_backup_root
                for path in (destination, backup):
                    if path is not None and path.exists():
                        path.chmod(path.stat().st_mode | stat.S_IWRITE)


if __name__ == "__main__":
    unittest.main()
