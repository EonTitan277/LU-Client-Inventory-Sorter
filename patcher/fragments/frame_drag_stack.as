   updateItemsSortButton();
   _root.addMessageListener("UpdateItemDragState",function(args)
   {
      ItemsSortDragActive = args.dragging == true;
      if(args.dragging == true)
      {
         if(ItemsSortBusy || ItemsSortReconcileActive)
         {
            abortItemsSort("an item drag started during the sort",true);
         }
      }
      updateItemsSortButton();
   });
   _root.addMessageListener("AskStackSplitter",function(args)
   {
      ItemsSortStackSplitActive = true;
      updateItemsSortButton();
   });
   _root.addMessageListener("ToggleStackSplitter",function(args)
   {
      if(args == undefined || args.visible == false)
      {
         ItemsSortStackSplitActive = false;
         updateItemsSortButton();
      }
      else if(args.visible == true)
      {
         ItemsSortStackSplitActive = true;
         updateItemsSortButton();
      }
   });
