(function(root,factory){
 const api=factory();
 if(typeof module==='object'&&module.exports)module.exports=api;
 root.ANKA_CSV_EXPORT=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
 const columns=['Tarih (UTC)','Büyüklük','Derinlik (km)','İl','İlçe','Konum','Enlem','Boylam','Kaynak','Kayıt Kimliği','Veri Niteliği'];
 const safeText=value=>{const text=String(value??'');return /^[\\s\\u0000-\\u001f]*[=+@-]/.test(text)?"'"+text:text;};
 const quote=value=>'"'+String(value??'').replace(/"/g,'""')+'"';
 function buildCsv(items){
  const rows=(items||[]).map(item=>{const value=item.value||{},coordinates=item.geometry?.coordinates||[];return [item.observed_at||'',value.magnitude??'',value.depth_km??'',safeText(value.province||''),safeText(value.district||''),safeText(value.location||''),coordinates[1]??'',coordinates[0]??'',safeText(item.source_id||'afad-earthquake'),safeText(item.source_record_id||item.observation_id||''),safeText(item.quality||'unverified')];});
  return '\\uFEFF'+[columns,...rows].map(row=>row.map(quote).join(';')).join('\\r\\n');
 }
 return {buildCsv};
});
