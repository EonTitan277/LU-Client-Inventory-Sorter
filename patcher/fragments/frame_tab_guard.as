      if(event.tabName != "my_stuff" && (inventorySortBusy || inventorySortReconcileActive))
      {
         abortInventorySort("active tab changed",true);
      }
      updateInventorySortButton();
