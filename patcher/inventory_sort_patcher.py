#!/usr/bin/env python3
"""Cross-platform release patcher for the LEGO Universe items sorter."""

import argparse
import datetime
import json
import math
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from inventory_button_gfx import (
    InventoryButtonError,
    patch_inventory_button_gfx,
)

class PatcherError(RuntimeError):
    pass


SCRIPT_ROOT = Path(__file__).resolve().parent
MOD_ROOT = SCRIPT_ROOT.parent
FRAGMENT_ROOT = SCRIPT_ROOT / "fragments"
DEFAULT_CONFIG = SCRIPT_ROOT / "inventory_sort_patcher.json"
BACKUP_ROOT = MOD_ROOT / "backup"
MARKER_BEGIN = "// BEGIN LU_INVENTORY_SORTER:"
MARKER_END = "// END LU_INVENTORY_SORTER:"
PROGRESS_STAGES = (
    "Checking patch settings and target files",
    "Converting CDClient and reading item categories",
    "Exporting inventory scripts",
    "Patching sorter scripts",
    "Importing scripts and updating the button timeline",
    "Verifying generated inventory GFX",
    "Installing changes and saving configuration",
)


class ProgressReporter:
    def __init__(self, stages=PROGRESS_STAGES, stream=None, interval=0.1, enabled=True):
        self.stages = tuple(stages)
        self.stream = stream or sys.stderr
        self.interval = interval
        self.enabled = enabled
        self.stage_index = 0
        self._last_reported_stage = -1
        self._stop_event = threading.Event()
        self._thread = None
        self._interactive = bool(
            enabled and getattr(self.stream, "isatty", lambda: False)()
        )
        self._last_line_length = 0

    def start(self):
        if not self.enabled or not self.stages:
            return self
        if self._interactive:
            self._render_terminal()
            self._thread = threading.Thread(target=self._animate, daemon=True)
            self._thread.start()
        else:
            self.advance(0)
        return self

    def _write_line(self, text):
        self.stream.write(text + "\n")
        self.stream.flush()

    def _animate(self):
        frames = "|/-\\"
        frame_index = 0
        while not self._stop_event.wait(self.interval):
            if self.stage_index >= len(self.stages):
                break
            self._render_terminal(frames[frame_index % len(frames)])
            frame_index += 1

    def advance(self, stage_index):
        self.stage_index = min(max(stage_index, 0), len(self.stages))
        if (
            self.enabled
            and not self._interactive
            and self.stages
            and self.stage_index < len(self.stages)
            and self.stage_index != self._last_reported_stage
        ):
            percent = int(100 * self.stage_index / len(self.stages))
            self._write_line(
                "Progress: {}% - {}".format(percent, self.stages[self.stage_index])
            )
            self._last_reported_stage = self.stage_index
        elif self._interactive:
            self._render_terminal()

    def _render_terminal(self, spinner="|"):
        if self.stage_index >= len(self.stages):
            return
        fraction = self.stage_index / float(len(self.stages))
        width = 20
        filled = int(width * fraction)
        bar = "#" * filled + "-" * (width - filled)
        text = "\r[{}] {:3.0f}% {} {}".format(
            bar, fraction * 100, spinner, self.stages[self.stage_index]
        )
        self.stream.write(text)
        self.stream.flush()
        self._last_line_length = len(text) - 1

    def finish(self, success):
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join()
        if not self.enabled or not self.stages:
            return
        if success:
            self.stage_index = len(self.stages)
            if self._interactive:
                self.stream.write("\r[{}] 100% Complete{}\n".format(
                    "#" * 20, " " * max(0, self._last_line_length - 32)
                ))
            else:
                self._write_line("Progress: 100% - Complete")
        elif self._interactive:
            self.stream.write("\rProgress stopped.\n")
            self.stream.flush()


def read_fragment(name):
    path = FRAGMENT_ROOT / name
    if not path.is_file():
        raise PatcherError("Missing patcher fragment: {}".format(path))
    return path.read_text(encoding="utf-8")


def wrapped_fragment(fragment_id, text):
    text = text.rstrip()
    return "{}{}\n{}\n{}{}\n".format(
        MARKER_BEGIN,
        fragment_id,
        'var __LU_INVENTORY_SORTER_BEGIN_{} = "LU_INVENTORY_SORTER_BEGIN:{}";\n'
        "{}\n"
        'var __LU_INVENTORY_SORTER_END_{} = "LU_INVENTORY_SORTER_END:{}";'
        .format(fragment_id, fragment_id, text, fragment_id, fragment_id),
        MARKER_END,
        fragment_id,
    )


def load_config(path):
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise PatcherError("Could not read JSON config '{}': {}".format(path, exc))
    if not isinstance(data, dict):
        raise PatcherError(
            "Invalid JSON config '{}': expected an object at the top level.".format(path)
        )
    return data


def save_config(path, values):
    payload = {
        "client_root": str(values["client_root"]) if values["client_root"] else None,
        "assembly_root": str(values["assembly_root"]) if values["assembly_root"] else None,
        "ffdec": str(values["ffdec"]) if values["ffdec"] else None,
        "java": str(values["java"]) if values["java"] else None,
        "category_order": normalize_category_order(
            values.get("category_order")
        ),
    }
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def unique_paths(paths):
    result = []
    seen = set()
    for path in paths:
        try:
            resolved = path.resolve()
        except OSError:
            resolved = path.absolute()
        key = str(resolved).lower()
        if key not in seen:
            seen.add(key)
            result.append(resolved)
    return result


def find_client_gfx(client_root):
    candidates = [
        client_root / "client" / "res" / "ui" / "ingame" / "inventory.gfx",
        client_root / "res" / "ui" / "ingame" / "inventory.gfx",
        client_root / "ui" / "ingame" / "inventory.gfx",
        client_root / "inventory.gfx",
    ]
    return unique_paths([p for p in candidates if p.is_file()])


def find_fdb(client_root):
    candidates = [
        client_root / "client" / "res" / "cdclient.fdb",
        client_root / "res" / "cdclient.fdb",
        client_root / "cdclient.fdb",
    ]
    for path in candidates:
        if path.is_file():
            return path.resolve()
    return None


def validate_fdb(path):
    if path is None:
        raise PatcherError(
            "Missing cdclient.fdb. Select the client directory that contains "
            "res/cdclient.fdb."
        )
    try:
        size = path.stat().st_size
        with path.open("rb") as stream:
            header = stream.read(64)
    except OSError as exc:
        raise PatcherError("Cannot read cdclient.fdb '{}': {}".format(path, exc))
    if size < 64:
        raise PatcherError(
            "Unsupported cdclient.fdb '{}': file is too small.".format(path)
        )
    if len(set(header)) == 1 and header[0] == 0:
        raise PatcherError(
            "Unsupported cdclient.fdb '{}': file contains an invalid header.".format(path)
        )
    return size


def resolve_assembly(value):
    if not value:
        raise PatcherError(
            "LCDR Assembly directory is required. Set 'assembly_root' in the "
            "local JSON config or use --assembly-root."
        )
    path = Path(value).expanduser().resolve()
    if not path.is_dir() or not (path / "Cargo.toml").is_file():
        raise PatcherError(
            "LCDR Assembly directory must contain Cargo.toml: {}".format(path)
        )
    return path


def convert_fdb_to_sqlite(fdb_path, assembly_root, sqlite_path):
    command = [
        shutil.which("cargo") or "cargo",
        "run",
        "--quiet",
        "--manifest-path",
        str(assembly_root / "Cargo.toml"),
        "--package",
        "assembly-fdb",
        "--example",
        "fdb-to-sqlite",
        "--",
        str(fdb_path),
        str(sqlite_path),
    ]
    try:
        completed = subprocess.run(
            command,
            cwd=str(assembly_root),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except OSError as exc:
        raise PatcherError(
            "Could not run LCDR Assembly's fdb-to-sqlite example. Install Rust/Cargo "
            "and check the Assembly path '{}': {}".format(assembly_root, exc)
        )
    if completed.returncode != 0:
        detail = "\n".join(completed.stdout.splitlines()[-20:])
        raise PatcherError(
            "LCDR Assembly could not read cdclient.fdb '{}'. Check that the FDB is "
            "supported and the Assembly checkout builds successfully:\n{}".format(
                fdb_path, detail
            )
        )
    if not sqlite_path.is_file() or sqlite_path.stat().st_size == 0:
        raise PatcherError(
            "LCDR Assembly did not produce a readable SQLite export from '{}'."
            .format(fdb_path)
        )


ACTION_PARAMETER_NAMES = frozenset(
    (
        "action", "behavior 1", "behavior 2", "miss action", "blocked action",
        "on_fail_blocked", "action_false", "action_true", "start_action",
        "behavior 3", "bahavior 2", "behavior 4", "on_success", "behavior 5",
        "chain_action", "behavior 0", "behavior 6", "behavior 7", "behavior 8",
        "on_fail_armor", "behavior", "break_action", "double_jump_action",
        "ground_action", "jump_action", "hit_action", "hit_action_enemy",
        "timeout_action", "air_action", "falling_action", "jetpack_action",
        "spawn_fail_action", "action_failed", "action_consumed",
        "blocked_action", "on_fail_immune", "moving_action", "behavior 10",
        "behavior 9",
    )
)
RESTORATION_CATEGORIES = (
    ("healing", "heal", 0),
    ("armor_restoration", "repairarmor", 1),
    ("imagination_restoration", "imagination", 2),
)
SORT_CATEGORY_NAMES = (
    "healing",
    "armor_restoration",
    "imagination_restoration",
    "other",
    "gear",
    "weapons",
)
DEFAULT_CATEGORY_ORDER = list(SORT_CATEGORY_NAMES)
RESTORATION_PRIORITY = tuple(
    effect for _key, effect, _category in RESTORATION_CATEGORIES
)
RESTORATION_KEY_BY_EFFECT = {
    effect: key for key, effect, _category in RESTORATION_CATEGORIES
}


def require_columns(connection, table, required):
    columns = {
        row[1].lower()
        for row in connection.execute('PRAGMA table_info("{}")'.format(table))
    }
    missing = sorted({column.lower() for column in required} - columns)
    if missing:
        raise PatcherError(
            "Unsupported CDClient schema: table '{}' is missing column(s) {}."
            .format(table, ", ".join(missing))
        )


def load_category_metadata(sqlite_path):
    metadata = {key: set() for key, _effect, _category in RESTORATION_CATEGORIES}
    try:
        connection = sqlite3.connect(str(sqlite_path))
    except sqlite3.Error as exc:
        raise PatcherError(
            "Could not open LCDR Assembly's SQLite export '{}': {}".format(
                sqlite_path, exc
            )
        )
    try:
        required = {
            "BehaviorTemplateName": ("templateID", "name"),
            "BehaviorTemplate": ("behaviorID", "templateID"),
            "BehaviorParameter": ("behaviorID", "parameterID", "value"),
            "ObjectSkills": ("objectTemplate", "skillID", "castOnType"),
            "SkillBehavior": ("skillID", "behaviorID"),
        }
        for table, columns in required.items():
            require_columns(connection, table, columns)

        effect_roots = {effect: set() for effect in RESTORATION_PRIORITY}
        query = """
            SELECT b.behaviorID, lower(n.name)
            FROM BehaviorTemplate b
            JOIN BehaviorTemplateName n ON n.templateID = b.templateID
            WHERE lower(n.name) IN (?, ?, ?)
        """
        for behavior_id, effect in connection.execute(query, RESTORATION_PRIORITY):
            effect_roots[effect].add(int(behavior_id))
        missing_effects = [
            effect for effect, roots in effect_roots.items() if not roots
        ]
        if missing_effects:
            raise PatcherError(
                "Unsupported CDClient metadata: no behavior templates were found "
                "for {}.".format(", ".join(missing_effects))
            )

        children = {}
        for behavior_id, parameter_id, value in connection.execute(
            "SELECT behaviorID, parameterID, value FROM BehaviorParameter"
        ):
            if (parameter_id is None
                    or str(parameter_id).strip().lower() not in ACTION_PARAMETER_NAMES
                    or value is None):
                continue
            try:
                numeric_value = float(value)
            except (TypeError, ValueError):
                continue
            if math.isfinite(numeric_value) and numeric_value > 0:
                try:
                    child_id = int(numeric_value)
                except (OverflowError, ValueError):
                    continue
                children.setdefault(int(behavior_id), set()).add(child_id)

        def descendants(roots):
            visited = set()
            pending = list(roots)
            while pending:
                behavior_id = pending.pop()
                if behavior_id not in visited:
                    visited.add(behavior_id)
                    pending.extend(children.get(behavior_id, ()))
            return visited

        effect_behaviors = {
            effect: descendants(roots)
            for effect, roots in effect_roots.items()
        }
        root_behaviors = {}
        query = """
            SELECT o.objectTemplate, o.castOnType, s.behaviorID
            FROM ObjectSkills o
            JOIN SkillBehavior s ON s.skillID = o.skillID
            WHERE o.castOnType IN (3, 4)
        """
        for lot, _cast_type, root_behavior in connection.execute(query):
            root_behavior = int(root_behavior)
            if root_behavior not in root_behaviors:
                root_behaviors[root_behavior] = descendants((root_behavior,))
            reachable = root_behaviors[root_behavior]
            for effect in RESTORATION_PRIORITY:
                if reachable.intersection(effect_behaviors[effect]):
                    metadata[RESTORATION_KEY_BY_EFFECT[effect]].add(int(lot))
                    break
    except sqlite3.Error as exc:
        raise PatcherError(
            "Could not query category metadata from CDClient: {}".format(exc)
        )
    finally:
        connection.close()
    return {key: sorted(lots) for key, lots in metadata.items()}


def extract_category_metadata(fdb_path, assembly_root, work_root):
    sqlite_path = work_root / "cdclient.sqlite"
    convert_fdb_to_sqlite(fdb_path, assembly_root, sqlite_path)
    return load_category_metadata(sqlite_path)


def normalize_category_order(category_order=None):
    if category_order is None:
        return list(DEFAULT_CATEGORY_ORDER)
    if not isinstance(category_order, list):
        raise PatcherError(
            "Invalid 'category_order' config: expected a list of category names."
        )

    normalized = []
    for category in category_order:
        if not isinstance(category, str):
            raise PatcherError(
                "Invalid 'category_order' config: category names must be strings."
            )
        category = category.strip().lower()
        if category not in SORT_CATEGORY_NAMES or category in normalized:
            continue
        normalized.append(category)

    missing = [category for category in SORT_CATEGORY_NAMES if category not in normalized]
    if missing:
        raise PatcherError(
            "Invalid 'category_order' config: missing required categories: {}."
            .format(", ".join(missing))
        )
    return normalized


def render_category_order(category_order):
    normalized = normalize_category_order(category_order)
    rank_by_category = {
        SORT_CATEGORY_NAMES.index(category): rank
        for rank, category in enumerate(normalized)
    }
    return "var INVENTORY_SORT_CATEGORY_ORDER = [{}];".format(
        ",".join(str(rank_by_category[index]) for index in range(len(SORT_CATEGORY_NAMES)))
    )


def render_category_metadata(category_metadata):
    lines = []
    for key, _effect, category in RESTORATION_CATEGORIES:
        lots = category_metadata.get(key)
        if not isinstance(lots, (list, tuple, set)):
            raise PatcherError(
                "Invalid generated category metadata for '{}': expected LOT IDs."
                .format(key)
            )
        try:
            normalized = sorted({int(lot) for lot in lots})
        except (TypeError, ValueError):
            raise PatcherError(
                "Invalid generated category metadata for '{}': LOT IDs must be "
                "integers.".format(key)
            )
        if any(lot <= 0 for lot in normalized):
            raise PatcherError(
                "Invalid generated category metadata for '{}': LOT IDs must be "
                "positive.".format(key)
            )
        lines.append(
            "registerItemsSortLots([{}],{});".format(
                ",".join(str(lot) for lot in normalized), category
            )
        )
    return "\n".join(lines)


def resolve_ffdec(value):
    if value:
        path = Path(value).expanduser()
        if path.is_dir():
            candidates = [
                path / "ffdec-cli.exe",
                path / "ffdec-cli",
                path / "ffdec.jar",
            ]
            path = next((p for p in candidates if p.is_file()), path)
        if path.is_file():
            return path.resolve()
        raise PatcherError("FFDec executable or JAR not found: {}".format(path))

    for name in ("ffdec-cli", "ffdec"):
        found = shutil.which(name)
        if found:
            return Path(found).resolve()
    raise PatcherError(
            "FFDec was not found. Use --ffdec or set 'ffdec' in the local JSON config."
    )


def resolve_java(value):
    if value:
        path = Path(value).expanduser()
        if path.is_file():
            return str(path.resolve())
        raise PatcherError("Java executable not found: {}".format(path))
    found = shutil.which("java")
    if found:
        return found
    return None


def ffdec_command(ffdec, java, *arguments):
    suffix = ffdec.suffix.lower()
    if suffix == ".jar":
        if not java:
            raise PatcherError(
                "Java is required to run FFDec JAR '{}'. Use --java or set "
                "'java' in the local JSON config.".format(ffdec)
            )
        return [java, "-jar", str(ffdec)] + list(arguments)
    return [str(ffdec)] + list(arguments)


def run_ffdec(ffdec, java, stage, arguments):
    command = ffdec_command(ffdec, java, *arguments)
    try:
        completed = subprocess.run(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except OSError as exc:
        raise PatcherError("Could not start FFDec during {}: {}".format(stage, exc))
    if completed.returncode != 0:
        detail = "\n".join(completed.stdout.splitlines()[-20:])
        raise PatcherError(
            "FFDec {} failed with exit code {}:\n{}".format(
                stage, completed.returncode, detail
            )
        )


def find_exported_script(root, relative):
    path = root / "scripts" / relative
    if not path.is_file():
        raise PatcherError(
            "FFDec export did not contain expected script '{}'.".format(relative)
        )
    return path


def marker_count(text, fragment_id):
    begin = MARKER_BEGIN + fragment_id
    end = MARKER_END + fragment_id
    comment_counts = text.count(begin), text.count(end)
    if comment_counts != (0, 0):
        return comment_counts
    return (
        text.count("__LU_INVENTORY_SORTER_BEGIN_{}".format(fragment_id)),
        text.count("__LU_INVENTORY_SORTER_END_{}".format(fragment_id)),
    )


def has_fragment_marker(text, fragment_id):
    begin, _end = marker_count(text, fragment_id)
    return begin > 0


def find_marked_fragment_bounds(text, fragment_id):
    begin_marker = MARKER_BEGIN + fragment_id
    end_marker = MARKER_END + fragment_id
    if begin_marker in text and end_marker in text:
        start = text.index(begin_marker)
        end = text.index(end_marker, start) + len(end_marker)
        if end < len(text) and text[end] == "\n":
            end += 1
        return start, end

    begin_marker = "__LU_INVENTORY_SORTER_BEGIN_{}".format(fragment_id)
    end_marker = "__LU_INVENTORY_SORTER_END_{}".format(fragment_id)
    begin = text.index(begin_marker)
    start = text.rfind("\n", 0, begin) + 1
    end = text.index(end_marker, begin)
    end = text.find("\n", end)
    if end == -1:
        end = len(text)
    else:
        end += 1
    return start, end


def replace_marked_fragment(text, fragment_id, fragment_text):
    start, end = find_marked_fragment_bounds(text, fragment_id)
    replacement = wrapped_fragment(fragment_id, fragment_text)
    existing_block = text[start:end]
    if MARKER_BEGIN + fragment_id not in existing_block:
        replacement = "".join(
            line for line in replacement.splitlines(True)
            if not line.lstrip().startswith((MARKER_BEGIN, MARKER_END))
        )
    return (
        text[:start]
        + replacement
        + text[end:]
    )


def inject_once(text, anchor, fragment_id, fragment_text, position):
    if text.count(anchor) != 1:
        raise PatcherError(
            "Unsupported GFX script: anchor for '{}' occurs {} times; expected exactly one."
            " No files were modified.".format(fragment_id, text.count(anchor))
        )
    block = wrapped_fragment(fragment_id, fragment_text)
    if position == "before":
        return text.replace(anchor, block + anchor, 1)
    if position == "after":
        return text.replace(anchor, anchor + block, 1)
    raise PatcherError("Invalid patch position '{}'.".format(position))


def has_initial_inventory_sort_button_refresh(text):
    """Check the first-tab refresh occurs after selection and before its listener."""
    selection = re.search(
        r'inventoryWindow\.selectTab\(params\.default_tab == undefined \? "my_stuff" : params\.default_tab\);',
        text,
    )
    if selection is None:
        return False

    following = text[selection.end():]
    refresh = re.search(r'\bupdateItemsSortButton\(\);', following)
    if refresh is None:
        return False
    tab_listener = re.search(
        r'inventoryWindow\.addEventListener\("TabActivated"', following
    )
    return tab_listener is not None and refresh.start() < tab_listener.start()


def strip_mod_blocks(text, ignore_lines=()):
    ignored = set(ignore_lines)
    lines = text.splitlines(True)
    output = []
    depth = 0
    for line in lines:
        stripped = line.lstrip()
        if stripped.startswith(MARKER_BEGIN):
            depth += 1
            continue
        if stripped.startswith(MARKER_END):
            depth -= 1
            continue
        if stripped.startswith("var __LU_INVENTORY_SORTER_BEGIN_"):
            depth += 1
            continue
        if stripped.startswith("var __LU_INVENTORY_SORTER_END_"):
            depth -= 1
            continue
        if depth == 0 and stripped.rstrip("\r\n") not in ignored:
            output.append(line)
    return "".join(output)


def patch_frame_action(original, category_metadata, category_order=None):
    text = original
    marker_ids = []
    definitions = read_fragment("frame_sort_definitions.as")
    placeholder = "// DYNAMIC_CATEGORY_METADATA"
    if definitions.count(placeholder) != 1:
        raise PatcherError(
            "Patcher fragment 'frame_sort_definitions.as' must contain exactly "
            "one dynamic category metadata placeholder."
        )
    definitions = definitions.replace(
        placeholder, render_category_metadata(category_metadata)
    )
    order_placeholder = "// DYNAMIC_CATEGORY_ORDER"
    if definitions.count(order_placeholder) != 1:
        raise PatcherError(
            "Patcher fragment 'frame_sort_definitions.as' must contain exactly "
            "one dynamic category order placeholder."
        )
    definitions = definitions.replace(
        order_placeholder, render_category_order(category_order)
    )

    checks = {
        "frame_sort_definitions": text.count("function init(params)\n{") == 1,
        "frame_init_create": text.count("   inventoryWindow.init(invParams);\n") == 1,
        "frame_drag_stack": text.count(
            "   inventoryWindow.selectTab(params.default_tab == undefined ? \"my_stuff\" : params.default_tab);\n"
        ) == 1,
        "frame_close_guard": text.count(
            "   inventoryWindow.addEventListener(\"Close\",function()\n   {\n"
        ) == 1,
        "frame_tab_guard": text.count(
            "   inventoryWindow.addEventListener(\"TabActivated\",function(event)\n   {\n"
        ) == 1,
        "frame_deactivate_guard": text.count(
            "   _root.addEventListener(\"Deactivate\",function()\n   {\n"
        ) == 1,
    }
    for fragment_id, valid in checks.items():
        if not valid:
            raise PatcherError(
                "Unsupported GFX script: insertion anchor for '{}' was missing or "
                "ambiguous. No files were modified.".format(fragment_id)
            )

    fragments = [
        ("frame_sort_definitions", "frame_sort_definitions.as",
         "function init(params)\n{", "before"),
        ("frame_init_create", "frame_init_create.as",
         "   inventoryWindow.init(invParams);\n", "after"),
        ("frame_drag_stack", "frame_drag_stack.as",
         "   inventoryWindow.selectTab(params.default_tab == undefined ? \"my_stuff\" : params.default_tab);\n",
         "after"),
        ("frame_close_guard", "frame_close_guard.as",
         "   inventoryWindow.addEventListener(\"Close\",function()\n   {\n",
         "after"),
        ("frame_tab_guard", "frame_tab_guard.as",
         "   inventoryWindow.addEventListener(\"TabActivated\",function(event)\n   {\n",
         "after"),
        ("frame_deactivate_guard", "frame_deactivate_guard.as",
         "   _root.addEventListener(\"Deactivate\",function()\n   {\n",
         "after"),
    ]

    existing = [
        fragment_id for fragment_id, _name, _anchor, _position in fragments
        if has_fragment_marker(text, fragment_id)
    ]
    if existing:
        expected = set(
            fragment_id
            for fragment_id, _name, _anchor, _position in fragments
        )
        if set(existing) != expected or len(existing) != len(fragments):
            raise PatcherError(
                "This inventory GFX appears only partially patched. Unsupported or "
                "incomplete patch state: {}.".format(", ".join(existing))
            )
        for fragment_id in existing:
            begin, end = marker_count(text, fragment_id)
            if begin != 1 or end != 1:
                raise PatcherError(
                    "This inventory GFX has duplicate or malformed markers for "
                    "'{}'. Unsupported patch state.".format(fragment_id)
                )
        updated = text
        for fragment_id, filename, _anchor, _position in fragments:
            fragment_text = (
                definitions if fragment_id == "frame_sort_definitions"
                else read_fragment(filename)
            )
            updated = replace_marked_fragment(
                updated, fragment_id, fragment_text
            )
        return updated, updated == text

    for fragment_id, filename, anchor, position in fragments:
        text = inject_once(
            text,
            anchor,
            fragment_id,
            definitions if fragment_id == "frame_sort_definitions"
            else read_fragment(filename),
            position,
        )
        marker_ids.append(fragment_id)
    return text, False


def patch_inventory_window(original):
    marker_id = "inventory_resize"
    if has_fragment_marker(original, marker_id):
        begin, end = marker_count(original, marker_id)
        if begin == 1 and end == 1:
            updated = replace_marked_fragment(
                original, marker_id, read_fragment("inventory_resize.as")
            )
            return updated, updated == original
        raise PatcherError("Unsupported partially patched InventoryWindow.as.")
    anchor = "      this.trashCan._y = this.bg._height;\n"
    if original.count(anchor) != 1:
        raise PatcherError(
            "Unsupported GFX script: insertion anchor for 'inventory_resize' "
            "occurs {} times; expected exactly one. No files were modified."
            .format(original.count(anchor))
        )
    text = inject_once(
        original, anchor, marker_id,
        read_fragment("inventory_resize.as"), "after"
    )
    return text, False


def backup_and_replace(destination, replacement, client_root):
    timestamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    try:
        relative_destination = destination.relative_to(client_root).as_posix()
    except ValueError:
        relative_destination = destination.name
    backup_name = relative_destination.replace("/", "__").replace("\\", "__")
    backup_name = backup_name.replace(":", "_") + ".bak." + timestamp
    try:
        BACKUP_ROOT.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise PatcherError(
            "Could not create backup directory '{}': {}".format(BACKUP_ROOT, exc)
        )
    backup = BACKUP_ROOT / backup_name
    suffix = 1
    while backup.exists():
        backup = BACKUP_ROOT / (
            backup_name + "-{}".format(suffix)
        )
        suffix += 1
    original_mode = None
    readonly_cleared = False
    try:
        shutil.copy2(destination, backup)
        original_mode = destination.stat().st_mode
        if not original_mode & stat.S_IWRITE:
            destination.chmod(original_mode | stat.S_IWRITE)
            readonly_cleared = True
        shutil.copy2(replacement, destination)
    except OSError as exc:
        restore_error = None
        if readonly_cleared and original_mode is not None:
            try:
                destination.chmod(original_mode)
            except OSError as restore_exc:
                restore_error = restore_exc
        if restore_error:
            raise PatcherError(
                "Installation failed for '{}': {}. The original read-only "
                "setting could not be restored: {}. The backup, if created, is "
                "'{}'.".format(destination, exc, restore_error, backup)
            )
        raise PatcherError(
            "Installation failed for '{}': {}. If the file is in use, close the "
            "game or other program; otherwise check its write permissions. The "
            "backup, if created, is '{}'."
            .format(destination, exc, backup)
        )
    if readonly_cleared:
        try:
            destination.chmod(original_mode)
        except OSError as exc:
            raise PatcherError(
                "Patched GFX was installed at '{}' but its original read-only "
                "setting could not be restored: {}. The backup is '{}'."
                .format(destination, exc, backup)
            )
    if destination.stat().st_size != replacement.stat().st_size:
        raise PatcherError(
            "Installation verification failed: '{}' was not replaced completely."
            .format(destination)
        )
    return backup


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Patch a user's inventory.gfx with the Items Sorter."
    )
    parser.add_argument("--client-root", help="LEGO Universe unpacked client directory")
    parser.add_argument("--assembly-root", help="LCDR Assembly checkout directory")
    parser.add_argument("--ffdec", help="FFDec executable, JAR, or directory")
    parser.add_argument("--java", help="Java executable used to run FFDec JAR")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG),
                        help="Local JSON config path")
    parser.add_argument("--dry-run", action="store_true",
                        help="Validate and report targets without changing GFX files")
    parser.add_argument("--no-progress", action="store_true",
                        help="Disable progress output")
    args = parser.parse_args(argv)

    progress = ProgressReporter(enabled=not args.no_progress).start()
    success = False
    try:
        _run_patcher(args, progress)
        success = True
    finally:
        progress.finish(success)


def _run_patcher(args, progress):
    config_path = Path(args.config).expanduser()
    config = load_config(config_path)
    category_order = normalize_category_order(config.get("category_order"))

    client_value = args.client_root or config.get("client_root")
    assembly_value = args.assembly_root or config.get("assembly_root")
    ffdec_value = args.ffdec or config.get("ffdec")
    java_value = args.java or config.get("java")

    if not client_value:
        raise PatcherError(
            "Client directory is required. Use --client-root or set 'client_root' "
            "in the local JSON config."
        )
    client_root = Path(client_value).expanduser().resolve()
    if not client_root.is_dir():
        raise PatcherError("Client directory not found: {}".format(client_root))

    gfxes = find_client_gfx(client_root)
    if not gfxes:
        raise PatcherError(
            "Missing supported inventory.gfx. Checked client/res/ui/ingame, "
            "res/ui/ingame, ui/ingame, and the selected directory."
        )

    fdb = find_fdb(client_root)
    fdb_size = validate_fdb(fdb)
    assembly_root = resolve_assembly(assembly_value)

    ffdec = resolve_ffdec(ffdec_value)
    java = resolve_java(java_value)

    primary = gfxes[0]
    work = tempfile.mkdtemp(prefix="LUItemsSorter-")
    work_root = Path(work)
    try:
        progress.advance(1)
        category_metadata = extract_category_metadata(
            fdb, assembly_root, work_root
        )
        category_source = render_category_metadata(category_metadata)
        category_order_source = render_category_order(category_order)
        export_root = work_root / "export"
        export_root.mkdir()
        progress.advance(2)
        run_ffdec(
            ffdec,
            java,
            "script export",
            ["-export", "script", str(export_root), str(primary)],
        )

        action_path = find_exported_script(
            export_root, "frame_1/DoAction.as"
        )
        window_path = find_exported_script(
            export_root, "__Packages/InventoryWindow.as"
        )
        action_original = action_path.read_text(encoding="utf-8")
        window_original = window_path.read_text(encoding="utf-8")

        progress.advance(3)
        action_patched, action_already = patch_frame_action(
            action_original, category_metadata, category_order
        )
        window_patched, window_already = patch_inventory_window(window_original)
        progress.advance(4)

        if args.dry_run:
            try:
                timeline_changed = patch_inventory_button_gfx(
                    ffdec,
                    primary,
                    work_root / "inventory.dry-run.gfx",
                    java,
                )
            except InventoryButtonError as exc:
                raise PatcherError(
                    "Could not validate the built-in sort button GFX change: {}"
                    .format(exc)
                )
            progress.advance(5)
            already_patched = (
                action_already and window_already and not timeline_changed
            )
            if already_patched:
                print("Items sorter is already patched; no changes are needed.")
            else:
                print(
                    "Dry run: script anchors and built-in button GFX structure "
                    "validated."
                )
        else:
            progress.advance(4)
            baseline_scripts = work_root / "baseline_scripts"
            shutil.copytree(export_root, baseline_scripts)
            baseline_gfx = work_root / "inventory.baseline.gfx"
            run_ffdec(
                ffdec,
                java,
                "baseline script import",
                ["-importScript", str(primary), str(baseline_gfx),
                 str(baseline_scripts)],
            )
            if not baseline_gfx.is_file() or baseline_gfx.stat().st_size == 0:
                raise PatcherError(
                    "FFDec did not produce a baseline GFX for verification."
                )
            baseline_xml_gfx = work_root / "inventory.baseline-xml.gfx"
            try:
                patch_inventory_button_gfx(
                    ffdec, baseline_gfx, baseline_xml_gfx, java
                )
            except InventoryButtonError as exc:
                raise PatcherError(
                    "Could not prepare the baseline GFX for source comparison: {}"
                    .format(exc)
                )
            baseline_export_root = work_root / "baseline_verify"
            baseline_export_root.mkdir()
            run_ffdec(
                ffdec,
                java,
                "baseline verification export",
                ["-export", "script", str(baseline_export_root),
                 str(baseline_xml_gfx)],
            )
            baseline_action = find_exported_script(
                baseline_export_root, "frame_1/DoAction.as"
            ).read_text(encoding="utf-8")
            baseline_window = find_exported_script(
                baseline_export_root, "__Packages/InventoryWindow.as"
            ).read_text(encoding="utf-8")

            action_path.write_text(action_patched, encoding="utf-8")
            window_path.write_text(window_patched, encoding="utf-8")

            script_gfx = work_root / "inventory.script-patched.gfx"
            run_ffdec(
                ffdec,
                java,
                "script import",
                ["-importScript", str(primary), str(script_gfx),
                 str(export_root)],
            )
            if not script_gfx.is_file() or script_gfx.stat().st_size == 0:
                raise PatcherError(
                    "FFDec did not produce a valid script-patched GFX."
                )

            output_gfx = work_root / "inventory.patched.gfx"
            try:
                timeline_changed = patch_inventory_button_gfx(
                    ffdec, script_gfx, output_gfx, java
                )
            except InventoryButtonError as exc:
                raise PatcherError(
                    "Could not add the built-in sort button to inventory.gfx: {}"
                    .format(exc)
                )
            if not output_gfx.is_file() or output_gfx.stat().st_size == 0:
                raise PatcherError(
                    "FFDec did not produce a valid patched GFX."
                )

            progress.advance(5)
            verify_root = work_root / "verify"
            verify_root.mkdir()
            run_ffdec(
                ffdec,
                java,
                "verification export",
                ["-export", "script", str(verify_root), str(output_gfx)],
            )
            verified_action = find_exported_script(
                verify_root, "frame_1/DoAction.as"
            ).read_text(encoding="utf-8")
            verified_window = find_exported_script(
                verify_root, "__Packages/InventoryWindow.as"
            ).read_text(encoding="utf-8")

            required_markers = [
                "frame_sort_definitions",
                "frame_init_create",
                "frame_drag_stack",
                "frame_close_guard",
                "frame_tab_guard",
                "frame_deactivate_guard",
                "inventory_resize",
            ]
            for marker_id in required_markers:
                begin, end = marker_count(verified_action if marker_id != "inventory_resize"
                                          else verified_window, marker_id)
                if begin != 1 or end != 1:
                    raise PatcherError(
                        "Generated GFX verification failed: marker '{}' was missing "
                        "or duplicated.".format(marker_id)
                    )

            start, end = find_marked_fragment_bounds(
                verified_action, "frame_sort_definitions"
            )
            verified_category_block = verified_action[start:end]
            if any(
                line not in verified_category_block
                for line in category_source.splitlines() + category_order_source.splitlines()
            ):
                raise PatcherError(
                    "Generated GFX verification failed: current category metadata or "
                    "configured category order was missing."
                )

            if strip_mod_blocks(verified_action) != strip_mod_blocks(baseline_action):
                raise PatcherError(
                    "Generated GFX verification failed: original frame_1/DoAction.as "
                    "surrounding code changed unexpectedly."
                )
            if strip_mod_blocks(
                verified_window, ignore_lines=("var buttonSort;",)
            ) != strip_mod_blocks(
                baseline_window, ignore_lines=("var buttonSort;",)
            ):
                raise PatcherError(
                    "Generated GFX verification failed: original InventoryWindow.as "
                    "surrounding code changed unexpectedly."
                )

            if (
                "inventoryWindow.buttonSort" not in verified_action
                or "hitArea = ItemsSortButton.hitRegion" not in verified_action
                or 'gotoAndPlay("rollover")' not in verified_action
                or 'gotoAndPlay("press")' not in verified_action
                or 'gotoAndPlay("release")' not in verified_action
                or 'gotoAndPlay("rollout")' not in verified_action
                or "ItemsSortButton._visible = visibleOnTab;" not in verified_action
                or not has_initial_inventory_sort_button_refresh(verified_action)
                or "function resetInventoryCloseButton()" not in verified_action
                or "inventoryWindow.buttonClose.mouseOver = false;" not in verified_action
                or "inventoryWindow.buttonClose.gotoAndStop(\"rollout\");" not in verified_action
                or 'inventoryWindow.buttonClose.curFrameName = "rollout";' not in verified_action
                or "resetInventoryCloseButton();" not in verified_action
                or "this.buttonSort._x = this.buttonClose._x;" not in verified_window
                or "this.buttonSort._y = this.buttonClose._y + 28;" not in verified_window
            ):
                raise PatcherError(
                    "Generated GFX verification failed: built-in sort button "
                    "interaction or resize wiring was missing."
                )

            already_patched = (
                action_already and window_already and not timeline_changed
            )
            progress.advance(6)
            if already_patched:
                print("Items sorter is already patched; no changes are needed.")
            else:
                backups = []
                for destination in gfxes:
                    backup = backup_and_replace(
                        destination, output_gfx, client_root
                    )
                    backups.append(backup)

                print("Patched GFX installed at:")
                for destination in gfxes:
                    print("  {}".format(destination))
                print("Backups:")
                for backup in backups:
                    print("  {}".format(backup))

        print("Validated cdclient.fdb: {} ({} bytes)".format(fdb, fdb_size))
        print(
            "Generated category metadata: {} healing, {} armor-restoration, {} "
            "imagination-restoration LOTs.".format(
                len(category_metadata["healing"]),
                len(category_metadata["armor_restoration"]),
                len(category_metadata["imagination_restoration"]),
            )
        )
        if not already_patched and args.dry_run:
            print("Targets:")
            for gfx in gfxes:
                print("  {}".format(gfx))

        progress.advance(6)
        save_config(
            config_path,
            {
                "client_root": client_root,
                "assembly_root": assembly_root,
                "ffdec": ffdec,
                "java": Path(java) if java else None,
                "category_order": category_order,
            },
        )
    finally:
        shutil.rmtree(work_root, ignore_errors=True)


if __name__ == "__main__":
    try:
        main()
    except PatcherError as exc:
        print("ERROR: {}".format(exc), file=sys.stderr)
        sys.exit(1)
