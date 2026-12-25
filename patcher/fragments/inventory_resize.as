      if(this.buttonSort != undefined)
      {
         this.buttonSort._x = this.buttonClose._x;
         this.buttonSort._y = this.buttonClose._y + 28;
      }
      this.dispatchEvent({type:"Resize"});
