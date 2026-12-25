      if(inventorySortBusy || inventorySortReconcileActive)
      {
         abortInventorySort("backpack deactivated");
      }
      inventorySortDragActive = false;
      inventorySortStackSplitActive = false;
