#!/usr/bin/env python3
"""Add the built-in sort button to an inventory GFX timeline."""

import argparse
import copy
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path


class InventoryButtonError(RuntimeError):
    pass


ICON_SCALE = 25.0 / 47.0
HIT_AREA_SCALE = 1.52
TWIPS_PER_PIXEL = 20
CLOSE_BUTTON_HEIGHT_PX = 25
BUTTON_GAP_PX = 3


def run_ffdec(ffdec, java, stage, arguments):
    command = [str(ffdec)]
    if Path(ffdec).suffix.lower() == ".jar":
        if not java:
            raise InventoryButtonError(
                "Java is required to run FFDec JAR '{}'."
                .format(ffdec)
            )
        command = [str(java), "-jar", str(ffdec)]
    command.extend(arguments)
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
        raise InventoryButtonError(
            "Could not start FFDec during {}: {}".format(stage, exc)
        )
    if completed.returncode != 0:
        details = "\n".join(completed.stdout.splitlines()[-20:])
        raise InventoryButtonError(
            "FFDec {} failed with exit code {}:\n{}".format(
                stage, completed.returncode, details
            )
        )


def _single_tag(root, tag_type, attribute, value, description):
    matches = [
        item for item in root.iter("item")
        if item.get("type") == tag_type and item.get(attribute) == str(value)
    ]
    if len(matches) != 1:
        raise InventoryButtonError(
            "Expected exactly one {} ({}={}), found {}."
            .format(description, attribute, value, len(matches))
        )
    return matches[0]


def _subtags(sprite, description):
    subtags = sprite.find("subTags")
    if subtags is None:
        raise InventoryButtonError("{} has no subTags.".format(description))
    return subtags


def _signed_bit_count(value):
    bits = 1
    while value < -(1 << (bits - 1)) or value >= (1 << (bits - 1)):
        bits += 1
    return bits


def _set_matrix(matrix, scale_x, scale_y, translate_x, translate_y):
    scale_bits = max(
        _signed_bit_count(round(scale_x * 65536)),
        _signed_bit_count(round(scale_y * 65536)),
    )
    translate_bits = max(
        _signed_bit_count(translate_x),
        _signed_bit_count(translate_y),
    )
    matrix.attrib.clear()
    matrix.attrib.update(
        {
            "type": "MATRIX",
            "hasRotate": "false",
            "hasScale": "true",
            "nRotateBits": "0",
            "nScaleBits": str(scale_bits),
            "nTranslateBits": str(translate_bits),
            "scaleX": "{:.8f}".format(scale_x),
            "scaleY": "{:.8f}".format(scale_y),
            "translateX": str(translate_x),
            "translateY": str(translate_y),
        }
    )


def _scale_existing_matrix(matrix, factor):
    if matrix is None:
        raise InventoryButtonError("A sprite frame is missing its placement matrix.")
    scale_x = float(matrix.get("scaleX", "1")) * factor
    scale_y = float(matrix.get("scaleY", "1")) * factor
    _set_matrix(matrix, scale_x, scale_y, 0, 0)


def _validate_icon(root):
    image = _single_tag(
        root, "DefineExternalImage", "characterID", 20, "sort icon image"
    )
    if image.get("fileName", "").lower() != "inventory_i1b.dds":
        raise InventoryButtonError(
            "Image/child: 20 is not Inventory_I1B.dds."
        )
    shape = _single_tag(root, "DefineShapeTag", "shapeId", 21, "sort icon shape")
    if not any(
        fill.get("bitmapId") == "20"
        for fill in shape.iter("item")
        if fill.get("type") == "FILLSTYLE"
    ):
        raise InventoryButtonError(
            "Shape/child: 21 does not use Image/child: 20."
        )
    _single_tag(root, "DefineShapeTag", "shapeId", 106, "rollover highlight shape")
    return shape


def _find_sort_instance(root, inventory_window):
    matches = [
        item for item in _subtags(inventory_window, "InventoryWindow sprite").findall("item")
        if item.get("type") == "PlaceObject2Tag"
        and item.get("name") == "buttonSort"
    ]
    if len(matches) > 1:
        raise InventoryButtonError(
            "InventoryWindow contains duplicate buttonSort instances."
        )
    if not matches:
        return None
    return matches[0]


def _max_character_id(root):
    identifiers = []
    for item in root.iter("item"):
        for attribute in (
            "characterID", "characterId", "spriteId", "shapeId", "buttonId",
        ):
            value = item.get(attribute)
            if value and value.isdigit():
                identifiers.append(int(value))
    return max(identifiers, default=0)


def _ensure_rollover_highlight(sprite, close_button_sprite):
    subtags = _subtags(sprite, "sort button sprite")
    expected = {}
    frame = 1
    for tag in _subtags(close_button_sprite, "Close Button sprite").findall("item"):
        if tag.get("type") == "ShowFrameTag":
            frame += 1
        elif tag.get("type") == "PlaceObject2Tag" and tag.get("depth") == "3":
            highlight = copy.deepcopy(tag)
            if highlight.get("placeFlagHasCharacter") == "true":
                if highlight.get("characterId") != "107":
                    raise InventoryButtonError(
                        "Close Button rollover layer has an unexpected character."
                    )
                highlight.set("characterId", "106")
                highlight.set("name", "sortRolloverHighlight")
            expected.setdefault(frame, []).append(highlight)

    if not expected:
        raise InventoryButtonError(
            "Could not locate the Close Button's rollover highlight animation."
        )

    actual = {}
    frame = 1
    for tag in subtags.findall("item"):
        if tag.get("type") == "PlaceObject2Tag" and tag.get("depth") == "3":
            actual.setdefault(frame, []).append(tag)
        elif tag.get("type") == "ShowFrameTag":
            frame += 1

    if {
        frame: [ET.tostring(tag, encoding="unicode") for tag in tags]
        for frame, tags in actual.items()
    } == {
        frame: [ET.tostring(tag, encoding="unicode") for tag in tags]
        for frame, tags in expected.items()
    }:
        return False

    for tag in list(subtags.findall("item")):
        if tag.get("type") == "PlaceObject2Tag" and tag.get("depth") == "3":
            subtags.remove(tag)

    current_frame = 1
    insertions = 0
    for index, tag in enumerate(list(subtags.findall("item"))):
        if tag.get("type") != "ShowFrameTag":
            continue
        for highlight in expected.get(current_frame, []):
            subtags.insert(index + insertions, highlight)
            insertions += 1
        current_frame += 1
    if current_frame - 1 < max(expected):
        raise InventoryButtonError(
            "Sort button timeline is shorter than the Close Button highlight animation."
        )
    return True


def _verify_button(root, inventory_window, button_placement):
    character_id = button_placement.get("characterId")
    sprite = _single_tag(
        root, "DefineSpriteTag", "spriteId", character_id, "sort button sprite"
    )
    _single_tag(
        root, "DefineShapeTag", "shapeId", 106, "rollover highlight shape"
    )
    labels = {
        tag.get("name")
        for tag in _subtags(sprite, "sort button sprite").findall("item")
        if tag.get("type") == "FrameLabelTag"
    }
    required_labels = {"rollover", "press", "release", "rollout"}
    if not required_labels.issubset(labels):
        raise InventoryButtonError(
            "Sort button sprite is missing frame labels: {}."
            .format(", ".join(sorted(required_labels - labels)))
        )
    hit_region = [
        tag for tag in _subtags(sprite, "sort button sprite").findall("item")
        if tag.get("type") == "PlaceObject2Tag"
        and tag.get("name") == "hitRegion"
        and tag.get("characterId") == "105"
    ]
    icon = [
        tag for tag in _subtags(sprite, "sort button sprite").findall("item")
        if tag.get("type") == "PlaceObject2Tag"
        and tag.get("characterId") == "21"
    ]
    highlight = [
        tag for tag in _subtags(sprite, "sort button sprite").findall("item")
        if tag.get("type") == "PlaceObject2Tag"
        and tag.get("depth") == "3"
        and tag.get("characterId") == "106"
    ]
    if not hit_region or not icon or not highlight:
        raise InventoryButtonError(
            "Sort button sprite must contain the Close Button hit region, Shape/child: 21, and rollover Shape/child: 106."
        )
    if highlight[0].find("colorTransform") is None or highlight[0].find("colorTransform").get("alphaMultTerm") != "0":
        raise InventoryButtonError(
            "Sort button rollover highlight must start transparent and fade in."
        )
    if button_placement.get("depth") == "":
        raise InventoryButtonError("Sort button placement has no depth.")
    if inventory_window.get("spriteId") != "115":
        raise InventoryButtonError("buttonSort is not inside Sprite/child: 115.")
    return sprite


def patch_button_tree(root):
    """Insert the sort-button symbol into Sprite 115; return whether changed."""
    _validate_icon(root)
    inventory_window = _single_tag(
        root, "DefineSpriteTag", "spriteId", 115, "InventoryWindow sprite"
    )
    existing = _find_sort_instance(root, inventory_window)
    close_button_sprite = _single_tag(
        root, "DefineSpriteTag", "spriteId", 111, "Close Button sprite"
    )
    if existing is not None:
        sprite = _single_tag(
            root,
            "DefineSpriteTag",
            "spriteId",
            existing.get("characterId"),
            "sort button sprite",
        )
        changed = _ensure_rollover_highlight(sprite, close_button_sprite)
        _verify_button(root, inventory_window, existing)
        return changed

    clone = copy.deepcopy(close_button_sprite)
    new_sprite_id = _max_character_id(root) + 1
    clone.set("spriteId", str(new_sprite_id))

    subtags = _subtags(clone, "Close Button sprite")
    icon_placed = False
    highlight_placed = False
    for tag in list(subtags.findall("item")):
        if tag.get("type") != "PlaceObject2Tag":
            continue
        depth = tag.get("depth")
        if depth == "3":
            if tag.get("characterId") == "107":
                tag.set("characterId", "106")
                tag.set("name", "sortRolloverHighlight")
                highlight_placed = True
            continue
        if depth == "1" and tag.get("placeFlagHasCharacter") == "true":
            matrix = tag.find("matrix")
            if matrix is None:
                raise InventoryButtonError("Close Button hit region has no matrix.")
            _set_matrix(
                matrix,
                HIT_AREA_SCALE,
                HIT_AREA_SCALE,
                -round(250 * HIT_AREA_SCALE),
                -round(250 * HIT_AREA_SCALE),
            )
        elif depth == "5":
            _scale_existing_matrix(tag.find("matrix"), ICON_SCALE)
            if tag.get("placeFlagHasCharacter") == "true":
                tag.set("characterId", "21")
                tag.set("name", "sortIcon")
                icon_placed = True

    if not icon_placed:
        raise InventoryButtonError(
            "Could not locate the Close Button's initial icon placement."
        )
    if not highlight_placed:
        raise InventoryButtonError(
            "Could not locate the Close Button's initial rollover highlight placement."
        )

    _ensure_rollover_highlight(clone, close_button_sprite)

    parent_subtags = _subtags(inventory_window, "InventoryWindow sprite")
    close_placement = next(
        (
            item for item in parent_subtags.findall("item")
            if item.get("type") == "PlaceObject2Tag"
            and item.get("name") == "buttonClose"
        ),
        None,
    )
    if close_placement is None:
        raise InventoryButtonError(
            "InventoryWindow has no named buttonClose placement."
        )

    close_depth = int(close_placement.get("depth"))
    occupied_depths = {
        int(item.get("depth"))
        for item in parent_subtags.findall("item")
        if item.get("type") == "PlaceObject2Tag" and item.get("depth", "").isdigit()
    }
    depth = close_depth + 1
    while depth in occupied_depths:
        depth += 1

    placement = copy.deepcopy(close_placement)
    placement.set("characterId", str(new_sprite_id))
    placement.set("depth", str(depth))
    placement.set("name", "buttonSort")
    placement.set("placeFlagHasClipActions", "false")
    for clip_actions in placement.findall("clipActions"):
        placement.remove(clip_actions)
    close_matrix = close_placement.find("matrix")
    button_matrix = placement.find("matrix")
    if close_matrix is None or button_matrix is None:
        raise InventoryButtonError(
            "Close Button placement is missing its positioning matrix."
        )
    close_x = int(close_matrix.get("translateX", "0"))
    close_y = int(close_matrix.get("translateY", "0"))
    button_y = close_y + (
        CLOSE_BUTTON_HEIGHT_PX + BUTTON_GAP_PX
    ) * TWIPS_PER_PIXEL
    _set_matrix(button_matrix, 1.0, 1.0, close_x, button_y)

    parent_index = list(parent_subtags).index(close_placement)
    parent_subtags.insert(parent_index + 1, placement)

    # Put the new definition before its InventoryWindow timeline reference.
    parent_map = {child: parent for parent in root.iter() for child in parent}
    sprite_container = parent_map.get(inventory_window)
    if sprite_container is None:
        raise InventoryButtonError(
            "Could not locate the InventoryWindow sprite definition container."
        )
    sprite_index = list(sprite_container).index(inventory_window)
    sprite_container.insert(sprite_index, clone)

    _verify_button(root, inventory_window, placement)
    return True


def _export_xml(ffdec, java, gfx_path, xml_path, stage):
    run_ffdec(ffdec, java, stage, ["-swf2xml", str(gfx_path), str(xml_path)])
    if not xml_path.is_file() or xml_path.stat().st_size == 0:
        raise InventoryButtonError("FFDec did not export GFX XML during {}.".format(stage))
    try:
        return ET.parse(str(xml_path))
    except ET.ParseError as exc:
        raise InventoryButtonError(
            "Could not parse FFDec GFX XML during {}: {}".format(stage, exc)
        )


def patch_inventory_button_gfx(ffdec, input_gfx, output_gfx, java=None):
    """Apply and verify the button timeline in a GFX file."""
    input_gfx = Path(input_gfx)
    output_gfx = Path(output_gfx)
    if not input_gfx.is_file():
        raise InventoryButtonError("Input GFX not found: {}".format(input_gfx))
    output_gfx.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="LUInventoryButton-") as temp:
        temp_root = Path(temp)
        source_xml = temp_root / "source.xml"
        tree = _export_xml(ffdec, java, input_gfx, source_xml, "GFX XML export")
        changed = patch_button_tree(tree.getroot())
        if changed:
            patched_xml = temp_root / "patched.xml"
            tree.write(
                str(patched_xml),
                encoding="utf-8",
                xml_declaration=True,
            )
            run_ffdec(
                ffdec,
                java,
                "GFX XML import",
                ["-xml2swf", str(patched_xml), str(output_gfx)],
            )
        else:
            shutil.copy2(input_gfx, output_gfx)

        if not output_gfx.is_file() or output_gfx.stat().st_size == 0:
            raise InventoryButtonError("FFDec did not produce an output GFX.")
        verify_xml = temp_root / "verify.xml"
        verified = _export_xml(
            ffdec, java, output_gfx, verify_xml, "button GFX verification export"
        )
        _validate_icon(verified.getroot())
        verified_window = _single_tag(
            verified.getroot(),
            "DefineSpriteTag",
            "spriteId",
            115,
            "InventoryWindow sprite",
        )
        placement = _find_sort_instance(verified.getroot(), verified_window)
        if placement is None:
            raise InventoryButtonError(
                "Generated GFX is missing the InventoryWindow buttonSort instance."
            )
        _verify_button(verified.getroot(), verified_window, placement)
    return changed


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Add the built-in sort button to an inventory GFX."
    )
    parser.add_argument("--ffdec", required=True, help="FFDec executable or JAR")
    parser.add_argument("--java", help="Java executable used to run an FFDec JAR")
    parser.add_argument("--input-gfx", required=True, help="Input inventory GFX")
    parser.add_argument("--output-gfx", required=True, help="Patched output GFX")
    args = parser.parse_args(argv)
    try:
        changed = patch_inventory_button_gfx(
            args.ffdec, args.input_gfx, args.output_gfx, args.java
        )
    except InventoryButtonError as exc:
        parser.exit(1, "Error: {}\n".format(exc))
    print(
        "Built-in inventory sort button {}."
        .format("added" if changed else "already present")
    )


if __name__ == "__main__":
    main()
