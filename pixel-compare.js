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
  const maskA=options.maskA,maskB=options.maskB;
  const pixelCount=imageA.width*imageA.height;
  if((maskA&&maskA.length!==pixelCount)||(maskB&&maskB.length!==pixelCount))return {valid:false,reason:'invalid-mask-data'};
  let validPixels=0,changedPixels=0,totalDifference=0,maskedPixels=0,transparentPixels=0;
  for(let i=0,pixel=0;i<expected;i+=4,pixel++){
   if(imageA.data[i+3]===0||imageB.data[i+3]===0){transparentPixels++;continue;}
   if((maskA&&maskA[pixel]===0)||(maskB&&maskB[pixel]===0)){maskedPixels++;continue;}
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
   ignoredPixels:totalPixels-validPixels,maskedPixels,transparentPixels,coverage,
   changedPixels,changedPercent:validPixels?changedPixels/validPixels*100:0,
   meanRgbDifference:validPixels?totalDifference/validPixels:0,
   threshold
  };
 }

 function validateRasterPair(metaA,metaB){
  if(!metaA||!metaB)return {valid:false,reason:'missing-metadata'};
  const validDate=value=>typeof value==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(value)&&Number.isFinite(Date.parse(value+'T00:00:00Z'))&&new Date(Date.parse(value+'T00:00:00Z')).toISOString().slice(0,10)===value;
  if(!validDate(metaA.date)||!validDate(metaB.date)||metaA.date===metaB.date)return {valid:false,reason:'invalid-or-identical-dates'};
  if(!metaA.crs||metaA.crs!==metaB.crs)return {valid:false,reason:'crs-mismatch'};
  if(!Number.isInteger(metaA.width)||!Number.isInteger(metaA.height)||metaA.width<=0||metaA.height<=0||
     metaA.width!==metaB.width||metaA.height!==metaB.height)return {valid:false,reason:'dimension-mismatch'};
  const bboxValid=b=>Array.isArray(b)&&b.length===4&&b.every(Number.isFinite)&&b[0]<b[2]&&b[1]<b[3];
  if(!bboxValid(metaA.bbox)||!bboxValid(metaB.bbox))return {valid:false,reason:'invalid-extent'};
  const tolerance=Number.isFinite(metaA.extentTolerance)&&metaA.extentTolerance>=0?metaA.extentTolerance:0;
  if(metaA.bbox.some((v,i)=>Math.abs(v-metaB.bbox[i])>tolerance))return {valid:false,reason:'extent-mismatch'};
  const resolutionValid=m=>Number.isFinite(m.resolutionX)&&m.resolutionX>0&&Number.isFinite(m.resolutionY)&&m.resolutionY>0;
  if(!resolutionValid(metaA)||!resolutionValid(metaB)||
     Math.abs(metaA.resolutionX-metaB.resolutionX)>1e-9||
     Math.abs(metaA.resolutionY-metaB.resolutionY)>1e-9)return {valid:false,reason:'resolution-mismatch'};
  return {valid:true,dateA:metaA.date,dateB:metaB.date,crs:metaA.crs,width:metaA.width,height:metaA.height,bbox:metaA.bbox.slice(),resolutionX:metaA.resolutionX,resolutionY:metaA.resolutionY};
 }
 function combineQualityMasks(maskA,maskB,pixelCount){
  if(!Number.isInteger(pixelCount)||pixelCount<=0)return {valid:false,reason:'invalid-pixel-count'};
  if((maskA&&maskA.length!==pixelCount)||(maskB&&maskB.length!==pixelCount))return {valid:false,reason:'invalid-mask-data'};
  if(!maskA&&!maskB)return {valid:false,reason:'missing-quality-mask'};
  const combined=new Uint8Array(pixelCount);
  let excludedPixels=0;
  for(let i=0;i<pixelCount;i++){
   const valid=(!maskA||maskA[i]!==0)&&(!maskB||maskB[i]!==0);
   combined[i]=valid?1:0;
   if(!valid)excludedPixels++;
  }
  return {valid:true,mask:combined,pixelCount,excludedPixels,coverage:(pixelCount-excludedPixels)/pixelCount};
 }
 function createQualityMaskDescriptor(source,kind,metadata={}){
  const allowedKinds=['no-data','cloud-shadow','external-quality'];
  if(!allowedKinds.includes(kind))return {valid:false,reason:'unsupported-mask-kind'};
  if(typeof source!=='string'||!source.trim())return {valid:false,reason:'missing-mask-source'};
  if(kind==='no-data'&&metadata.claimsCloudDetection===true)return {valid:false,reason:'no-data-is-not-cloud-mask'};
  return {valid:true,source:source.trim(),kind,claimsCloudDetection:kind==='cloud-shadow',date:metadata.date||null,crs:metadata.crs||null,description:kind==='no-data'?'Eksik/verisiz pikselleri dışlar; bulut tespiti yapmaz.':kind==='cloud-shadow'?'Haricî bulut/gölge kalite ürününden türetilmiş maske.':'Haricî kalite kaynağından türetilmiş maske.'};
 }
 function compareRasterPair(rasterA,rasterB,options={}){
  const metadata=validateRasterPair(rasterA?.metadata,rasterB?.metadata);
  if(!metadata.valid)return metadata;
  const pixels=compareRgba(rasterA.image,rasterB.image,options);
  return pixels.valid?{...metadata,...pixels}:{...pixels,metadata};
 }
 return {compareRgba,validateRasterPair,compareRasterPair,combineQualityMasks,createQualityMaskDescriptor};
});
