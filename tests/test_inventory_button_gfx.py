import unittest
import xml.etree.ElementTree as ET

from inventory_button_gfx import InventoryButtonError, patch_button_tree


def button_gfx_tree():
    return ET.fromstring(
        """
        <swf>
          <tags>
            <item type="DefineExternalImage" characterID="20"
                  fileName="Inventory_I1B.dds" />
            <item type="DefineShapeTag" shapeId="21">
              <shapes>
                <item type="FILLSTYLE" bitmapId="20" />
              </shapes>
            </item>
            <item type="DefineShapeTag" shapeId="106">
              <shapes>
                <item type="FILLSTYLE" color="white" />
              </shapes>
            </item>
            <item type="DefineSpriteTag" spriteId="105" frameCount="1">
              <subTags />
            </item>
            <item type="DefineSpriteTag" spriteId="107" frameCount="1">
              <subTags />
            </item>
            <item type="DefineSpriteTag" spriteId="110" frameCount="1">
              <subTags />
            </item>
            <item type="DefineSpriteTag" spriteId="111" frameCount="25">
              <subTags>
                <item type="PlaceObject2Tag" characterId="105" depth="1"
                      name="hitRegion" placeFlagHasCharacter="true"
                      placeFlagMove="false">
                  <matrix type="MATRIX" hasScale="false"
                          translateX="-250" translateY="-250" />
                </item>
                <item type="PlaceObject2Tag" characterId="107" depth="3"
                      placeFlagHasCharacter="true" placeFlagMove="false"
                      placeFlagHasColorTransform="true">
                  <matrix type="MATRIX" hasScale="false" />
                  <colorTransform type="CXFORMWITHALPHA" alphaMultTerm="0" />
                </item>
                <item type="PlaceObject2Tag" characterId="110" depth="5"
                      placeFlagHasCharacter="true" placeFlagMove="false">
                  <matrix type="MATRIX" hasScale="false"
                          translateX="-250" translateY="-250" />
                </item>
                <item type="ShowFrameTag" />
                <item type="FrameLabelTag" name="rollover" />
                <item type="PlaceObject2Tag" depth="3"
                      placeFlagHasCharacter="false" placeFlagMove="true"
                      placeFlagHasMatrix="true" placeFlagHasColorTransform="true">
                  <matrix type="MATRIX" hasScale="true" scaleX="0.93600464"
                          scaleY="0.93600464" translateX="-234" translateY="-234" />
                  <colorTransform type="CXFORMWITHALPHA" alphaMultTerm="51" />
                </item>
                <item type="PlaceObject2Tag" depth="3"
                      placeFlagHasCharacter="false" placeFlagMove="true"
                      placeFlagHasMatrix="true" placeFlagHasColorTransform="true">
                  <matrix type="MATRIX" hasScale="true" scaleX="0.98358154"
                          scaleY="0.98358154" translateX="-246" translateY="-246" />
                  <colorTransform type="CXFORMWITHALPHA" alphaMultTerm="103" />
                </item>
                <item type="ShowFrameTag" />
                <item type="FrameLabelTag" name="press" />
                <item type="ShowFrameTag" />
                <item type="FrameLabelTag" name="release" />
                <item type="ShowFrameTag" />
                <item type="FrameLabelTag" name="rollout" />
                <item type="ShowFrameTag" />
              </subTags>
            </item>
            <item type="DefineSpriteTag" spriteId="115" frameCount="1">
              <subTags>
                <item type="PlaceObject2Tag" characterId="111" depth="29"
                      name="buttonClose" placeFlagHasCharacter="true"
                      placeFlagHasClipActions="false" placeFlagHasMatrix="true"
                      placeFlagHasName="true" placeFlagMove="false">
                  <matrix type="MATRIX" hasScale="false"
                          translateX="4812" translateY="355" />
                </item>
              </subTags>
            </item>
          </tags>
        </swf>
        """
    )


class InventoryButtonGfxTests(unittest.TestCase):
    def test_adds_reusable_icon_button_and_is_idempotent(self):
        root = button_gfx_tree()

        self.assertTrue(patch_button_tree(root))

        window = root.find(".//item[@type='DefineSpriteTag'][@spriteId='115']")
        placement = window.find(
            "./subTags/item[@type='PlaceObject2Tag'][@name='buttonSort']"
        )
        self.assertEqual(placement.get("characterId"), "116")
        self.assertEqual(placement.get("depth"), "30")
        self.assertEqual(
            placement.find("matrix").get("nTranslateBits"), "14"
        )
        sprite = root.find(
            ".//item[@type='DefineSpriteTag'][@spriteId='116']"
        )
        labels = {
            tag.get("name")
            for tag in sprite.findall("./subTags/item[@type='FrameLabelTag']")
        }
        self.assertEqual(labels, {"rollover", "press", "release", "rollout"})
        icon = sprite.find(
            "./subTags/item[@type='PlaceObject2Tag'][@characterId='21']"
        )
        self.assertIsNotNone(icon)
        highlight = sprite.find(
            "./subTags/item[@type='PlaceObject2Tag'][@depth='3']"
        )
        self.assertEqual(highlight.get("characterId"), "106")
        self.assertEqual(
            [
                tag.find("colorTransform").get("alphaMultTerm")
                for tag in sprite.findall(
                    "./subTags/item[@type='PlaceObject2Tag'][@depth='3']"
                )
            ],
            ["0", "51", "103"],
        )
        self.assertFalse(patch_button_tree(root))

    def test_rejects_an_existing_incomplete_button_instance(self):
        root = button_gfx_tree()
        window = root.find(".//item[@type='DefineSpriteTag'][@spriteId='115']")
        ET.SubElement(
            window.find("subTags"),
            "item",
            {
                "type": "PlaceObject2Tag",
                "characterId": "999",
                "depth": "30",
                "name": "buttonSort",
            },
        )

        with self.assertRaises(InventoryButtonError):
            patch_button_tree(root)


if __name__ == "__main__":
    unittest.main()
