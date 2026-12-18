(function(root,factory){
 const api=factory();
 if(typeof module==='object'&&module.exports)module.exports=api;
 root.ANKA_MODIS_FILTER=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
 function filterFeatures(features,options={},decoder){
  if(!Array.isArray(features)||typeof decoder!=='function')return {valid:false,reason:'invalid-input',features:[],total:0,matched:0};
  const numeric={minLatitude:options.minLatitude,maxLatitude:options.maxLatitude,minLongitude:options.minLongitude,maxLongitude:options.maxLongitude};
  for(const [key,value] of Object.entries(numeric))if(value!==null&&value!==undefined&&value!==''&&!Number.isFinite(Number(value)))return {valid:false,reason:'invalid-bound',field:key,features:[],total:features.length,matched:0};
  const bounds=Object.fromEntries(Object.entries(numeric).map(([key,value])=>[key,value===null||value===undefined||value===''?null:Number(value)]));
  if(bounds.minLatitude!==null&&bounds.maxLatitude!==null&&bounds.minLatitude>bounds.maxLatitude)return {valid:false,reason:'latitude-order',features:[],total:features.length,matched:0};
  if(bounds.minLongitude!==null&&bounds.maxLongitude!==null&&bounds.minLongitude>bounds.maxLongitude)return {valid:false,reason:'longitude-order',features:[],total:features.length,matched:0};
  const matched=features.filter(feature=>{
   const coords=feature?.geometry?.coordinates,properties=feature?.properties||{};
   const decoded=decoder(Number(properties.cloud_mask_byte0));
   if(!decoded?.valid)return false;
   if(options.confidence&&options.confidence!=='all'&&decoded.confidence!==options.confidence)return false;
   if(options.dayNight&&options.dayNight!=='all'&&decoded.dayNight!==options.dayNight)return false;
   if(options.surface&&options.surface!=='all'&&decoded.landWater!==options.surface)return false;
   if(bounds.minLongitude!==null&&Number(coords?.[0])<bounds.minLongitude)return false;
   if(bounds.maxLongitude!==null&&Number(coords?.[0])>bounds.maxLongitude)return false;
   if(bounds.minLatitude!==null&&Number(coords?.[1])<bounds.minLatitude)return false;
   if(bounds.maxLatitude!==null&&Number(coords?.[1])>bounds.maxLatitude)return false;
   return true;
  });
  return {valid:true,features:matched,total:features.length,matched:matched.length,excluded:features.length-matched.length,bounds};
 }
 return {filterFeatures};
});
