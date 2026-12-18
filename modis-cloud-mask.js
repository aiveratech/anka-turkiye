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

 function describeCloudMaskByte0(value){
  const decoded=decodeCloudMaskByte0(value);
  if(!decoded.valid)return decoded;
  const confidenceLabels={
   'confident-cloudy':'Yüksek güvenle bulutlu',
   'probably-cloudy':'Muhtemelen bulutlu',
   'probably-clear':'Muhtemelen açık',
   'confident-clear':'Yüksek güvenle açık',
   'not-determined':'Belirlenemedi'
  };
  const landWaterLabels={water:'Su',coastal:'Kıyı',desert:'Çöl',land:'Kara'};
  return {
   ...decoded,
   confidenceLabel:confidenceLabels[decoded.confidence],
   dayNightLabel:decoded.dayNight==='day'?'Gündüz':'Gece',
   sunglintLabel:decoded.sunglint?'Güneş parlaması var':'Güneş parlaması yok',
   snowIceLabel:decoded.snowIce?'Kar/buz arka planı var':'Kar/buz arka planı yok',
   landWaterLabel:landWaterLabels[decoded.landWater],
   determinedLabel:decoded.determined?'Bulut maskesi belirlendi':'Bulut maskesi belirlenemedi'
  };
 }

 function decodeCloudMaskBytes(bytes,options={}){
  if(!bytes||typeof bytes.length!=='number'||bytes.length===0)return {valid:false,reason:'invalid-byte-array'};
  const offset=options.byteOffset??0;
  const stride=options.pixelStride??1;
  if(!Number.isInteger(offset)||offset<0||!Number.isInteger(stride)||stride<1)return {valid:false,reason:'invalid-layout'};
  const count=options.pixelCount??Math.floor((bytes.length-offset)/stride);
  if(!Number.isInteger(count)||count<=0||offset+(count-1)*stride>=bytes.length)return {valid:false,reason:'invalid-layout'};
  const decoded=new Array(count);
  for(let i=0;i<count;i++){
   const value=bytes[offset+i*stride];
   if(!Number.isInteger(value)||value<0||value>255)return {valid:false,reason:'invalid-byte',index:i};
   decoded[i]=decodeCloudMaskByte0(value);
  }
  return {valid:true,pixels:decoded,pixelCount:count,byteOffset:offset,pixelStride:stride};
 }
 function validateSwathAlignment(maskMetadata,imageMetadata){
  if(!maskMetadata||!imageMetadata)return {valid:false,reason:'missing-metadata'};
  if(!maskMetadata.date||maskMetadata.date!==imageMetadata.date)return {valid:false,reason:'date-mismatch'};
  if(!maskMetadata.crs||maskMetadata.crs!==imageMetadata.crs)return {valid:false,reason:'crs-mismatch'};
  const validGrid=m=>Number.isInteger(m.width)&&m.width>0&&Number.isInteger(m.height)&&m.height>0&&Array.isArray(m.bbox)&&m.bbox.length===4&&m.bbox.every(Number.isFinite)&&m.bbox[0]<m.bbox[2]&&m.bbox[1]<m.bbox[3]&&Number.isFinite(m.resolutionX)&&m.resolutionX>0&&Number.isFinite(m.resolutionY)&&m.resolutionY>0;
  if(!validGrid(maskMetadata)||!validGrid(imageMetadata))return {valid:false,reason:'invalid-grid-metadata'};
  if(maskMetadata.width!==imageMetadata.width||maskMetadata.height!==imageMetadata.height)return {valid:false,reason:'dimension-mismatch'};
  if(maskMetadata.bbox.some((v,i)=>Math.abs(v-imageMetadata.bbox[i])>1e-9))return {valid:false,reason:'extent-mismatch'};
  if(Math.abs(maskMetadata.resolutionX-imageMetadata.resolutionX)>1e-9||Math.abs(maskMetadata.resolutionY-imageMetadata.resolutionY)>1e-9)return {valid:false,reason:'resolution-mismatch'};
  return {valid:true,date:maskMetadata.date,crs:maskMetadata.crs,width:maskMetadata.width,height:maskMetadata.height,bbox:maskMetadata.bbox.slice()};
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
 return {decodeCloudMaskByte0,describeCloudMaskByte0,decodeCloudMaskBytes,validateSwathAlignment,createClearPixelMask};
});
