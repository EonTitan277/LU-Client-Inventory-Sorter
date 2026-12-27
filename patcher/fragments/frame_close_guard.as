      resetInventoryCloseButton();
      if(ItemsSortBusy || ItemsSortReconcileActive)
      {
         abortItemsSort("backpack closed",true);
      }
      ItemsSortStackSplitActive = false;
      ItemsSortDragActive = false;
