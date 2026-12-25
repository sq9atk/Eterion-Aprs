
//opTooltip jQuery Plugin ver. 1.5
//03.06.2015

//author: Pawel Ostolski/SQ9ATK
//ostol@tlen.pl or other in future :-)

//EXAMPLE 1:

/*jQuery('*[title]').opTooltip({
  'css':{
    'color':'black',
    'background-color':'white'
  },
  'text':function(element){   //required
    return jQuery(element).attr('title')
  }
});*/


// EXAMPLE 2

/*
$(r).opTooltip({
  'operate':function(element, callback){

      callback(element, 'Pobieranie danych...' );

      window.clearTimeout(timeout);

      timeout = window.setTimeout(function(){
        callback(element, 'to sÄ dane' );
      }, 200);

   }


});// end tooltip*/



jQuery.fn.opTooltip = function(options) {

  var defaults = {};

  defaults.css = {

    'background-color':'#ffffff',
    'border':'1px solid #888888',
    'display':'none',
    'position':'absolute',
    'padding':'3px 5px 3px 5px',
    'z-index':'1000',
    //css 3
    'opacity': '0.8',
    '-moz-box-shadow':'2px 2px 3px #666',
    '-webkit-box-shadow':'2px 2px 3px #666',
    'box-shadow':'2px 2px 3px #666',
    '-moz-border-radius':'4px',
    '-webkit-border-radius':'4px',
    'border-radius':'4px',
    'cursor':'pointer',
    'max-width':'280px',
    'text-align':'left'
  };

  var opt = jQuery.fn.opTooltip;

  if(typeof opt.tooltip == 'undefined'){
    opt.tooltip = new jQuery('<div id="opTooltip" >');
    jQuery('body').append(opt.tooltip);
  }





  jQuery(this).bind('click', function(){
    opt.tooltip.hide();
  });



  jQuery(this)
  .hover(
    function() {
      opt.on(this, options);
    },
    function() {
      opt.off(this, options);
    }
  )
  .mousemove( function(e) {
    // jak sie tutaj przyblokuje to chmurka bĂÂdzie statyczna
    opt.move(e);
  });//end opt.target


  opt.show = function(self, content){
    if(jQuery(self).is(':hover')){ //  co by nie pokazywaĹo chmurki gdy juĹź zjade z elementu
      if(content && content.length > 0 ){
        opt.tooltip
        .html( content )
        .show();
      }
    }
  }


  opt.on = function(self,options){

    // zabezpieczenie gdy czasem do jednego elementu zapnie sie dwa razy
    if( jQuery('#opTooltip').html().length > 0) return false;

    opt.tooltip.css(defaults.css);

    if(options.css){
      opt.tooltip.css(options.css);
    }

    if(typeof options.operate == 'function'){
      options.operate(self, opt.show);
    }else{
      opt.show(self, options.text(self));
    }

    if( jQuery(self).attr('title') ){
      jQuery(self)
      .data('title', jQuery(self).attr('title')) //czyÄšÂcimy title zeby sie chmurka systemowa nie pokazywaÄšÂa
      .attr('title', '');
    }
  }




  opt.off = function(self,options){
    if( jQuery('#opTooltip').html() == '' ){
      return;
    }

    if( jQuery(self).data('title') ){
      jQuery(self)
      .attr('title', jQuery(self).data('title'))// przywracamy atrybut title zeby byÄšÂo na czym pracowac przy nastĂÂpnym najechaniu myszkĂÂ :-)
      .data('title','');
    }

    opt.tooltip
    .html('')
    .hide();
  }







  opt.move = function(event) {
    var viewport = opt.viewPort();
    //var left = event.clientX + document.body.scrollLeft + jQuery(document).scrollLeft();
    var left = event.clientX +  jQuery(document).scrollLeft();

    if(opt.tooltip.width() + event.clientX + 51> viewport.width  ) {
      left = left - opt.tooltip.width() - 20 + "px";
    } else {
      left = left + 13 + "px";
    }

    //var top  = event.clientY + document.body.scrollTop + jQuery(document).scrollTop();
    var top  = event.clientY +  jQuery(document).scrollTop();

    if(opt.tooltip.height() + event.clientY + 40> viewport.height) {
      top = top - opt.tooltip.height() - 15 + "px";
    } else {
      top = top + 25 + "px";
    }

    opt.tooltip.css({
      'left': left,
      'top':  top
    });
  };

  opt.viewPort = function() {
    //fuckja zwraca rozmiary obszaru roboczego przeglĂÂdarki
    var width;
    var height;

    if (typeof window.innerWidth !== 'undefined'){
      // the more standards compliant browsers (mozilla/netscape/opera/IE7) use window.innerWidth and window.innerHeight
      width = window.innerWidth;
      height = window.innerHeight;
    }else if (typeof document.documentElement !== 'undefined' && typeof document.documentElement.clientWidth !== 'undefined' && document.documentElement.clientWidth !== 0){
      // IE6 in standards compliant mode (i.e. with a valid doctype as the first line in the document)
      width = document.documentElement.clientWidth;
      height = document.documentElement.clientHeight;
    }else{
      // older versions of IE
      width = document.getElementsByTagName('body')[0].clientWidth;
      height = document.getElementsByTagName('body')[0].clientHeight;
    }

    var viewport = {
      'width': width,
      'height': height
    };
    return viewport;
  };
};