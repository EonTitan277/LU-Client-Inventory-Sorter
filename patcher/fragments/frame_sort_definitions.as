var INVENTORY_SORT_PACE_MS = 50;
var INVENTORY_SORT_RECONCILE_ATTEMPTS = 8;
var INVENTORY_SORT_RECONCILE_DELAY_MS = 250;
var ItemsSortBusy = false;
var ItemsSortDragActive = false;
var ItemsSortStackSplitActive = false;
var ItemsSortReconcileActive = false;
var ItemsSortGeneration = 0;
var ItemsSortQueue = new Array();
var ItemsSortQueueIndex = 0;
var ItemsSortPendingFinalMap = new Object();
var ItemsSortPendingSnapshot = new Array();
var ItemsSortButton;
var INVENTORY_SORT_RESTORATIVE_CATEGORY_BY_LOT = new Object();
function registerItemsSortLots(lots, category)
{
   var i = 0;
   while(i < lots.length)
   {
      INVENTORY_SORT_RESTORATIVE_CATEGORY_BY_LOT[lots[i]] = category;
      i++;
   }
}
// DYNAMIC_CATEGORY_METADATA
// DYNAMIC_CATEGORY_ORDER
function getItemsSortCategory(item)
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
function getItemsSortDisplayName(item)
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
function logItemsSort(message)
{
   trace("[LU Items Sorter] " + message);
}
function updateItemsSortButton()
{
   if(ItemsSortButton == undefined)
   {
      return undefined;
   }
   var visibleOnTab = inventoryWindow != undefined && inventoryWindow.getCurrentTabItemType() == 0;
   var isBusy = ItemsSortBusy || ItemsSortReconcileActive;
   ItemsSortButton._visible = visibleOnTab;
   ItemsSortButton.hitTestDisable = isBusy || !visibleOnTab;
   ItemsSortButton._alpha = isBusy || !visibleOnTab ? 45 : 100;
}
function createItemsSortButton()
{
   ItemsSortButton = inventoryWindow.buttonSort;
   if(ItemsSortButton == undefined || ItemsSortButton.hitRegion == undefined)
   {
      logItemsSort("The built-in buttonSort instance or its hitRegion is missing.");
      return false;
   }
   ItemsSortButton.hitArea = ItemsSortButton.hitRegion;
   ItemsSortButton.gotoAndStop("rollout");
   ItemsSortButton.onRollOver = function()
   {
      if(ItemsSortBusy || ItemsSortReconcileActive)
      {
         return undefined;
      }
      this.gotoAndPlay("rollover");
      _global.sendGameMessage("playSound",{GUID:"{24b13b39-7466-4ec3-afac-e9978dc50a67}"});
   };
   ItemsSortButton.onRollOut = function()
   {
      if(!ItemsSortBusy && !ItemsSortReconcileActive)
      {
         this.gotoAndPlay("rollout");
      }
   };
   ItemsSortButton.onPress = function()
   {
      if(!ItemsSortBusy && !ItemsSortReconcileActive)
      {
         this.gotoAndPlay("press");
         _global.sendGameMessage("playSound",{GUID:"{ff01b1c0-09f2-4950-92ff-be096025fb10}"});
      }
   };
   ItemsSortButton.onRelease = function()
   {
      this.gotoAndPlay("release");
      startItemsSort();
   };
   ItemsSortButton.onReleaseOutside = function()
   {
      this.gotoAndPlay("rollout");
   };
   _global.TooltipMgr.addTooltip(ItemsSortButton,{style:"label",linger:0,displaySide:"top",data:{label:"Sort Items"}});
   positionItemsSortButton();
   updateItemsSortButton();
   return true;
}
function positionItemsSortButton()
{
   if(ItemsSortButton != undefined && inventoryWindow.buttonClose != undefined)
   {
      ItemsSortButton._x = inventoryWindow.buttonClose._x;
      ItemsSortButton._y = inventoryWindow.buttonClose._y + 28;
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
function showItemsSortStatus(message)
{
   _global.sendUIMessage("ToggleTooltip",{iTime:4000,bShow:true,strDialogText:message});
}
function abortItemsSort(reason,silent)
{
   ItemsSortGeneration++;
   ItemsSortBusy = false;
   ItemsSortReconcileActive = false;
   ItemsSortQueue = new Array();
   ItemsSortQueueIndex = 0;
   ItemsSortPendingFinalMap = new Object();
   ItemsSortPendingSnapshot = new Array();
   updateItemsSortButton();
   logItemsSort("ABORT: " + reason);
   if(silent != true)
   {
      showItemsSortStatus("Items Sort aborted: " + reason);
   }
}
function isItemsSortConflictActive()
{
   if(ItemsSortDragActive)
   {
      return "an item drag is active";
   }
   if(ItemsSortStackSplitActive)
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
function startItemsSort()
{
   if(ItemsSortBusy || ItemsSortReconcileActive)
   {
      logItemsSort("REJECT: sort already queued");
      showItemsSortStatus("Items Sort rejected: a sort is already running.");
      return false;
   }
   var conflict = isItemsSortConflictActive();
   if(conflict != "")
   {
      logItemsSort("REJECT: " + conflict);
      showItemsSortStatus("Items Sort rejected: " + conflict + ".");
      return false;
   }
   if(inventoryWindow == undefined || widgetAnimator == undefined || !widgetAnimator.isIn())
   {
      logItemsSort("REJECT: backpack widget is not fully open");
      showItemsSortStatus("Items Sort rejected: backpack is not fully open.");
      return false;
   }
   if(inventoryWindow.getCurrentTabItemType() != 0)
   {
      logItemsSort("REJECT: active tab is not Items/My Stuff");
      showItemsSortStatus("Items Sort rejected: select Items/My Stuff.");
      return false;
   }
   var tabData = inventoryWindow.findTabForInventoryType(0);
   if(tabData == undefined || tabData.containerControl == undefined)
   {
      logItemsSort("ABORT: Items/My Stuff container unavailable");
      return false;
   }
   var container = tabData.containerControl;
   var items = container.items;
   if(items == undefined || !(items instanceof Array))
   {
      logItemsSort("ABORT: invalid Items/My Stuff snapshot");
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
         abortItemsSort("snapshot contains an undefined item");
         return false;
      }
      if(item.id == undefined || item.id == null)
      {
         abortItemsSort("item at snapshot index " + i + " has no object ID");
         return false;
      }
      if(idsSeen[item.id] == true)
      {
         abortItemsSort("snapshot contains duplicate object ID " + item.id);
         return false;
      }
      idsSeen[item.id] = true;
      if(item.location == undefined || item.location == null || _global.isNaN(item.location))
      {
         abortItemsSort("item " + item.id + " has no usable location");
         return false;
      }
      var location = Number(item.location);
      if(location < 0 || location != Math.floor(location) || location >= container.size)
      {
         abortItemsSort("item " + item.id + " has invalid location " + location);
         return false;
      }
      if(locationsSeen[location] == true)
      {
         abortItemsSort("snapshot contains duplicate occupied location " + location);
         return false;
      }
      locationsSeen[location] = true;
      if(item.templateID == undefined || item.templateID == null || _global.isNaN(item.templateID))
      {
         abortItemsSort("item " + item.id + " has no numeric LOT/template ID");
         return false;
      }
      if(item.subkey == undefined || item.subkey == null)
      {
         abortItemsSort("item " + item.id + " has no subkey");
         return false;
      }
      if(item.type != 0)
      {
         abortItemsSort("item " + item.id + " is not inventory type 0");
         return false;
      }
      if(item.inTrade != undefined && item.inTrade == true)
      {
         abortItemsSort("item " + item.id + " is participating in a trade");
         return false;
      }
      var displayName = "";
      try
      {
         displayName = getItemsSortDisplayName(item);
      }
      catch(e)
      {
         abortItemsSort("could not resolve display name for item " + item.id + ": " + e);
         return false;
      }
      if(displayName == "")
      {
         unnamedCount++;
      }
      snapshot.push({item:item,category:getItemsSortCategory(item),displayName:displayName,lot:Number(item.templateID)});
      i++;
   }
   snapshot.sort(function(a,b)
   {
      if(INVENTORY_SORT_CATEGORY_ORDER[a.category] < INVENTORY_SORT_CATEGORY_ORDER[b.category])
      {
         return -1;
      }
      if(INVENTORY_SORT_CATEGORY_ORDER[a.category] > INVENTORY_SORT_CATEGORY_ORDER[b.category])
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
      ItemsSortQueue = new Array();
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
               abortItemsSort("desired item " + desired.id + " is missing from the simulated slots");
               return false;
            }
            ItemsSortQueue.push({item:desired,slot:i,oldSlot:oldLocation,occupant:occupant});
            slots[oldLocation] = occupant;
            slots[i] = desired;
         }
         i++;
      }
      ItemsSortGeneration++;
      var generation = ItemsSortGeneration;
      ItemsSortBusy = ItemsSortQueue.length > 0;
      ItemsSortPendingSnapshot = snapshot;
      ItemsSortPendingFinalMap = new Object();
      i = 0;
      while(i < snapshot.length)
      {
         var finalItem = snapshot[i].item;
         ItemsSortPendingFinalMap[finalItem.id] = i;
         i++;
      }
      updateItemsSortButton();
      logItemsSort("SNAPSHOT: " + snapshot.length + " Items/My Stuff items; alphabetical by display name; " + unnamedCount + " item(s) use LOT/ID fallback; " + ItemsSortQueue.length + " swaps");
      ItemsSortQueueIndex = 0;
      if(ItemsSortBusy)
      {
         sendNextItemsSortMove(generation);
      }
      else
      {
         logItemsSort("COMPLETE: inventory already in requested category order");
         ItemsSortReconcileActive = true;
         updateItemsSortButton();
         startItemsSortReconciliation(0,generation);
      }
      return true;
   }
   catch(e)
   {
      abortItemsSort("exception during swap generation: " + e);
      return false;
   }
}
function sendNextItemsSortMove(generation)
{
   if(generation != ItemsSortGeneration || !ItemsSortBusy)
   {
      return undefined;
   }
   if(ItemsSortQueueIndex >= ItemsSortQueue.length)
   {
      ItemsSortBusy = false;
      logItemsSort("COMPLETE: swap queue sent");
      ItemsSortReconcileActive = true;
      updateItemsSortButton();
      ItemsSortQueue = new Array();
      ItemsSortQueueIndex = 0;
      startItemsSortReconciliation(0,generation);
      return undefined;
   }
   var move = ItemsSortQueue[ItemsSortQueueIndex];
   ItemsSortQueueIndex++;
   try
   {
      if(move.item.id == undefined || move.item.subkey == undefined)
      {
         abortItemsSort("queue item lost object ID or subkey");
         return undefined;
      }
      logItemsSort("SEND: id=" + move.item.id + " lot=" + move.item.templateID + " slot=" + move.slot + " subkey=" + move.item.subkey);
      _global.sendGameObjectMessage("localCharacter","MoveItemInInventory",{
         inventoryType:move.item.type,
         iObjID:move.item.id,
         slot:move.slot,
         subkey:move.item.subkey
      });
      if(generation != ItemsSortGeneration || !ItemsSortBusy)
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
         sendNextItemsSortMove(queueGeneration);
      }),INVENTORY_SORT_PACE_MS);
   }
   catch(e)
   {
      abortItemsSort("exception while sending move " + ItemsSortQueueIndex + ": " + e);
   }
}
function getItemsSortItemCount(item)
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
function reconcileItemsSortResult(authoritative)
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
         abortItemsSort("authoritative refresh contains an invalid item");
         return false;
      }
      if(actualLocations[item.id] != undefined)
      {
         abortItemsSort("authoritative refresh contains duplicate object ID " + item.id);
         return false;
      }
      actualLocations[item.id] = Number(item.location);
      i++;
   }
   i = 0;
   while(i < ItemsSortPendingSnapshot.length)
   {
      var expectedItem = ItemsSortPendingSnapshot[i].item;
      var actualLocation = actualLocations[expectedItem.id];
      var expectedLocation = ItemsSortPendingFinalMap[expectedItem.id];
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
      while(j < ItemsSortPendingSnapshot.length)
      {
         var original = ItemsSortPendingSnapshot[j].item;
         if(original.id == current.id)
         {
            foundOriginal = true;
            if(original.templateID != current.templateID || original.subkey != current.subkey)
            {
               return false;
            }
            var originalCount = getItemsSortItemCount(original);
            var currentCount = getItemsSortItemCount(current);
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
   if(authoritativeItems.length != ItemsSortPendingSnapshot.length)
   {
      return false;
   }
   return true;
}
function restoreItemsSortFromAuthoritative(authoritative)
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
function startItemsSortReconciliation(attempt, generation)
{
   if(!ItemsSortReconcileActive || generation != ItemsSortGeneration)
   {
      return undefined;
   }
   var tabData = inventoryWindow.findTabForInventoryType(0);
   if(tabData == undefined)
   {
      abortItemsSort("Items/My Stuff container unavailable during reconciliation");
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
            startItemsSortReconciliation(attempt + 1,generation);
         }),INVENTORY_SORT_RECONCILE_DELAY_MS);
      }
      else
      {
         abortItemsSort("authoritative inventory refresh timed out");
      }
      return undefined;
   }
   if(reconcileItemsSortResult(authoritative))
   {
      ItemsSortReconcileActive = false;
      ItemsSortGeneration++;
      ItemsSortPendingFinalMap = new Object();
      ItemsSortPendingSnapshot = new Array();
      ItemsSortBusy = false;
      updateItemsSortButton();
      logItemsSort("COMPLETE: authoritative reconciliation passed");
   }
   else
   {
      if(ItemsSortReconcileActive && attempt + 1 < INVENTORY_SORT_RECONCILE_ATTEMPTS)
      {
         _global.setTimeout(gfx.utils.Delegate.create(this,function()
         {
            startItemsSortReconciliation(attempt + 1,generation);
         }),INVENTORY_SORT_RECONCILE_DELAY_MS);
         return undefined;
      }
      restoreItemsSortFromAuthoritative(authoritative);
      ItemsSortReconcileActive = false;
      ItemsSortGeneration++;
      ItemsSortPendingFinalMap = new Object();
      ItemsSortPendingSnapshot = new Array();
      ItemsSortBusy = false;
      updateItemsSortButton();
      logItemsSort("ABORT: reconciliation mismatch");
      showItemsSortStatus("Items Sort failed reconciliation; authoritative inventory restored.");
   }
}
