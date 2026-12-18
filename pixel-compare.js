(function(root,factory){
 const api=factory();
 if(typeof module==='object'&&module.exports)module.exports=api;
 root.ANKA_PIXEL_COMPARE=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
 function compareRgba(imageA,imageB,options={}){
  const minCoverage=options.minCoverage??0.5;
  const threshold=options.threshold??24;
  if(!imageA||!imageB||!Number.isInteger(imageA.width)||!Number.isInteger(imageA.height)||
     imageA.width<=0||imageA.height<=0||imageA.width!==imageB.width||imageA.height!==imageB.height)
   return {valid:false,reason:'dimension-mismatch'};
  if(!Number.isFinite(minCoverage)||minCoverage<=0||minCoverage>1||
     !Number.isFinite(threshold)||threshold<0||threshold>441)
   return {valid:false,reason:'invalid-options'};
  const expected=imageA.width*imageA.height*4;
  if(!imageA.data||!imageB.data||imageA.data.length!==expected||imageB.data.length!==expected)
   return {valid:false,reason:'invalid-pixel-data'};
  let validPixels=0,changedPixels=0,totalDifference=0;
  for(let i=0;i<expected;i+=4){
   if(imageA.data[i+3]===0||imageB.data[i+3]===0)continue;
   const dr=imageA.data[i]-imageB.data[i];
   const dg=imageA.data[i+1]-imageB.data[i+1];
   const db=imageA.data[i+2]-imageB.data[i+2];
   const difference=Math.sqrt(dr*dr+dg*dg+db*db);
   validPixels++;
   totalDifference+=difference;
   if(difference>=threshold)changedPixels++;
  }
  const totalPixels=imageA.width*imageA.height;
  const coverage=validPixels/totalPixels;
  if(coverage<minCoverage)return {valid:false,reason:'insufficient-valid-coverage',totalPixels,validPixels,coverage};
  return {
   valid:true,width:imageA.width,height:imageA.height,totalPixels,validPixels,
   ignoredPixels:totalPixels-validPixels,coverage,
   changedPixels,changedPercent:validPixels?changedPixels/validPixels*100:0,
   meanRgbDifference:validPixels?totalDifference/validPixels:0,
   threshold
  };
 }
 return {compareRgba};
});
