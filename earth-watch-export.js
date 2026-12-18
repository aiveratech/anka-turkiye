(function(root,factory){
 const api=factory();
 if(typeof module==='object'&&module.exports)module.exports=api;
 root.ANKA_CSV_EXPORT=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
 const columns=['Tarih (UTC)','Büyüklük','Derinlik (km)','İl','İlçe','Konum','Enlem','Boylam','Kaynak','Kayıt Kimliği','Veri Niteliği'];
 const safeText=value=>{const text=String(value??'');return /^[\s\u0000-\u001f]*[=+@-]/.test(text)?"'"+text:text;};
 const quote=value=>'"'+String(value??'').replace(/"/g,'""')+'"';
 function buildCsv(items){
  const rows=(items||[]).map(item=>{const value=item.value||{},coordinates=item.geometry?.coordinates||[];return [item.observed_at||'',value.magnitude??'',value.depth_km??'',safeText(value.province||''),safeText(value.district||''),safeText(value.location||''),coordinates[1]??'',coordinates[0]??'',safeText(item.source_id||'afad-earthquake'),safeText(item.source_record_id||item.observation_id||''),safeText(item.quality||'unverified')];});
  return '\uFEFF'+[columns,...rows].map(row=>row.map(quote).join(';')).join('\r\n');
 }

 const qualityLabels={complete:'Tam',partial:'Kısmi',invalid:'Geçersiz'};
 const qualityFindingLabels={future_observation:'Gelecek zaman damgası',stale_observation:'Eski gözlem',missing_source_record_id:'Kaynak kayıt kimliği eksik',missing_coordinates:'Koordinat eksik',source_quality_not_verified:'Kaynak durumu doğrulanmamış'};
 function buildQualityCsv(items,qualityByRecordId){
  const qualityMap=qualityByRecordId instanceof Map?qualityByRecordId:new Map(Object.entries(qualityByRecordId||{}));
  const qualityColumns=[...columns.slice(0,10),'Kalite Durumu','Kalite Bulguları'];
  const rows=(items||[]).map(item=>{
   const value=item.value||{},coordinates=item.geometry?.coordinates||[],quality=qualityMap.get(String(item.source_record_id||''));
   const findings=Array.isArray(quality?.findings)?quality.findings.map(code=>qualityFindingLabels[code]||code).join(' · '):'';
   return [item.observed_at||'',value.magnitude??'',value.depth_km??'',safeText(value.province||''),safeText(value.district||''),safeText(value.location||''),coordinates[1]??'',coordinates[0]??'',safeText(item.source_id||'afad-earthquake'),safeText(item.source_record_id||item.observation_id||''),qualityLabels[quality?.assessment]||'Değerlendirme dışı',safeText(findings)];
  });
  return '\uFEFF'+[qualityColumns,...rows].map(row=>row.map(quote).join(';')).join('\r\n');
 }
 function filterQualityItems(items,qualityByRecordId,filter='all'){
  const records=Array.isArray(items)?items:[];
  if(!['all','complete','partial','invalid','unassessed'].includes(filter))throw new TypeError('Unknown quality filter');
  if(filter==='all')return records.slice();
  const qualityMap=qualityByRecordId instanceof Map?qualityByRecordId:new Map(Object.entries(qualityByRecordId||{}));
  return records.filter(item=>{
   const quality=qualityMap.get(String(item.source_record_id||''));
   return filter==='unassessed'?!quality:quality?.assessment===filter;
  });
 }
 function assessRecords(items){
  const records=Array.isArray(items)?items:[];
  const total=records.length;
  const validCoordinates=records.filter(item=>{
   const coordinates=item.geometry?.coordinates;
   return item.geometry?.type==='Point'&&Array.isArray(coordinates)&&coordinates.length>=2&&Number.isFinite(Number(coordinates[0]))&&Number.isFinite(Number(coordinates[1]))&&Number(coordinates[0])>=-180&&Number(coordinates[0])<=180&&Number(coordinates[1])>=-90&&Number(coordinates[1])<=90;
  }).length;
  const validTimestamps=records.filter(item=>typeof item.observed_at==='string'&&Number.isFinite(Date.parse(item.observed_at))).length;
  const identifiedRecords=records.filter(item=>Boolean(item.source_record_id||item.observation_id)).length;
  const unverified=records.filter(item=>!item.quality||item.quality==='unverified').length;
  return {total,validCoordinates,missingOrInvalidCoordinates:total-validCoordinates,validTimestamps,missingOrInvalidTimestamps:total-validTimestamps,identifiedRecords,missingRecordIds:total-identifiedRecords,unverified};
 }
 return {buildCsv,buildQualityCsv,filterQualityItems,assessRecords};
});
