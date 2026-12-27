      resetInventoryCloseButton();
      if(inventorySortBusy || inventorySortReconcileActive)
      {
         abortInventorySort("backpack closed",true);
      }
      inventorySortStackSplitActive = false;
      inventorySortDragActive = false;
