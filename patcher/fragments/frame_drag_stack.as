   updateInventorySortButton();
   _root.addMessageListener("UpdateItemDragState",function(args)
   {
      inventorySortDragActive = args.dragging == true;
      if(args.dragging == true)
      {
         if(inventorySortBusy || inventorySortReconcileActive)
         {
            abortInventorySort("an item drag started during the sort",true);
         }
      }
      updateInventorySortButton();
   });
   _root.addMessageListener("AskStackSplitter",function(args)
   {
      inventorySortStackSplitActive = true;
      updateInventorySortButton();
   });
   _root.addMessageListener("ToggleStackSplitter",function(args)
   {
      if(args == undefined || args.visible == false)
      {
         inventorySortStackSplitActive = false;
         updateInventorySortButton();
      }
      else if(args.visible == true)
      {
         inventorySortStackSplitActive = true;
         updateInventorySortButton();
      }
   });
