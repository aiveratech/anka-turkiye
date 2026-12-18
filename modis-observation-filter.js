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
   if(options.determinedOnly===true&&!decoded.determined)return false;
   if(options.granuleId&&options.granuleId!=='all'&&String(properties.granule_id||properties.source_file||'unknown-granule')!==options.granuleId)return false;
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

 function summarizeGranules(features){
  if(!Array.isArray(features))return {valid:false,granules:[]};
  const groups=new Map();
  for(const feature of features){
   const p=feature?.properties||{};
   const id=String(p.granule_id||p.source_file||'unknown-granule');
   if(!groups.has(id))groups.set(id,{granule_id:id,acquisition_date:p.acquisition_date||null,acquisition_time_utc:p.acquisition_time_utc||null,source_file:p.source_file||null,feature_count:0});
   groups.get(id).feature_count++;
  }
  const granules=[...groups.values()].sort((a,b)=>{
   const at=a.acquisition_date&&a.acquisition_time_utc?Date.parse(a.acquisition_date+'T'+a.acquisition_time_utc+':00Z'):Infinity;
   const bt=b.acquisition_date&&b.acquisition_time_utc?Date.parse(b.acquisition_date+'T'+b.acquisition_time_utc+':00Z'):Infinity;
   return at-bt||a.granule_id.localeCompare(b.granule_id);
  });
  return {valid:true,total:features.length,granules};
 }
 function compareGranules(features,firstGranuleId,secondGranuleId,decoder,bounds={}){
  if(!Array.isArray(features)||typeof decoder!=='function'||!firstGranuleId||!secondGranuleId||firstGranuleId===secondGranuleId)return {valid:false,reason:'invalid-comparison'};
  const limits={minLatitude:bounds.minLatitude==null||bounds.minLatitude===''?null:Number(bounds.minLatitude),maxLatitude:bounds.maxLatitude==null||bounds.maxLatitude===''?null:Number(bounds.maxLatitude),minLongitude:bounds.minLongitude==null||bounds.minLongitude===''?null:Number(bounds.minLongitude),maxLongitude:bounds.maxLongitude==null||bounds.maxLongitude===''?null:Number(bounds.maxLongitude)};
  for(const [key,value] of Object.entries(limits))if(value!==null&&(!Number.isFinite(value)||(key.toLowerCase().includes('latitude')?(value< -90||value>90):(value< -180||value>180))))return {valid:false,reason:'invalid-bounds'};
  if(limits.minLatitude!==null&&limits.maxLatitude!==null&&limits.minLatitude>limits.maxLatitude)return {valid:false,reason:'invalid-bounds'};
  if(limits.minLongitude!==null&&limits.maxLongitude!==null&&limits.minLongitude>limits.maxLongitude)return {valid:false,reason:'invalid-bounds'};
  const inBounds=feature=>{
   const coords=feature?.geometry?.coordinates;
   if(!Array.isArray(coords)||!Number.isFinite(Number(coords[0]))||!Number.isFinite(Number(coords[1])))return false;
   const lon=Number(coords[0]),lat=Number(coords[1]);
   return (limits.minLatitude===null||lat>=limits.minLatitude)&&(limits.maxLatitude===null||lat<=limits.maxLatitude)&&(limits.minLongitude===null||lon>=limits.minLongitude)&&(limits.maxLongitude===null||lon<=limits.maxLongitude);
  };
  const summarize=id=>{
   const selected=features.filter(feature=>String(feature?.properties?.granule_id||feature?.properties?.source_file||'unknown-granule')===String(id)&&inBounds(feature));
   if(!selected.length)return null;
   let determined=0,clear=0,cloudy=0,undetermined=0,invalid=0;
   for(const feature of selected){
    const decoded=decoder(Number(feature?.properties?.cloud_mask_byte0));
    if(!decoded?.valid){invalid++;continue}
    if(!decoded.determined){undetermined++;continue}
    determined++;
    if(decoded.confidence==='probably-clear'||decoded.confidence==='confident-clear')clear++;
    if(decoded.confidence==='probably-cloudy'||decoded.confidence==='confident-cloudy')cloudy++;
   }
   return {granule_id:String(id),total:selected.length,determined,undetermined,invalid,clear,cloudy,clear_percent:determined?clear/determined*100:null,cloudy_percent:determined?cloudy/determined*100:null};
  };
  const first=summarize(firstGranuleId),second=summarize(secondGranuleId);
  if(!first||!second)return {valid:false,reason:'granule-not-found'};
  return {valid:true,first,second,bounds:limits,delta:{total:second.total-first.total,determined:second.determined-first.determined,clear_percent:first.clear_percent===null||second.clear_percent===null?null:second.clear_percent-first.clear_percent,cloudy_percent:first.cloudy_percent===null||second.cloudy_percent===null?null:second.cloudy_percent-first.cloudy_percent},method:'same geographic bounds; per-granule aggregate; not pixel-aligned change detection'};
 }
 function summarizeFeatures(features,decoder){
  if(!Array.isArray(features)||typeof decoder!=='function')return {valid:false,reason:'invalid-input'};
  const summary={valid:true,total:features.length,determined:0,undetermined:0,confidence:{'confident-cloudy':0,'probably-cloudy':0,'probably-clear':0,'confident-clear':0},dayNight:{day:0,night:0},surface:{water:0,coastal:0,desert:0,land:0},bounds:null};
  let minLon=Infinity,maxLon=-Infinity,minLat=Infinity,maxLat=-Infinity;
  for(const feature of features){
   const decoded=decoder(Number(feature?.properties?.cloud_mask_byte0));
   const coords=feature?.geometry?.coordinates;
   if(!decoded?.valid||!Array.isArray(coords)||!Number.isFinite(Number(coords[0]))||!Number.isFinite(Number(coords[1])))continue;
   if(decoded.determined){summary.determined++;if(summary.confidence[decoded.confidence]!==undefined)summary.confidence[decoded.confidence]++}
   else summary.undetermined++;
   summary.dayNight[decoded.dayNight]++;
   summary.surface[decoded.landWater]++;
   minLon=Math.min(minLon,Number(coords[0]));maxLon=Math.max(maxLon,Number(coords[0]));
   minLat=Math.min(minLat,Number(coords[1]));maxLat=Math.max(maxLat,Number(coords[1]));
  }
  summary.validPoints=summary.determined+summary.undetermined;
  summary.bounds=summary.validPoints?{minLongitude:minLon,maxLongitude:maxLon,minLatitude:minLat,maxLatitude:maxLat}:null;
  return summary;
 }
 function exportCsv(features,decoder){
  if(!Array.isArray(features)||typeof decoder!=='function')throw new TypeError('Invalid MODIS export input');
  const columns=['longitude','latitude','cloud_mask_byte0','determined','confidence','day_night','sunglint','snow_ice','land_water','swath_row','swath_column','granule_id','acquisition_date','acquisition_time_utc','source_file'];
  const quote=value=>'"'+String(value??'').replace(/"/g,'""')+'"';
  const rows=[columns.join(',')];
  for(const feature of features){
   const coords=feature?.geometry?.coordinates||[],p=feature?.properties||{},decoded=decoder(Number(p.cloud_mask_byte0));
   if(!decoded?.valid)continue;
   rows.push([coords[0],coords[1],decoded.rawByte,decoded.determined,decoded.confidence,decoded.dayNight,decoded.sunglint,decoded.snowIce,decoded.landWater,p.swath_row,p.swath_column,p.granule_id,p.acquisition_date,p.acquisition_time_utc,p.source_file].map(quote).join(','));
  }
  return '\uFEFF'+rows.join('\r\n');
 }
 function exportGeoJson(features,metadata={}){
  if(!Array.isArray(features))throw new TypeError('Invalid MODIS feature list');
  return {type:'FeatureCollection',name:'ANKA_MODIS_filtered_observations',metadata:{...metadata,exported_at:new Date().toISOString(),feature_count:features.length,geometry_semantics:'native-5km-swath-sample-points',reprojected:false,gibs_aligned:false},features};
 }
 return {filterFeatures,summarizeFeatures,summarizeGranules,compareGranules,exportCsv,exportGeoJson};
});
