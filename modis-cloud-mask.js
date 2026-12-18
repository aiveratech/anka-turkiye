(function(root,factory){
 const api=factory();
 if(typeof module==='object'&&module.exports)module.exports=api;
 root.ANKA_MODIS_CLOUD_MASK=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
 const CONFIDENCE=['confident-cloudy','probably-cloudy','probably-clear','confident-clear'];
 const LAND_WATER=['water','coastal','desert','land'];
 function decodeCloudMaskByte0(value){
  if(!Number.isInteger(value)||value<0||value>255)return {valid:false,reason:'invalid-byte'};
  const determined=(value&1)===1;
  const confidence=(value>>1)&3;
  const day=(value>>3)&1;
  const sunglint=(value>>4)&1;
  const snowIce=(value>>5)&1;
  const landWater=(value>>6)&3;
  return {
   valid:true,determined,
   confidence:determined?CONFIDENCE[confidence]:'not-determined',
   confidenceCode:confidence,
   dayNight:day?'day':'night',
   sunglint:sunglint===0,
   snowIce:snowIce===0,
   landWater:LAND_WATER[landWater],
   rawByte:value,
   note:'Yalnızca Cloud_Mask SDS ilk baytının alanları çözümlenir; tam QA SDS, HDF-EOS okuma veya coğrafi eşleme değildir.'
  };
 }
 function createClearPixelMask(decodedPixels,options={}){
  if(!decodedPixels||typeof decodedPixels.length!=='number'||decodedPixels.length===0)
   return {valid:false,reason:'invalid-decoded-pixels'};
  const accepted=options.acceptedConfidence||['confident-clear'];
  if(!Array.isArray(accepted)||accepted.some(x=>!CONFIDENCE.includes(x)))
   return {valid:false,reason:'invalid-confidence-policy'};
  const mask=new Uint8Array(decodedPixels.length);
  let clearPixels=0,excludedPixels=0,undeterminedPixels=0;
  for(let i=0;i<decodedPixels.length;i++){
   const pixel=decodedPixels[i];
   if(!pixel||pixel.valid!==true){excludedPixels++;continue;}
   if(!pixel.determined){undeterminedPixels++;excludedPixels++;continue;}
   if(pixel.dayNight==='night'&&options.excludeNight===true){excludedPixels++;continue;}
   if(pixel.sunglint&&options.excludeSunglint===true){excludedPixels++;continue;}
   if(pixel.snowIce&&options.excludeSnowIce===true){excludedPixels++;continue;}
   if(accepted.includes(pixel.confidence)){mask[i]=1;clearPixels++;}
   else excludedPixels++;
  }
  return {valid:true,mask,pixelCount:decodedPixels.length,clearPixels,excludedPixels,undeterminedPixels,coverage:clearPixels/decodedPixels.length,policy:{acceptedConfidence:accepted.slice(),excludeNight:options.excludeNight===true,excludeSunglint:options.excludeSunglint===true,excludeSnowIce:options.excludeSnowIce===true}};
 }
 return {decodeCloudMaskByte0,createClearPixelMask};
});
