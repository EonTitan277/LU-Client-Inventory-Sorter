      if(event.tabName != "my_stuff" && (ItemsSortBusy || ItemsSortReconcileActive))
      {
         abortItemsSort("active tab changed",true);
      }
      updateItemsSortButton();
