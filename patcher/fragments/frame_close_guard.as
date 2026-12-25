      resetInventoryCloseButton();
      if(inventorySortBusy || inventorySortReconcileActive)
      {
         abortInventorySort("backpack closed");
      }
      inventorySortStackSplitActive = false;
      inventorySortDragActive = false;
