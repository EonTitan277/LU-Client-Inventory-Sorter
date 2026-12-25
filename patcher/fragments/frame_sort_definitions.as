var INVENTORY_SORT_PACE_MS = 50;
var INVENTORY_SORT_RECONCILE_ATTEMPTS = 8;
var INVENTORY_SORT_RECONCILE_DELAY_MS = 250;
var inventorySortBusy = false;
var inventorySortDragActive = false;
var inventorySortStackSplitActive = false;
var inventorySortReconcileActive = false;
var inventorySortGeneration = 0;
var inventorySortQueue = new Array();
var inventorySortQueueIndex = 0;
var inventorySortPendingFinalMap = new Object();
var inventorySortPendingSnapshot = new Array();
var inventorySortButton;
var INVENTORY_SORT_RESTORATIVE_CATEGORY_BY_LOT = new Object();
function registerInventorySortLots(lots, category)
{
   var i = 0;
   while(i < lots.length)
   {
      INVENTORY_SORT_RESTORATIVE_CATEGORY_BY_LOT[lots[i]] = category;
      i++;
   }
}
// DYNAMIC_CATEGORY_METADATA
function getInventorySortCategory(item)
{
   var restorativeCategory = INVENTORY_SORT_RESTORATIVE_CATEGORY_BY_LOT[Number(item.templateID)];
   if(restorativeCategory != undefined)
   {
      return restorativeCategory;
   }
   if(item.equipLocation == "special_l")
   {
      return 4;
   }
   if(item.equipLocation == "special_r")
   {
      return 5;
   }
   if(item.equipLocation == "head" || item.equipLocation == "hair" || item.equipLocation == "clavicle" || item.equipLocation == "legs" || item.equipLocation == "trinket_l" || item.equipLocation == "trinket_r" || item.equipLocation == "chest")
   {
      return 4;
   }
   return 3;
}
function getInventorySortDisplayName(item)
{
   var displayName = item.displayName;
   if(displayName == undefined || displayName == null || String(displayName) == "")
   {
      var details = _global.callGameService("GetItemDetails",{templateID:Number(item.templateID)});
      if(details != undefined && details != null && details.displayName != undefined && details.displayName != null)
      {
         displayName = details.displayName;
      }
   }
   if(displayName == undefined || displayName == null)
   {
      return "";
   }
   return String(displayName).toLowerCase();
}
function logInventorySort(message)
{
   trace("[LU Inventory Sorter] " + message);
}
function updateInventorySortButton()
{
   if(inventorySortButton == undefined)
   {
      return undefined;
   }
   var visibleOnTab = inventoryWindow != undefined && inventoryWindow.getCurrentTabItemType() == 0;
   var isBusy = inventorySortBusy || inventorySortReconcileActive;
   inventorySortButton._visible = visibleOnTab;
   inventorySortButton.hitTestDisable = isBusy || !visibleOnTab;
   inventorySortButton._alpha = isBusy || !visibleOnTab ? 45 : 100;
}
function createInventorySortButton()
{
   inventorySortButton = inventoryWindow.buttonSort;
   if(inventorySortButton == undefined || inventorySortButton.hitRegion == undefined)
   {
      logInventorySort("The built-in buttonSort instance or its hitRegion is missing.");
      return false;
   }
   inventorySortButton.hitArea = inventorySortButton.hitRegion;
   inventorySortButton.gotoAndStop("rollout");
   inventorySortButton.onRollOver = function()
   {
      if(inventorySortBusy || inventorySortReconcileActive)
      {
         return undefined;
      }
      this.gotoAndPlay("rollover");
      _global.sendGameMessage("playSound",{GUID:"{24b13b39-7466-4ec3-afac-e9978dc50a67}"});
   };
   inventorySortButton.onRollOut = function()
   {
      if(!inventorySortBusy && !inventorySortReconcileActive)
      {
         this.gotoAndPlay("rollout");
      }
   };
   inventorySortButton.onPress = function()
   {
      if(!inventorySortBusy && !inventorySortReconcileActive)
      {
         this.gotoAndPlay("press");
         _global.sendGameMessage("playSound",{GUID:"{ff01b1c0-09f2-4950-92ff-be096025fb10}"});
      }
   };
   inventorySortButton.onRelease = function()
   {
      this.gotoAndPlay("release");
      startInventorySort();
   };
   inventorySortButton.onReleaseOutside = function()
   {
      this.gotoAndPlay("rollout");
   };
   _global.TooltipMgr.addTooltip(inventorySortButton,{style:"label",linger:0,displaySide:"top",data:{label:"Sort Items"}});
   positionInventorySortButton();
   updateInventorySortButton();
   return true;
}
function positionInventorySortButton()
{
   if(inventorySortButton != undefined && inventoryWindow.buttonClose != undefined)
   {
      inventorySortButton._x = inventoryWindow.buttonClose._x;
      inventorySortButton._y = inventoryWindow.buttonClose._y + 28;
   }
}
function resetInventoryCloseButton()
{
   if(inventoryWindow != undefined && inventoryWindow.buttonClose != undefined)
   {
      inventoryWindow.buttonClose.mouseOver = false;
      inventoryWindow.buttonClose.mouseDown = false;
      inventoryWindow.buttonClose.gotoAndStop("rollout");
      inventoryWindow.buttonClose.curFrameName = "rollout";
      inventoryWindow.buttonClose.animating = false;
   }
}
function showInventorySortStatus(message)
{
   _global.sendUIMessage("ToggleTooltip",{iTime:4000,bShow:true,strDialogText:message});
}
function abortInventorySort(reason)
{
   inventorySortGeneration++;
   inventorySortBusy = false;
   inventorySortReconcileActive = false;
   inventorySortQueue = new Array();
   inventorySortQueueIndex = 0;
   inventorySortPendingFinalMap = new Object();
   inventorySortPendingSnapshot = new Array();
   updateInventorySortButton();
   logInventorySort("ABORT: " + reason);
   showInventorySortStatus("Inventory sort aborted: " + reason);
}
function isInventorySortConflictActive()
{
   if(inventorySortDragActive)
   {
      return "an item drag is active";
   }
   if(inventorySortStackSplitActive)
   {
      return "a stack operation is active";
   }
   if(_global.LayoutMgr.isWidgetActive("VendorWindow"))
   {
      return "a vendor window is active";
   }
   if(_global.LayoutMgr.isWidgetActive("Bank"))
   {
      return "the bank is active";
   }
   return "";
}
function startInventorySort()
{
   showInventorySortStatus("Sort trigger received: checking Items/My Stuff inventory.");
   if(inventorySortBusy || inventorySortReconcileActive)
   {
      logInventorySort("REJECT: sort already queued");
      showInventorySortStatus("Inventory sort rejected: a sort is already running.");
      return false;
   }
   var conflict = isInventorySortConflictActive();
   if(conflict != "")
   {
      logInventorySort("REJECT: " + conflict);
      showInventorySortStatus("Inventory sort rejected: " + conflict + ".");
      return false;
   }
   if(inventoryWindow == undefined || widgetAnimator == undefined || !widgetAnimator.isIn())
   {
      logInventorySort("REJECT: backpack widget is not fully open");
      showInventorySortStatus("Inventory sort rejected: backpack is not fully open.");
      return false;
   }
   if(inventoryWindow.getCurrentTabItemType() != 0)
   {
      logInventorySort("REJECT: active tab is not Items/My Stuff");
      showInventorySortStatus("Inventory sort rejected: select Items/My Stuff.");
      return false;
   }
   var tabData = inventoryWindow.findTabForInventoryType(0);
   if(tabData == undefined || tabData.containerControl == undefined)
   {
      logInventorySort("ABORT: Items/My Stuff container unavailable");
      return false;
   }
   var container = tabData.containerControl;
   var items = container.items;
   if(items == undefined || !(items instanceof Array))
   {
      logInventorySort("ABORT: invalid Items/My Stuff snapshot");
      return false;
   }
   var snapshot = new Array();
   var idsSeen = new Object();
   var locationsSeen = new Object();
   var unnamedCount = 0;
   var i = 0;
   while(i < items.length)
   {
      var item = items[i];
      if(item == undefined)
      {
         abortInventorySort("snapshot contains an undefined item");
         return false;
      }
      if(item.id == undefined || item.id == null)
      {
         abortInventorySort("item at snapshot index " + i + " has no object ID");
         return false;
      }
      if(idsSeen[item.id] == true)
      {
         abortInventorySort("snapshot contains duplicate object ID " + item.id);
         return false;
      }
      idsSeen[item.id] = true;
      if(item.location == undefined || item.location == null || _global.isNaN(item.location))
      {
         abortInventorySort("item " + item.id + " has no usable location");
         return false;
      }
      var location = Number(item.location);
      if(location < 0 || location != Math.floor(location) || location >= container.size)
      {
         abortInventorySort("item " + item.id + " has invalid location " + location);
         return false;
      }
      if(locationsSeen[location] == true)
      {
         abortInventorySort("snapshot contains duplicate occupied location " + location);
         return false;
      }
      locationsSeen[location] = true;
      if(item.templateID == undefined || item.templateID == null || _global.isNaN(item.templateID))
      {
         abortInventorySort("item " + item.id + " has no numeric LOT/template ID");
         return false;
      }
      if(item.subkey == undefined || item.subkey == null)
      {
         abortInventorySort("item " + item.id + " has no subkey");
         return false;
      }
      if(item.type != 0)
      {
         abortInventorySort("item " + item.id + " is not inventory type 0");
         return false;
      }
      if(item.inTrade != undefined && item.inTrade == true)
      {
         abortInventorySort("item " + item.id + " is participating in a trade");
         return false;
      }
      var displayName = "";
      try
      {
         displayName = getInventorySortDisplayName(item);
      }
      catch(e)
      {
         abortInventorySort("could not resolve display name for item " + item.id + ": " + e);
         return false;
      }
      if(displayName == "")
      {
         unnamedCount++;
      }
      snapshot.push({item:item,category:getInventorySortCategory(item),displayName:displayName,lot:Number(item.templateID)});
      i++;
   }
   snapshot.sort(function(a,b)
   {
      if(a.category < b.category)
      {
         return -1;
      }
      if(a.category > b.category)
      {
         return 1;
      }
      if(a.displayName != b.displayName)
      {
         if(a.displayName == "")
         {
            return 1;
         }
         if(b.displayName == "")
         {
            return -1;
         }
         if(a.displayName < b.displayName)
         {
            return -1;
         }
         return 1;
      }
      if(a.lot < b.lot)
      {
         return -1;
      }
      if(a.lot > b.lot)
      {
         return 1;
      }
      var aID = String(a.item.id);
      var bID = String(b.item.id);
      if(aID < bID)
      {
         return -1;
      }
      if(aID > bID)
      {
         return 1;
      }
      return 0;
   });
   try
   {
      var slots = new Array(container.size);
      i = 0;
      while(i < items.length)
      {
         slots[Number(items[i].location)] = items[i];
         i++;
      }
      inventorySortQueue = new Array();
      i = 0;
      while(i < snapshot.length)
      {
         var desired = snapshot[i].item;
         var occupant = slots[i];
         if(occupant == undefined || occupant.id != desired.id)
         {
            var oldLocation = -1;
            var slotIndex = 0;
            while(slotIndex < slots.length)
            {
               if(slots[slotIndex] != undefined && slots[slotIndex].id == desired.id)
               {
                  oldLocation = slotIndex;
                  break;
               }
               slotIndex++;
            }
            if(oldLocation < 0)
            {
               abortInventorySort("desired item " + desired.id + " is missing from the simulated slots");
               return false;
            }
            inventorySortQueue.push({item:desired,slot:i,oldSlot:oldLocation,occupant:occupant});
            slots[oldLocation] = occupant;
            slots[i] = desired;
         }
         i++;
      }
      inventorySortGeneration++;
      var generation = inventorySortGeneration;
      inventorySortBusy = inventorySortQueue.length > 0;
      inventorySortPendingSnapshot = snapshot;
      inventorySortPendingFinalMap = new Object();
      i = 0;
      while(i < snapshot.length)
      {
         var finalItem = snapshot[i].item;
         inventorySortPendingFinalMap[finalItem.id] = i;
         i++;
      }
      updateInventorySortButton();
      logInventorySort("SNAPSHOT: " + snapshot.length + " Items/My Stuff items; alphabetical by display name; " + unnamedCount + " item(s) use LOT/ID fallback; " + inventorySortQueue.length + " swaps");
      inventorySortQueueIndex = 0;
      var unnamedStatus = unnamedCount == 0 ? "" : " " + unnamedCount + " item(s) without display names use LOT/ID order.";
      if(inventorySortBusy)
      {
         showInventorySortStatus("Inventory sort queued: " + inventorySortQueue.length + " move(s). Persistence is not verified." + unnamedStatus);
         sendNextInventorySortMove(generation);
      }
      else
      {
         logInventorySort("COMPLETE: inventory already in requested category order");
         inventorySortReconcileActive = true;
         updateInventorySortButton();
         showInventorySortStatus("Items/My Stuff is already in the requested order; verifying inventory." + unnamedStatus);
         startInventorySortReconciliation(0,generation);
      }
      return true;
   }
   catch(e)
   {
      abortInventorySort("exception during swap generation: " + e);
      return false;
   }
}
function sendNextInventorySortMove(generation)
{
   if(generation != inventorySortGeneration || !inventorySortBusy)
   {
      return undefined;
   }
   if(inventorySortQueueIndex >= inventorySortQueue.length)
   {
      inventorySortBusy = false;
      logInventorySort("COMPLETE: swap queue sent");
      inventorySortReconcileActive = true;
      updateInventorySortButton();
      inventorySortQueue = new Array();
      inventorySortQueueIndex = 0;
      startInventorySortReconciliation(0,generation);
      return undefined;
   }
   var move = inventorySortQueue[inventorySortQueueIndex];
   inventorySortQueueIndex++;
   try
   {
      if(move.item.id == undefined || move.item.subkey == undefined)
      {
         abortInventorySort("queue item lost object ID or subkey");
         return undefined;
      }
      logInventorySort("SEND: id=" + move.item.id + " lot=" + move.item.templateID + " slot=" + move.slot + " subkey=" + move.item.subkey);
      _global.sendGameObjectMessage("localCharacter","MoveItemInInventory",{
         inventoryType:move.item.type,
         iObjID:move.item.id,
         slot:move.slot,
         subkey:move.item.subkey
      });
      if(generation != inventorySortGeneration || !inventorySortBusy)
      {
         return undefined;
      }
      if(move.occupant != undefined)
      {
         move.occupant.location = move.oldSlot;
      }
      move.item.location = move.slot;
      var tabData = inventoryWindow.findTabForInventoryType(0);
      tabData.containerControl.flowItems();
      tabData.containerControl.render();
      var queueGeneration = generation;
      _global.setTimeout(gfx.utils.Delegate.create(this,function()
      {
         sendNextInventorySortMove(queueGeneration);
      }),INVENTORY_SORT_PACE_MS);
   }
   catch(e)
   {
      abortInventorySort("exception while sending move " + inventorySortQueueIndex + ": " + e);
   }
}
function getInventorySortItemCount(item)
{
   if(item.stackSize != undefined && item.stackSize != null)
   {
      return Number(item.stackSize);
   }
   if(item.count != undefined && item.count != null)
   {
      return Number(item.count);
   }
   return undefined;
}
function reconcileInventorySortResult(authoritative)
{
   if(authoritative == undefined || authoritative == null || authoritative.items == undefined || !(authoritative.items instanceof Array))
   {
      return false;
   }
   var authoritativeItems = authoritative.items;
   var actualLocations = new Object();
   var i = 0;
   while(i < authoritativeItems.length)
   {
      var item = authoritativeItems[i];
      if(item == undefined || item.id == undefined || item.location == undefined)
      {
         abortInventorySort("authoritative refresh contains an invalid item");
         return false;
      }
      if(actualLocations[item.id] != undefined)
      {
         abortInventorySort("authoritative refresh contains duplicate object ID " + item.id);
         return false;
      }
      actualLocations[item.id] = Number(item.location);
      i++;
   }
   i = 0;
   while(i < inventorySortPendingSnapshot.length)
   {
      var expectedItem = inventorySortPendingSnapshot[i].item;
      var actualLocation = actualLocations[expectedItem.id];
      var expectedLocation = inventorySortPendingFinalMap[expectedItem.id];
      if(actualLocation == undefined || expectedLocation == undefined || actualLocation != expectedLocation)
      {
         return false;
      }
      i++;
   }
   i = 0;
   while(i < authoritativeItems.length)
   {
      var current = authoritativeItems[i];
      var foundOriginal = false;
      var j = 0;
      while(j < inventorySortPendingSnapshot.length)
      {
         var original = inventorySortPendingSnapshot[j].item;
         if(original.id == current.id)
         {
            foundOriginal = true;
            if(original.templateID != current.templateID || original.subkey != current.subkey)
            {
               return false;
            }
            var originalCount = getInventorySortItemCount(original);
            var currentCount = getInventorySortItemCount(current);
            if(originalCount != undefined && currentCount != undefined && originalCount != currentCount)
            {
               return false;
            }
            break;
         }
         j++;
      }
      if(!foundOriginal)
      {
         return false;
      }
      i++;
   }
   if(authoritativeItems.length != inventorySortPendingSnapshot.length)
   {
      return false;
   }
   return true;
}
function restoreInventorySortFromAuthoritative(authoritative)
{
   var tabData = inventoryWindow.findTabForInventoryType(0);
   if(tabData == undefined || tabData.containerControl == undefined)
   {
      return false;
   }
   tabData.containerControl.setSize(authoritative.size);
   tabData.containerControl.setItems(authoritative.items,false);
   tabData.containerControl.flowItems();
   tabData.containerControl.render();
   return true;
}
function startInventorySortReconciliation(attempt, generation)
{
   if(!inventorySortReconcileActive || generation != inventorySortGeneration)
   {
      return undefined;
   }
   var tabData = inventoryWindow.findTabForInventoryType(0);
   if(tabData == undefined)
   {
      abortInventorySort("Items/My Stuff container unavailable during reconciliation");
      return undefined;
   }
   var size = tabData.containerControl.size;
   var authoritative = _global.callGameService("GetInventoryItems",{invType:0,count:size,offset:0});
   if(authoritative == undefined || authoritative == null)
   {
      if(attempt + 1 < INVENTORY_SORT_RECONCILE_ATTEMPTS)
      {
         _global.setTimeout(gfx.utils.Delegate.create(this,function()
         {
            startInventorySortReconciliation(attempt + 1,generation);
         }),INVENTORY_SORT_RECONCILE_DELAY_MS);
      }
      else
      {
         abortInventorySort("authoritative inventory refresh timed out");
      }
      return undefined;
   }
   if(reconcileInventorySortResult(authoritative))
   {
      inventorySortReconcileActive = false;
      inventorySortGeneration++;
      inventorySortPendingFinalMap = new Object();
      inventorySortPendingSnapshot = new Array();
      inventorySortBusy = false;
      updateInventorySortButton();
      logInventorySort("COMPLETE: authoritative reconciliation passed");
      showInventorySortStatus("Inventory sort complete and verified.");
   }
   else
   {
      if(inventorySortReconcileActive && attempt + 1 < INVENTORY_SORT_RECONCILE_ATTEMPTS)
      {
         _global.setTimeout(gfx.utils.Delegate.create(this,function()
         {
            startInventorySortReconciliation(attempt + 1,generation);
         }),INVENTORY_SORT_RECONCILE_DELAY_MS);
         return undefined;
      }
      restoreInventorySortFromAuthoritative(authoritative);
      inventorySortReconcileActive = false;
      inventorySortGeneration++;
      inventorySortPendingFinalMap = new Object();
      inventorySortPendingSnapshot = new Array();
      inventorySortBusy = false;
      updateInventorySortButton();
      logInventorySort("ABORT: reconciliation mismatch");
      showInventorySortStatus("Inventory sort failed reconciliation; authoritative inventory restored.");
   }
}
