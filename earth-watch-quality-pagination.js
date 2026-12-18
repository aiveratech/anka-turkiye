(function(root,factory){
 const api=factory();
 if(typeof module==='object'&&module.exports)module.exports=api;
 root.ANKA_QUALITY_PAGINATION=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
 function integer(value,fallback){
  if(value===null||value===undefined||value==='')return fallback;
  const number=Number(value);
  return Number.isSafeInteger(number)&&number>=0?number:fallback;
 }
 function buildQuery({offset=0,pageSize=100,period='all',now=Date.now()}={}){
  const safeOffset=integer(offset,0),safePageSize=integer(pageSize,100);
  if(safePageSize<1)throw new RangeError('pageSize must be a positive integer');
  const params=new URLSearchParams({
   source_id:'afad-earthquake',
   measurement_type:'earthquake',
   limit:String(safePageSize),
   offset:String(safeOffset),
   max_age_seconds:'86400',
   future_tolerance_seconds:'300'
  });
  if(period!=='all'){
   const hours=Number(period);
   if(!Number.isFinite(hours)||hours<=0)throw new RangeError('period must be all or a positive number of hours');
   params.set('observed_from',new Date(now-hours*3600000).toISOString());
  }
  return params;
 }
 function normalizePage(payload,requestedOffset=0,pageSize=100){
  const data=payload&&typeof payload==='object'?payload:{};
  const offset=integer(data.offset,integer(requestedOffset,0));
  const reports=Array.isArray(data.reports)?data.reports:[];
  const total=integer(data.total,0);
  const hasMore=Boolean(data.has_more);
  const candidate=integer(data.next_offset,null);
  const safePageSize=integer(pageSize,100);
  if(safePageSize<1)throw new RangeError('pageSize must be a positive integer');
  const nextOffset=hasMore&&candidate!==null&&candidate>offset?candidate:null;
  const qualityEntries=reports.filter(report=>report?.observation?.source_record_id).map(report=>[
   String(report.observation.source_record_id),
   {assessment:report.assessment,findings:(report.findings||[]).map(item=>item.code)}
  ]);
  return {
   offset,
   total,
   reports,
   items:reports.map(report=>report?.observation).filter(Boolean),
   qualityEntries,
   hasMore,
   nextOffset,
   pageNumber:Math.floor(offset/safePageSize)+1
  };
 }
 return {buildQuery,normalizePage};
});
