const API=(window.ANKA_API_BASE_URL||'').replace(/\/$/,'');const $=id=>document.getElementById(id);let allItems=[];let currentItems=[];let viewer=null;let layer=null;let densityLayer=[];let densityRequestToken=0;let densityEnabled=false;let densityCacheKey=null;let mapClickHandler=null;let mapRenderToken=0;let timelineRequestToken=0;let provinceBoundaryLayer=null;let provinceBoundaryPromise=null;let provinceChoroplethEnabled=true;let provinceRenderToken=0;let modisGeoJsonLayer=null;let modisGeoJsonFeatures=[];let modisFilteredFeatures=[];let fusionEntities=[];let fusionRequestToken=0;let fusionEnabled=true;let qualityByRecordId=new Map();let qualityPageItems=[];let qualityPageOffset=0;let qualityPageSize=100;let qualityHasMore=false;let qualityNextOffset=null;let qualityRequestToken=0;let qualityMapFilter='all';
const esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const dateOf=v=>new Date(v);const fmt=v=>{const d=dateOf(v);return Number.isNaN(d.getTime())?'Tarih yok':new Intl.DateTimeFormat('tr-TR',{dateStyle:'short',timeStyle:'short',timeZone:'Europe/Istanbul'}).format(d)};
function renderArchiveCoverage(payload){const data=payload?.data||{};$('archiveCount').textContent=Number.isFinite(Number(data.record_count))?Number(data.record_count).toLocaleString('tr-TR'):'—';$('archiveProvinces').textContent=Number.isFinite(Number(data.province_count))?Number(data.province_count).toLocaleString('tr-TR'):'—';const oldest=data.oldest_observed_at?fmt(data.oldest_observed_at):'En eski kayıt yok';const newest=data.newest_observed_at?fmt(data.newest_observed_at):'En yeni kayıt yok';$('archiveRange').textContent=oldest+' – '+newest;$('archiveNotice').textContent=payload?.notice||'Arşiv kapsamı bilgisi mevcut değil.'}
async function loadArchiveCoverage(){try{const response=await fetch(API+'/sources/afad/earthquakes/coverage',{headers:{Accept:'application/json'}});if(!response.ok)throw Error('coverage HTTP '+response.status);renderArchiveCoverage(await response.json())}catch(error){console.warn('ANKA archive coverage unavailable',error);$('archiveRange').textContent='Arşiv kapsamı alınamadı';$('archiveNotice').textContent='Arşiv kapsamı servisine erişilemedi. Son gözlemler ayrı olarak incelenebilir.'}}
function initMap(){try{if(!window.Cesium)throw Error('Cesium missing');viewer=new Cesium.Viewer('cesiumContainer',{animation:false,timeline:false,baseLayerPicker:false,geocoder:false,homeButton:false,sceneModePicker:false,navigationHelpButton:false,fullscreenButton:false,infoBox:false,selectionIndicator:false,shouldAnimate:false,imageryProvider:new Cesium.UrlTemplateImageryProvider({url:'https://tile.openstreetmap.org/{z}/{x}/{y}.png',credit:'© OpenStreetMap contributors'}),terrainProvider:new Cesium.EllipsoidTerrainProvider()});viewer.scene.mode=Cesium.SceneMode.SCENE2D;viewer.scene.screenSpaceCameraController.enableRotate=false;viewer.scene.screenSpaceCameraController.enableTilt=false;viewer.camera.setView({destination:Cesium.Rectangle.fromDegrees(25.5,35.5,45.2,42.5)});mapClickHandler=new Cesium.ScreenSpaceEventHandler(viewer.scene.canvas);mapClickHandler.setInputAction(click=>{const picked=viewer.scene.pick(click.position);const province=picked?.id?.properties?.il_adi?.getValue();if(province){$('province').value=province;render();return}const modisValue=picked?.id?.properties?.cloud_mask_byte0?.getValue();if(modisValue!==undefined){const row=picked.id.properties.swath_row?.getValue();const column=picked.id.properties.swath_column?.getValue();const decoded=window.ANKA_MODIS_CLOUD_MASK?.describeCloudMaskByte0(Number(modisValue));if(!decoded?.valid){$('detail').innerHTML='<b>MODIS Terra · MOD35_L2</b><p>Cloud_Mask byte 0: '+esc(modisValue)+'</p><p>Bayt değeri çözümlenemedi.</p>';return}$('detail').innerHTML='<b>MODIS Terra · MOD35_L2</b><p>Ham Cloud_Mask byte 0: '+esc(modisValue)+'</p><p><b>'+esc(decoded.determinedLabel)+'</b></p><p>Bulut güveni: '+esc(decoded.confidenceLabel)+'</p><p>Zaman: '+esc(decoded.dayNightLabel)+' · Zemin: '+esc(decoded.landWaterLabel)+'</p><p>'+esc(decoded.sunglintLabel)+' · '+esc(decoded.snowIceLabel)+'</p><p>Swath satırı: '+esc(row)+' · sütunu: '+esc(column)+'</p><p>5 km yerel swath örneği. Bunlar ham MODIS bayraklarıdır; bağımsız doğrulama, afet/hasar tespiti veya GIBS piksel hizalaması değildir.</p>';return}const fusionIndex=picked?.id?.properties?.fusionObservationIndex?.getValue();if(fusionIndex!==undefined){showFusionDetail(lastFusionObservations[fusionIndex]);return}const id=picked?.id?.properties?.recordId?.getValue();if(id){const match=currentItems.find(x=>String(x.source_record_id||'')===String(id));showDetail(match)}},Cesium.ScreenSpaceEventType.LEFT_CLICK);renderProvinceChoropleth(currentItems)}catch(e){console.error(e);$('mapError').hidden=false}}
function filtered(){const now=Date.now(),period=$('period').value,min=Number($('minMag').value||0),max=$('maxMag').value===''?Infinity:Number($('maxMag').value),mind=$('minDepth').value===''?-Infinity:Number($('minDepth').value),maxd=$('maxDepth').value===''?Infinity:Number($('maxDepth').value),place=$('province').value.trim().toLocaleLowerCase('tr-TR');const cutoff=period==='all'?-Infinity:now-Number(period)*3600000;return allItems.filter(x=>{const v=x.value||{},m=Number(v.magnitude),d=Number(v.depth_km),t=dateOf(x.observed_at).getTime(),p=[v.location,v.province,v.district].filter(Boolean).join(' ').toLocaleLowerCase('tr-TR');return Number.isFinite(m)&&m>=min&&m<=max&&t>=cutoff&&(v.depth_km==null||(d>=mind&&d<=maxd))&&(!place||p.includes(place));}).sort((a,b)=>dateOf(b.observed_at)-dateOf(a.observed_at))}
function renderProvinceComparison(items){
 const groups=new Map();
 items.forEach(item=>{
  const value=item.value||{},name=String(value.province||'').split(',')[0].trim();
  if(!name)return;
  const key=normalizeProvince(name);
  if(!groups.has(key))groups.set(key,{name,count:0,magnitudes:[],depths:[]});
  const row=groups.get(key);row.count++;
  const magnitude=Number(value.magnitude),depth=Number(value.depth_km);
  if(Number.isFinite(magnitude))row.magnitudes.push(magnitude);
  if(value.depth_km!=null&&Number.isFinite(depth))row.depths.push(depth);
 });
 const rows=[...groups.values()].sort((a,b)=>b.count-a.count||a.name.localeCompare(b.name,'tr')).slice(0,5);
 const peak=Math.max(1,...rows.map(row=>row.count));
 $('provinceComparison').innerHTML=rows.length?'<div class="province-compare-head"><span>İL</span><span>KAYIT</span><span>EN YÜKSEK</span><span>ORT. DERİNLİK</span></div>'+rows.map(row=>'<div class="province-compare-row"><b>'+esc(row.name)+'</b><span><i style="width:'+(row.count/peak*100)+'%"></i><strong>'+row.count.toLocaleString('tr-TR')+'</strong></span><span>'+(row.magnitudes.length?Math.max(...row.magnitudes).toFixed(1):'—')+'</span><span>'+(row.depths.length?(row.depths.reduce((sum,n)=>sum+n,0)/row.depths.length).toFixed(1)+' km':'—')+'</span></div>').join(''):'<small>Seçili filtrelerde karşılaştırılacak il kaydı yok.</small>';
}
let provinceTrendRequestToken=0;
async function renderProvinceTrend(items){
 const token=++provinceTrendRequestToken;
 const grouped=new Map();
 items.forEach(item=>{
  const name=String(item.value?.province||'').split(',')[0].trim();
  if(!name)return;
  const key=normalizeProvince(name);
  if(!grouped.has(key))grouped.set(key,{name,count:0});
  grouped.get(key).count++;
 });
 const selected=[...grouped.values()].sort((a,b)=>b.count-a.count||a.name.localeCompare(b.name,'tr')).slice(0,5);
 const panel=$('provinceTrend');
 if(!selected.length){panel.innerHTML='<small>Günlük karşılaştırma için kayıt bulunamadı.</small>';return}
 panel.innerHTML='<small>Günlük il serileri yükleniyor…</small>';
 const params=new URLSearchParams({provinces:selected.map(row=>row.name).join(',')});
 const locationQuery=$('province').value.trim();
 if(locationQuery)params.set('location_query',locationQuery);
 const period=$('period').value;
 if(period!=='all')params.set('observed_from',new Date(Date.now()-Number(period)*3600000).toISOString());
 for(const [id,param] of [['minMag','min_magnitude'],['maxMag','max_magnitude'],['minDepth','min_depth_km'],['maxDepth','max_depth_km']]){const value=$(id).value;if(value!=='')params.set(param,value)}
 try{
  const response=await fetch(API+'/analytics/earthquakes/province-comparison/timeline?'+params.toString(),{headers:{Accept:'application/json'}});
  if(!response.ok)throw Error('province comparison timeline HTTP '+response.status);
  const payload=await response.json();
  if(token!==provinceTrendRequestToken)return;
  const series=new Map(selected.map(row=>[normalizeProvince(row.name),[]]));
  (payload.data||[]).forEach(row=>{const key=normalizeProvince(row.province);if(series.has(key))series.get(key).push(row)});
  const max=Math.max(1,...[...series.values()].flat().map(row=>Number(row.event_count)||0));
  panel.innerHTML=selected.map(province=>{
   const rows=series.get(normalizeProvince(province.name))||[];
   const bars=rows.length?rows.map(row=>'<span title="'+esc(row.date)+': '+Number(row.event_count)+' kayıt"><i style="height:'+Math.max(4,Number(row.event_count)/max*100)+'%"></i><small>'+esc(row.date.slice(5))+'</small></span>').join(''):'<small>Seçili dönemde günlük kayıt yok.</small>';
   return '<section class="province-trend-row"><b>'+esc(province.name)+'</b><div>'+bars+'</div></section>';
  }).join('')+'<small class="muted">'+esc(payload.notice||'')+'</small>';
 }catch(error){
  if(token!==provinceTrendRequestToken)return;
  panel.innerHTML='<small>Günlük il karşılaştırması şu anda alınamadı.</small>';
  console.warn('Province comparison timeline unavailable',error);
 }
}
function exportFilteredCsv(){
 const blob=new Blob([ANKA_CSV_EXPORT.buildCsv(currentItems)],{type:'text/csv;charset=utf-8;'});
 const url=URL.createObjectURL(blob),link=document.createElement('a');
 link.href=url;link.download='anka-earth-watch-'+new Date().toISOString().slice(0,10)+'.csv';
 document.body.appendChild(link);link.click();link.remove();URL.revokeObjectURL(url);
}
function exportQualityCsv(){
 const exportItems=ANKA_CSV_EXPORT.filterQualityItems(qualityPageItems,qualityByRecordId,qualityMapFilter);
 const csv=ANKA_CSV_EXPORT.buildQualityCsv(exportItems,qualityByRecordId);
 const blob=new Blob([csv],{type:'text/csv;charset=utf-8;'}),url=URL.createObjectURL(blob),link=document.createElement('a');
 link.href=url;link.download='anka-earth-watch-quality-'+new Date().toISOString().slice(0,10)+'.csv';
 document.body.appendChild(link);link.click();link.remove();URL.revokeObjectURL(url);
}
async function loadApiQuality(offset=qualityPageOffset){
 const token=++qualityRequestToken,button=$('refreshQuality');if(button){button.disabled=true;button.textContent='Yükleniyor…'}
 $('qualityPrevious').disabled=true;$('qualityNext').disabled=true;
 try{
  const params=new URLSearchParams({source_id:'afad-earthquake',measurement_type:'earthquake',limit:String(qualityPageSize),offset:String(offset),max_age_seconds:'86400',future_tolerance_seconds:'300'});
  const period=$('period').value;if(period!=='all')params.set('observed_from',new Date(Date.now()-Number(period)*3600000).toISOString());
  const response=await fetch(API+'/observations/quality?'+params.toString(),{headers:{Accept:'application/json'}});
  if(!response.ok)throw Error('quality HTTP '+response.status);
  const payload=await response.json();if(token!==qualityRequestToken)return;
  const counts=payload.assessment_counts||{},reports=Array.isArray(payload.reports)?payload.reports:[];
  qualityPageOffset=Number(payload.offset??offset)||0;qualityPageItems=reports.map(report=>report.observation).filter(Boolean);
  qualityHasMore=Boolean(payload.has_more);qualityNextOffset=Number.isInteger(payload.next_offset)?payload.next_offset:null;
  qualityByRecordId=new Map(reports.filter(report=>report.observation?.source_record_id).map(report=>[String(report.observation.source_record_id),{assessment:report.assessment,findings:(report.findings||[]).map(item=>item.code)}]));
  $('exportQualityCsv').disabled=!qualityPageItems.length;
  $('apiQualityTotal').textContent=Number(payload.total||0).toLocaleString('tr-TR');
  $('apiQualityPage').textContent='Sayfa '+(Math.floor(qualityPageOffset/qualityPageSize)+1)+' · '+qualityPageItems.length.toLocaleString('tr-TR')+' kayıt incelendi';
  $('qualityPrevious').disabled=qualityPageOffset===0;
  $('qualityNext').disabled=!qualityHasMore||qualityNextOffset===null;
  $('apiQualityComplete').textContent=Number(counts.complete||0).toLocaleString('tr-TR');
  $('apiQualityPartial').textContent=Number(counts.partial||0).toLocaleString('tr-TR');
  $('apiQualityInvalid').textContent=Number(counts.invalid||0).toLocaleString('tr-TR');
  const findings=new Map();reports.forEach(report=>(report.findings||[]).forEach(item=>findings.set(item.code,(findings.get(item.code)||0)+1)));
  const labels={future_observation:'Gelecek zaman damgası',stale_observation:'Eski gözlem',missing_source_record_id:'Kaynak kayıt kimliği eksik',missing_coordinates:'Koordinat eksik',source_quality_not_verified:'Kaynak durumu doğrulanmamış'};
  const rows=[...findings.entries()].sort((a,b)=>b[1]-a[1]);
  const summary=rows.length?'<b>Bulgular</b>'+rows.map(([code,count])=>'<span><i>'+esc(labels[code]||code)+'</i><strong>'+count.toLocaleString('tr-TR')+'</strong></span>').join(''):'<b>Toplu bulgu</b><span>Bu sorguda bulgu bildirilmedi.</span>';
  const mapFilter='<label class="quality-map-filter">Harita filtresi <select id="qualityMapFilter"><option value="all">Tüm kalite durumları</option><option value="complete">Tam</option><option value="partial">Kısmi</option><option value="invalid">Geçersiz</option><option value="unassessed">Değerlendirme dışı</option></select></label>';
  const affected=reports.map((report,index)=>({report,index,observation:report.observation||{}})).filter(item=>(item.report.findings||[]).length);
  const records=affected.slice(0,12).map(({report,observation})=>{
   const id=observation.source_record_id||'Kimlik yok';
   const issue=(report.findings||[]).map(item=>labels[item.code]||item.code).join(' · ');
   return '<button type="button" class="quality-record" data-quality-record="'+esc(observation.source_record_id||'')+'"><span><b>'+esc(id)+'</b><small>'+esc(observation.observed_at?fmt(observation.observed_at):'Zaman yok')+' · '+esc(report.assessment)+'</small><small>'+esc(issue)+'</small></span><i>Haritada göster</i></button>';
  }).join('');
  $('apiQualityFindings').innerHTML=summary+mapFilter+'<span class="quality-map-legend"><i class="complete"></i>Tam <i class="partial"></i>Kısmi <i class="invalid"></i>Geçersiz <i class="unassessed"></i>Değerlendirme dışı</span>'+(records?'<div class="quality-record-list"><b>Bulgu içeren kayıtlar · ilk 12</b>'+records+'</div>':'');
  const mapFilterSelect=$('qualityMapFilter');mapFilterSelect.value=qualityMapFilter;mapFilterSelect.addEventListener('change',()=>{qualityMapFilter=mapFilterSelect.value;renderMap(currentItems)});
  $('qualityPrevious').onclick=()=>loadApiQuality(Math.max(0,qualityPageOffset-qualityPageSize));
  $('qualityNext').onclick=()=>{if(qualityHasMore&&qualityNextOffset!==null)loadApiQuality(qualityNextOffset)};
  $('apiQualityFindings').querySelectorAll('[data-quality-record]').forEach(button=>button.addEventListener('click',()=>{
   const recordId=button.dataset.qualityRecord;
   const item=allItems.find(row=>String(row.source_record_id||'')===recordId);
   if(item)showDetail(item);
   const entity=layer?.entities.values.find(candidate=>candidate.properties?.recordId?.getValue()===recordId);
   if(entity&&viewer)viewer.zoomTo(entity);
   if(!item&&!entity)$('apiQualityNotice').textContent='Kayıt kalite API yanıtında bulundu ancak mevcut harita katmanında yer almıyor; koordinat eksik olabilir.';
  }));
  $('apiQualityNotice').textContent=(payload.notice||'')+' Toplam eşleşen kayıt: '+Number(payload.total||0).toLocaleString('tr-TR')+'. Bu sayfada '+qualityPageItems.length.toLocaleString('tr-TR')+' kayıt incelendi; kalite CSV yalnızca bu sayfayı dışa aktarır.';
  renderMap(currentItems);
 }catch(error){if(token!==qualityRequestToken)return;console.warn('ANKA API quality assessment unavailable',error);qualityByRecordId=new Map();qualityPageItems=[];qualityHasMore=false;qualityNextOffset=null;$('apiQualityTotal').textContent='—';$('apiQualityPage').textContent='Sayfalama bilgisi alınamadı';$('exportQualityCsv').disabled=true;$('apiQualityFindings').textContent='API kalite değerlendirmesi alınamadı.';$('apiQualityNotice').textContent='Kalite API uç noktasına erişilemedi. Yerel biçimsel kontroller ayrı olarak gösterilmeye devam eder.'}
 finally{if(token===qualityRequestToken&&button){button.disabled=false;button.textContent='↻ Yenile'}}
}
function renderQuality(items){
 const result=ANKA_CSV_EXPORT.assessRecords(items);
 $('qualityTotal').textContent=result.total.toLocaleString('tr-TR');
 $('qualityCoordinates').textContent=result.validCoordinates.toLocaleString('tr-TR')+' / '+result.total.toLocaleString('tr-TR');
 $('qualityTimestamps').textContent=result.validTimestamps.toLocaleString('tr-TR')+' / '+result.total.toLocaleString('tr-TR');
 $('qualityIds').textContent=result.identifiedRecords.toLocaleString('tr-TR')+' / '+result.total.toLocaleString('tr-TR');
 $('qualityNotice').textContent='Biçimsel kontrol: '+result.missingOrInvalidCoordinates+' koordinat, '+result.missingOrInvalidTimestamps+' zaman ve '+result.missingRecordIds+' kayıt kimliği eksik/geçersiz; '+result.unverified+' kayıt doğrulanmamış. Bu kontroller kaynağın doğruluğunu kanıtlamaz.';
}
function render(){const items=filtered();currentItems=items;renderQuality(items);$('exportCsv').disabled=!items.length;$('exportQualityCsv').disabled=!qualityPageItems.length;renderProvinceChoropleth(items);$('total').textContent=items.length;$('mapCount').textContent=items.length+' gözlem';const mags=items.map(x=>Number(x.value.magnitude));$('largest').textContent=mags.length?Math.max(...mags).toFixed(1):'—';const depths=items.map(x=>Number(x.value.depth_km)).filter(Number.isFinite);$('depth').textContent=depths.length?(depths.reduce((a,b)=>a+b,0)/depths.length).toFixed(1)+' km':'—';$('latest').textContent=items.length?fmt(items[0].observed_at):'—';renderDistribution(items);renderProvinces(items);renderProvinceComparison(items);renderProvinceTrend(items);renderTimeline(items);renderEvents(items);renderMap(items);renderDensity();loadFusion()}
const PROVINCE_GEOJSON_URL='https://raw.githubusercontent.com/theaiagent/turkiye_iller_geojson/31d266493c7093f1be484b181bb91ec4bf0a232b/turkiye_iller.geojson';
async function renderProvinceChoropleth(items){
 if(!viewer)return;
 const renderToken=++provinceRenderToken;
 try{
  if(!provinceBoundaryPromise)provinceBoundaryPromise=Cesium.GeoJsonDataSource.load(PROVINCE_GEOJSON_URL,{clampToGround:true}).then(source=>{provinceBoundaryLayer=source;viewer.dataSources.add(source);return source}).catch(error=>{provinceBoundaryPromise=null;throw error});
  const source=await provinceBoundaryPromise;
  if(renderToken!==provinceRenderToken)return;
  const counts=new Map(TURKEY_PROVINCES.map(name=>[normalizeProvince(name),0]));
  items.forEach(item=>{const name=String(item.value?.province||'').split(',')[0].trim(),key=normalizeProvince(name);if(counts.has(key))counts.set(key,counts.get(key)+1)});
  const peak=Math.max(1,...counts.values());
  source.entities.values.forEach(entity=>{const name=entity.properties?.il_adi?.getValue(),count=counts.get(normalizeProvince(name))||0,ratio=count/peak;let fill='#eaf1f5';if(count>0)fill=ratio>.66?'#087f98':ratio>.33?'#19a9bb':'#82d9df';entity.polygon.material=Cesium.Color.fromCssColorString(fill).withAlpha(count?0.46:0.12);entity.polygon.outline=true;entity.polygon.outlineColor=Cesium.Color.fromCssColorString('#ffffff').withAlpha(0.9);entity.show=provinceChoroplethEnabled});
  $('provinceMapToggle').textContent='İl katmanı: '+(provinceChoroplethEnabled?'Açık':'Kapalı');$('provinceMapToggle').setAttribute('aria-pressed',String(provinceChoroplethEnabled));viewer.scene.requestRender();
 }catch(error){console.warn('Province boundary layer unavailable',error);$('mapError').hidden=false}
}

const TURKEY_PROVINCES=["Adana","Adıyaman","Afyonkarahisar","Ağrı","Amasya","Ankara","Antalya","Artvin","Aydın","Balıkesir","Bilecik","Bingöl","Bitlis","Bolu","Burdur","Bursa","Çanakkale","Çankırı","Çorum","Denizli","Diyarbakır","Edirne","Elazığ","Erzincan","Erzurum","Eskişehir","Gaziantep","Giresun","Gümüşhane","Hakkâri","Hatay","Isparta","Mersin","İstanbul","İzmir","Kars","Kastamonu","Kayseri","Kırklareli","Kırşehir","Kocaeli","Konya","Kütahya","Malatya","Manisa","Kahramanmaraş","Mardin","Muğla","Muş","Nevşehir","Niğde","Ordu","Rize","Sakarya","Samsun","Siirt","Sinop","Sivas","Tekirdağ","Tokat","Trabzon","Tunceli","Şanlıurfa","Uşak","Van","Yozgat","Zonguldak","Aksaray","Bayburt","Karaman","Kırıkkale","Batman","Şırnak","Bartın","Ardahan","Iğdır","Yalova","Karabük","Kilis","Osmaniye","Düzce"];
function normalizeProvince(value){return String(value||'').trim().toLocaleLowerCase('tr-TR').replace(/ı/g,'i')}
let provinceDetailRequestToken=0;
async function loadProvinceDetail(province){
 const token=++provinceDetailRequestToken;
 const panel=$('provinceDetail');
 panel.innerHTML='<b>'+esc(province)+' · İl analizi</b><p>Analiz yükleniyor…</p>';
 const params=new URLSearchParams();
 const period=$('period').value;
 if(period!=='all')params.set('observed_from',new Date(Date.now()-Number(period)*3600000).toISOString());
 try{
  const response=await fetch(API+'/analytics/earthquakes/province/'+encodeURIComponent(province)+'?'+params.toString(),{headers:{Accept:'application/json'}});
  if(!response.ok)throw Error('province detail HTTP '+response.status);
  const payload=await response.json();
  if(token!==provinceDetailRequestToken)return;
  const data=payload.data||{},summary=data.summary||{},timeline=data.timeline||[],distribution=data.magnitude_distribution||[];
  const depth=summary.avg_depth_km==null?'—':Number(summary.avg_depth_km).toFixed(1)+' km';
  const latest=summary.latest_observed_at?fmt(summary.latest_observed_at):'—';
  const peak=Math.max(1,...distribution.map(row=>Number(row.event_count)||0));
  const bars=distribution.length?distribution.map(row=>'<div class="province-mag-row"><span>'+esc(row.magnitude_band)+'</span><i><b style="width:'+((Number(row.event_count)||0)/peak*100)+'%"></b></i><strong>'+Number(row.event_count).toLocaleString('tr-TR')+'</strong></div>').join(''):'<small>Seçili aralıkta büyüklük kaydı yok.</small>';
  panel.innerHTML='<b>'+esc(data.province||province)+' · İl analizi</b><div class="province-detail-stats"><span><strong>'+Number(summary.event_count||0).toLocaleString('tr-TR')+'</strong><small>Kayıt</small></span><span><strong>'+(summary.max_magnitude==null?'—':Number(summary.max_magnitude).toFixed(1))+'</strong><small>En yüksek büyüklük</small></span><span><strong>'+esc(depth)+'</strong><small>Ort. derinlik</small></span></div><p>Son kayıt: '+esc(latest)+'</p><div class="province-mag-distribution"><b>Büyüklük dağılımı</b>'+bars+'</div><div class="province-detail-days">'+(timeline.length?timeline.slice(-7).map(day=>'<span><b>'+Number(day.event_count).toLocaleString('tr-TR')+'</b><small>'+esc(day.date)+'</small></span>').join(''):'<small>Seçili aralıkta kayıt yok.</small>')+'</div><small class="muted">'+esc(payload.notice||'')+'</small>';
 }catch(error){
  if(token!==provinceDetailRequestToken)return;
  panel.innerHTML='<b>'+esc(province)+' · İl analizi</b><p>Detay servisine erişilemedi. Mevcut il listesi kullanılabilir.</p>';
  console.warn('Province detail unavailable',error);
 }
}
function renderProvinces(items){
 const stats=new Map(TURKEY_PROVINCES.map(name=>[normalizeProvince(name),{name,count:0,magnitudes:[],depths:[]}]));
 items.forEach(item=>{const raw=String(item.value?.province||'').split(',')[0].trim();const row=stats.get(normalizeProvince(raw));if(!row)return;row.count++;const magnitude=Number(item.value?.magnitude),depth=Number(item.value?.depth_km);if(Number.isFinite(magnitude))row.magnitudes.push(magnitude);if(item.value?.depth_km!=null&&Number.isFinite(depth))row.depths.push(depth)});
 const rows=[...stats.values()].sort((a,b)=>b.count-a.count||a.name.localeCompare(b.name,'tr'));
 const peak=Math.max(1,...rows.map(row=>row.count));
 $('provinces').innerHTML=rows.map(row=>{const active=row.count>0;const max=row.magnitudes.length?Math.max(...row.magnitudes).toFixed(1):'—';const avg=row.depths.length?(row.depths.reduce((sum,value)=>sum+value,0)/row.depths.length).toFixed(1)+' km':'—';return '<button type="button" class="province-row'+(active?'':' province-empty')+'" data-province="'+esc(row.name)+'" '+(active?'':'disabled')+' aria-label="'+esc(row.name)+': '+row.count+' kayıt, en yüksek büyüklük '+max+'"><span class="province-name">'+esc(row.name)+'</span><span class="province-bar"><i style="width:'+(row.count/peak*100)+'%"></i></span><b class="province-count">'+row.count+'</b><small class="province-meta">En yüksek '+max+' · Ort. derinlik '+avg+'</small></button>'}).join('');
 $('provinces').querySelectorAll('[data-province]').forEach(button=>button.addEventListener('click',()=>{$('province').value=button.dataset.province;render();loadProvinceDetail(button.dataset.province);$('province').focus()}));
}
async function renderTimeline(items){
 const requestToken=++timelineRequestToken;
 const period=$('period').value;
 if(period==='24'){
  const buckets=[];
  for(let i=23;i>=0;i--){const start=Date.now()-(i+1)*3600000,end=Date.now()-i*3600000;buckets.push({start,end,count:0,label:new Date(end).toLocaleTimeString('tr-TR',{hour:'2-digit',minute:'2-digit'})})}
  items.forEach(x=>{const t=dateOf(x.observed_at).getTime(),b=buckets.find(y=>t>=y.start&&t<y.end);if(b)b.count++});
  if(requestToken===timelineRequestToken)drawTimeline(buckets);return;
 }
 const params=new URLSearchParams({source_id:'afad-earthquake'});
 if(period!=='all')params.set('observed_from',new Date(Date.now()-Number(period)*3600000).toISOString());
 try{
  const response=await fetch(API+'/analytics/earthquakes/timeline?'+params.toString(),{headers:{Accept:'application/json'}});
  if(!response.ok)throw Error('timeline HTTP '+response.status);
  const payload=await response.json();
  const buckets=(payload.data||[]).map(row=>({count:Number(row.event_count)||0,label:new Date(row.date+'T00:00:00Z').toLocaleDateString('tr-TR',{day:'2-digit',month:'2-digit'}),maxMagnitude:row.max_magnitude,avgDepth:row.avg_depth_km}));
  if(requestToken!==timelineRequestToken)return;
  $('timeline').setAttribute('aria-label','ANKA kayıtlı AFAD depremlerinin günlük sayısı');
  drawTimeline(buckets);
 }catch(error){
  if(requestToken!==timelineRequestToken)return;
  console.warn('Server timeline unavailable; using fetched observations',error);
  const grouped={};items.forEach(x=>{const day=dateOf(x.observed_at).toISOString().slice(0,10);grouped[day]=(grouped[day]||0)+1});
  drawTimeline(Object.entries(grouped).sort((a,b)=>a[0].localeCompare(b[0])).map(([date,count])=>({label:date,count})));
 }
}
function drawTimeline(buckets){
 const peak=Math.max(1,...buckets.map(x=>x.count));
 $('timeline').innerHTML=buckets.length?buckets.map(b=>'<div class="timecol" title="'+esc(b.label)+': '+b.count+' kayıt'+(b.maxMagnitude!=null?' · En yüksek M '+esc(b.maxMagnitude):'')+(b.avgDepth!=null?' · Ort. derinlik '+esc(Number(b.avgDepth).toFixed(1))+' km':'')+'"><i style="height:'+Math.max(3,b.count/peak*100)+'%"></i><small>'+esc(b.label)+'</small></div>').join(''):'<p class="muted">Zaman çizelgesi için kayıt bulunamadı.</p>';
}
function showDetail(item){if(!item)return;const v=item.value||{},coords=item.geometry?.coordinates,quality=qualityByRecordId.get(String(item.source_record_id||''));const qualityLabels={future_observation:'Gelecek zaman damgası',stale_observation:'Eski gözlem',missing_source_record_id:'Kaynak kayıt kimliği eksik',missing_coordinates:'Koordinat eksik',source_quality_not_verified:'Kaynak durumu doğrulanmamış'};const assessmentLabels={complete:'Tam',partial:'Kısmi',invalid:'Geçersiz'};const qualityHtml='<section class="detail-quality"><div class="detail-quality-head"><b>API kalite değerlendirmesi</b><span class="quality-state '+(quality?.assessment||'unassessed')+'">'+esc(assessmentLabels[quality?.assessment]||'Değerlendirme dışı')+'</span></div>'+(quality?(quality.findings.length?'<ul>'+quality.findings.map(code=>'<li>'+esc(qualityLabels[code]||code)+'</li>').join('')+'</ul>':'<p>Bu kayıt için belirtilen kontrollerde bulgu bildirilmedi.</p>'):'<p>Bu kayıt mevcut kalite API yanıtında bulunmuyor; değerlendirme dışı olması geçersiz olduğu anlamına gelmez.</p>')+'<small>Bu değerlendirme veri bütünlüğü ve zaman kontrolleridir; bilimsel doğrulama veya deprem risk tahmini değildir.</small></section>';$('detail').innerHTML='<div class="detailmag">'+esc(v.magnitude)+' <small>ML / büyüklük</small></div><dl><dt>Konum</dt><dd>'+esc(v.location||'—')+'</dd><dt>İl</dt><dd>'+esc(v.province||'—')+'</dd><dt>İlçe</dt><dd>'+esc(v.district||'—')+'</dd><dt>Tarih</dt><dd>'+esc(fmt(item.observed_at))+'</dd><dt>Derinlik</dt><dd>'+esc(v.depth_km??'—')+' km</dd><dt>Koordinat</dt><dd>'+(coords?esc(coords[1].toFixed(4)+', '+coords[0].toFixed(4)):'—')+'</dd><dt>Kaynak</dt><dd>AFAD · '+esc(item.source_id||'afad-earthquake')+'</dd><dt>Veri niteliği</dt><dd>'+esc(item.quality||'unverified')+'</dd><dt>Kayıt kimliği</dt><dd>'+esc(item.source_record_id||'—')+'</dd></dl>'+qualityHtml}
function renderEvents(items){$('events').innerHTML=items.length?items.slice(0,40).map((x,i)=>{const v=x.value||{};return '<button type="button" class="event eventbutton" data-event-index="'+i+'"><div class="mag">'+esc(v.magnitude)+'</div><div><b>'+esc(v.location||v.province||v.district||'Konum bilgisi yok')+'</b><small>'+esc(fmt(x.observed_at))+' · Derinlik '+esc(v.depth_km??'—')+' km</small></div></button>'}).join(''):'<p class="muted">Bu filtrelerle eşleşen kayıt bulunamadı.</p>';$('events').querySelectorAll('[data-event-index]').forEach(btn=>btn.addEventListener('click',()=>showDetail(items[Number(btn.dataset.eventIndex)])))}
async function renderDensity(){
 const token=++densityRequestToken;
 if(!viewer||!densityEnabled){densityLayer.forEach(entity=>viewer?.entities.remove(entity));densityLayer=[];densityCacheKey=null;return}
 const period=$('period').value;
 const params=new URLSearchParams({source_id:'afad-earthquake',grid_size_m:'10000'});
 if(period!=='all')params.set('observed_from',new Date(Date.now()-Number(period)*3600000).toISOString());
 const locationQuery=$('province').value.trim();
 if(locationQuery)params.set('location_query',locationQuery);
 for(const [id,param] of [['minMag','min_magnitude'],['maxMag','max_magnitude'],['minDepth','min_depth_km'],['maxDepth','max_depth_km']]){
  const value=$(id).value;
  if(value!=='')params.set(param,value);
 }
 const cacheKey=params.toString();
 if(densityCacheKey===cacheKey)return;
 try{
  const response=await fetch(API+'/analytics/earthquakes/density?'+params.toString(),{headers:{Accept:'application/json'}});
  if(!response.ok)throw Error('density HTTP '+response.status);
  const payload=await response.json();
  if(token!==densityRequestToken||!densityEnabled)return;
  densityLayer.forEach(entity=>viewer.entities.remove(entity));densityLayer=[];
  const rows=payload.data||[],peak=Math.max(1,...rows.map(row=>Number(row.event_count)||0));
  rows.forEach(row=>{
   const count=Number(row.event_count)||0,ratio=count/peak;
   const color=Cesium.Color.fromCssColorString(ratio>.66?'#ff9d55':ratio>.33?'#35c7d5':'#72dce3').withAlpha(.52);
   const entity=viewer.entities.add({
    name:'Yoğunluk hücresi · '+count+' kayıt',
    position:Cesium.Cartesian3.fromDegrees(Number(row.longitude),Number(row.latitude)),
    point:new Cesium.PointGraphics({pixelSize:Math.max(10,Math.min(34,9+Math.sqrt(count)*5)),color,outlineColor:Cesium.Color.WHITE.withAlpha(.75),outlineWidth:1,disableDepthTestDistance:Number.POSITIVE_INFINITY}),
    description:'ANKA kayıtlı AFAD gözlemleri: '+count+'<br>En yüksek büyüklük: '+(row.max_magnitude??'—')+'<br>Ortalama derinlik: '+(row.avg_depth_km==null?'—':Number(row.avg_depth_km).toFixed(1)+' km')+'<br>Bu katman tehlike tahmini değildir.'
   });
   densityLayer.push(entity);
  });
  densityCacheKey=cacheKey;
  $('densityToggle').textContent='Yoğunluk: Açık ('+rows.length+' hücre)';
  viewer.scene.requestRender();
 }catch(error){if(token===densityRequestToken)console.warn('Earthquake density layer unavailable',error)}
}
let lastFusionObservations=[];
function clearFusionLayer(){fusionEntities.forEach(entity=>viewer?.entities.remove(entity));fusionEntities=[]}
function showFusionDetail(item){
 if(!item)return;
 const value=item.value||{},coords=item.geometry?.coordinates;
 $('detail').innerHTML='<b>ANKA · Kaynaklar arası gözlem</b><dl><dt>Kaynak</dt><dd>'+esc(item.source_id)+'</dd><dt>Ölçüm türü</dt><dd>'+esc(item.measurement_type)+'</dd><dt>Zaman</dt><dd>'+esc(fmt(item.observed_at))+'</dd><dt>Koordinat</dt><dd>'+(coords?esc(Number(coords[1]).toFixed(4)+', '+Number(coords[0]).toFixed(4)):'—')+'</dd><dt>Veri niteliği</dt><dd>'+esc(item.quality||'unverified')+'</dd><dt>Kayıt kimliği</dt><dd>'+esc(item.source_record_id||'—')+'</dd></dl><p><b>Kaynak ölçümü (ham)</b></p><pre>'+esc(JSON.stringify(value,null,2))+'</pre><p class="note">Bu gözlem yalnızca farklı kaynaklı kayıtlarla zaman-konum yakınlığı bakımından ilişkilendirilmiştir; nedensellik veya risk tahmini değildir.</p>';
}
async function loadFusion(){
 const token=++fusionRequestToken;
 if(!viewer||!fusionEnabled){clearFusionLayer();$('fusionStatus').textContent='Füzyon katmanı kapalı';return}
 const params=new URLSearchParams({limit:'500',max_distance_km:'25',max_time_delta_seconds:'3600'});
 const period=$('period').value;
 if(period!=='all')params.set('observed_from',new Date(Date.now()-Number(period)*3600000).toISOString());
 try{
  const response=await fetch(API+'/observations/fusion?'+params.toString(),{headers:{Accept:'application/json'}});
  if(!response.ok)throw Error('fusion HTTP '+response.status);
  const payload=await response.json();
  if(token!==fusionRequestToken)return;
  clearFusionLayer();
  const observations=Array.isArray(payload.observations)?payload.observations:[];
  const links=Array.isArray(payload.links)?payload.links:[];
  const province=$('province').value.trim().toLocaleLowerCase('tr-TR');
  const linkedIndexes=new Set();
  links.forEach(link=>{linkedIndexes.add(link.left_index);linkedIndexes.add(link.right_index)});
  const linkRows=links.filter(link=>{
   if(!province)return true;
   return [link.left_index,link.right_index].some(index=>{
    const value=observations[index]?.value||{};
    const place=[value.province,value.location,value.district].filter(Boolean).join(' ').toLocaleLowerCase('tr-TR');
    return place.includes(province);
   });
  });
  const allowed=new Set();
  linkRows.forEach(link=>{allowed.add(link.left_index);allowed.add(link.right_index)});
  lastFusionObservations=observations;
  const drawn=new Set();
  linkRows.forEach(link=>{
   const left=observations[link.left_index],right=observations[link.right_index];
   const a=left?.geometry?.coordinates,b=right?.geometry?.coordinates;
   if(!Array.isArray(a)||!Array.isArray(b)||a.length<2||b.length<2)return;
   fusionEntities.push(viewer.entities.add({name:'Kaynaklar arası yakınlık bağlantısı',polyline:{positions:Cesium.Cartesian3.fromDegreesArray([Number(a[0]),Number(a[1]),Number(b[0]),Number(b[1])]),width:2,material:Cesium.Color.fromCssColorString('#8b78d6').withAlpha(.85),clampToGround:true},description:'Zaman-konum yakınlığı · '+Number(link.distance_km).toFixed(2)+' km · '+Number(link.time_delta_seconds).toFixed(1)+' saniye. Nedensellik veya risk tahmini değildir.'}));
   [link.left_index,link.right_index].forEach(index=>{
    if(drawn.has(index))return;drawn.add(index);
    const item=observations[index],coords=item.geometry.coordinates,source=item.source_id||'unknown';
    const isModis=source.includes('modis');
    const color=Cesium.Color.fromCssColorString(isModis?'#25b8d3':'#ef6670');
    fusionEntities.push(viewer.entities.add({name:(isModis?'MODIS':'AFAD')+' füzyon gözlemi',position:Cesium.Cartesian3.fromDegrees(Number(coords[0]),Number(coords[1])),point:{pixelSize:11,color,outlineColor:Cesium.Color.WHITE,outlineWidth:2,disableDepthTestDistance:Number.POSITIVE_INFINITY},properties:{fusionObservationIndex:index},description:'Kaynak: '+esc(source)+'<br>Ölçüm: '+esc(item.measurement_type)+'<br>Zaman: '+esc(fmt(item.observed_at))+'<br>Yakınlık bağlantısı; nedensellik değildir.'}));
   });
  });
  $('fusionStatus').textContent=linkRows.length+' bağlantı · '+drawn.size+' gözlem · en fazla 500 kayıt';
  $('fusionToggle').textContent='Füzyon katmanı: Açık';
  viewer.scene.requestRender();
 }catch(error){
  if(token!==fusionRequestToken)return;
  clearFusionLayer();$('fusionStatus').textContent='Füzyon verisi alınamadı';
  console.warn('ANKA fusion layer unavailable',error);
 }
}
function renderMap(items){if(!viewer)return;const token=++mapRenderToken;const qualityScope=qualityMapFilter==='all'?items:qualityPageItems;const visible=qualityScope.filter(x=>{if(x.geometry?.type!=='Point'||!Array.isArray(x.geometry.coordinates))return false;const quality=qualityByRecordId.get(String(x.source_record_id||''));return qualityMapFilter==='all'||(qualityMapFilter==='unassessed'?!quality:quality?.assessment===qualityMapFilter)});const fc={type:'FeatureCollection',features:visible.map(x=>{const quality=qualityByRecordId.get(String(x.source_record_id||''));return {type:'Feature',geometry:x.geometry,properties:{magnitude:x.value.magnitude,recordId:x.source_record_id||'',observedAt:x.observed_at,location:x.value.location||x.value.province||'',depth:x.value.depth_km??'',qualityAssessment:quality?.assessment||'unassessed'}}})};$('mapCount').textContent=qualityMapFilter==='all'?visible.length+' / '+items.length+' gözlem':visible.length+' / '+qualityScope.length+' kalite sayfası kaydı';if(layer){viewer.dataSources.remove(layer,true);layer=null}if(!fc.features.length){viewer.scene.requestRender();return}Cesium.GeoJsonDataSource.load(fc,{clampToGround:true}).then(ds=>{if(token!==mapRenderToken){return}ds.name='AFAD deprem gözlemleri · kalite durumu';layer=ds;viewer.dataSources.add(ds);ds.entities.values.forEach(e=>{const m=Number(e.properties.magnitude.getValue()),quality=e.properties.qualityAssessment.getValue();const palette={complete:'#159b78',partial:'#e2a13a',invalid:'#d94b57',unassessed:m>=5?'#ff5964':m>=4?'#ffb347':'#28c6d8'};const color=Cesium.Color.fromCssColorString(palette[quality]||palette.unassessed);e.point=new Cesium.PointGraphics({pixelSize:Math.max(7,Math.min(22,6+m*2)),color,outlineColor:Cesium.Color.WHITE,outlineWidth:1});});viewer.scene.requestRender()}).catch(e=>{if(token===mapRenderToken)console.error('Earth Watch map layer',e)})}
async function load(){densityCacheKey=null;const button=$('refresh');button.disabled=true;button.textContent='Yükleniyor…';$('status').textContent='AFAD verisi alınıyor';try{const response=await fetch(API+'/sources/afad/earthquakes/sync?limit=1000&min_magnitude=0',{method:'POST',headers:{Accept:'application/json'}});if(!response.ok)throw Error('ANKA API HTTP '+response.status);const payload=await response.json();allItems=Array.isArray(payload.data)?payload.data:[];try{const period=$('period').value,params=new URLSearchParams({source_id:'afad-earthquake',measurement_type:'earthquake',limit:'500'});if(period!=='all')params.set('observed_from',new Date(Date.now()-Number(period)*3600000).toISOString());const province=$('province').value.trim();if(province)params.set('province',province);const minMag=$('minMag').value,maxMag=$('maxMag').value;if(minMag!=='')params.set('min_magnitude',minMag);if(maxMag!=='')params.set('max_magnitude',maxMag);const archive=await fetch(API+'/observations?'+params.toString(),{headers:{Accept:'application/json'}});if(archive.ok){const saved=await archive.json();if(Array.isArray(saved.data)&&saved.data.length){const merged=new Map();[...saved.data,...allItems].forEach(x=>merged.set(String(x.source_record_id||x.observation_id||JSON.stringify([x.observed_at,x.geometry])),x));allItems=[...merged.values()].sort((a,b)=>dateOf(b.observed_at)-dateOf(a.observed_at))}}else{console.warn('ANKA archive HTTP',archive.status)}}catch(archiveError){console.warn('ANKA archive unavailable; showing latest provider response',archiveError)}$('status').textContent='AFAD · '+new Date().toLocaleTimeString('tr-TR');render()}catch(e){console.error(e);$('status').textContent='API bağlantısı başarısız';$('events').innerHTML='<p class="muted">Veri alınamadı. ANKA API ve AFAD servis durumunu kontrol edin.</p>'}finally{button.disabled=false;button.textContent='↻ Veriyi yenile';await loadApiQuality()}}
['period','minMag','maxMag','minDepth','maxDepth','province'].forEach(id=>$(id).addEventListener('input',render));$('clear').addEventListener('click',()=>{$('period').value='168';$('minMag').value='0';$('maxMag').value='';$('minDepth').value='';$('maxDepth').value='';$('province').value='';render()});$('refresh').addEventListener('click',load);$('fusionToggle').addEventListener('click',()=>{fusionEnabled=!fusionEnabled;$('fusionToggle').setAttribute('aria-pressed',String(fusionEnabled));$('fusionToggle').textContent='Füzyon katmanı: '+(fusionEnabled?'Açık':'Kapalı');loadFusion()});$('exportCsv').addEventListener('click',exportFilteredCsv);$('exportQualityCsv').addEventListener('click',exportQualityCsv);$('provinceMapToggle').addEventListener('click',()=>{provinceChoroplethEnabled=!provinceChoroplethEnabled;renderProvinceChoropleth(currentItems)});$('densityToggle').addEventListener('click',()=>{densityEnabled=!densityEnabled;$('densityToggle').setAttribute('aria-pressed',String(densityEnabled));$('densityToggle').textContent='Yoğunluk: '+(densityEnabled?'Açık':'Kapalı');renderDensity()});
async function loadModisGeoJsonFile(fileList){
 const status=$('modisGeoJsonStatus'),clear=$('clearModisGeoJson');
 const files=Array.from(fileList||[]);
 if(!files.length){status.textContent='Dosya seçilmedi';return}
 if(files.length>10){status.textContent='En fazla 10 granül aynı anda yüklenebilir';return}
 try{
  const combined=[],granuleFiles=[];
  for(const file of files){
   if(file.size>25*1024*1024)throw Error(file.name+': Dosya 25 MB sınırını aşıyor');
   const parsed=JSON.parse(await file.text());
   if(parsed?.type!=='FeatureCollection'||!Array.isArray(parsed.features)||!parsed.features.length)throw Error(file.name+': GeoJSON FeatureCollection ve en az bir nokta içermeli');
   if(parsed.metadata?.gibs_aligned===true)throw Error(file.name+': MODIS swath örnekleri GIBS hizalı veri olarak kabul edilmez');
   const metadata=parsed.metadata||{};
   const granuleId=String(metadata.granule_id||file.name);
   granuleFiles.push({granule_id:granuleId,acquisition_date:metadata.acquisition_date||null,acquisition_time_utc:metadata.acquisition_time_utc||null,source_file:file.name});
   for(let index=0;index<parsed.features.length;index++){
    const feature=parsed.features[index],coords=feature?.geometry?.coordinates;
    if(feature?.geometry?.type!=='Point'||!Array.isArray(coords)||coords.length<2||!Number.isFinite(Number(coords[0]))||!Number.isFinite(Number(coords[1]))||Math.abs(Number(coords[0]))>180||Math.abs(Number(coords[1]))>90)throw Error(file.name+': Geçersiz nokta geometrisi veya koordinat');
    const properties={...(feature.properties||{})};
    properties.granule_id=String(properties.granule_id||granuleId);
    properties.acquisition_date=properties.acquisition_date||metadata.acquisition_date||null;
    properties.acquisition_time_utc=properties.acquisition_time_utc||metadata.acquisition_time_utc||null;
    properties.source_file=properties.source_file||file.name;
    properties._anka_feature_key=properties.granule_id+'|'+String(properties.swath_row??'r'+index)+'|'+String(properties.swath_column??'c'+index);
    combined.push({...feature,properties});
    if(combined.length>100000)throw Error('Toplam yükleme 100.000 gözlem noktası sınırını aşıyor');
   }
  }
  const collection={type:'FeatureCollection',name:'ANKA_MODIS_multi_granule',metadata:{source_files:files.map(file=>file.name),granule_count:files.length,gibs_aligned:false},features:combined};
  const dataSource=await Cesium.GeoJsonDataSource.load(collection,{clampToGround:true});
  dataSource.name='MODIS Terra MOD35_L2 · '+files.length+' granül';
  dataSource.entities.values.forEach(entity=>{
   entity.point=new Cesium.PointGraphics({pixelSize:7,color:Cesium.Color.fromCssColorString('#17c9df').withAlpha(.9),outlineColor:Cesium.Color.WHITE,outlineWidth:1});
  });
  if(modisGeoJsonLayer)viewer.dataSources.remove(modisGeoJsonLayer,true);
  modisGeoJsonLayer=dataSource;modisGeoJsonFeatures=combined;viewer.dataSources.add(dataSource);
  const inventory=ANKA_MODIS_FILTER.summarizeGranules(combined);
  const selector=$('modisGranuleFilter');
  selector.innerHTML='<option value="all">Tüm granüller ('+inventory.granules.length+')</option>';
  inventory.granules.forEach(granule=>{
   const option=document.createElement('option');option.value=granule.granule_id;
   const when=granule.acquisition_date?(granule.acquisition_date+' '+(granule.acquisition_time_utc||'')+' UTC'):'Tarih bilgisi yok';
   option.textContent=when+' · '+granule.granule_id+' · '+granule.feature_count.toLocaleString('tr-TR')+' nokta';
   selector.appendChild(option);
  });
  $('modisGranuleCount').textContent=inventory.granules.length+' granül · '+combined.length.toLocaleString('tr-TR')+' nokta';
  ['modisCompareFirst','modisCompareSecond'].forEach(id=>{const select=$(id);select.innerHTML='<option value="">Granül seçin</option>';inventory.granules.forEach(granule=>{const option=document.createElement('option');option.value=granule.granule_id;option.textContent=granule.acquisition_date?(granule.acquisition_date+' '+(granule.acquisition_time_utc||'')+' UTC · '+granule.granule_id):granule.granule_id;select.appendChild(option);});});
  $('compareModisGranules').disabled=inventory.granules.length<2;
  $('modisCompareResult').textContent='Karşılaştırma için iki farklı geçiş seçin.';
  selector.value='all';
  await viewer.flyTo(dataSource,{duration:1.1});
  status.textContent=combined.length.toLocaleString('tr-TR')+' MODIS noktası · '+inventory.granules.length+' granül yüklendi';
  clear.disabled=false;applyModisFilters();viewer.scene.requestRender();
 }catch(error){console.error('MODIS GeoJSON load failed',error);status.textContent='Yüklenemedi: '+error.message}
}
$('modisGeoJsonFile').addEventListener('change',event=>loadModisGeoJsonFile(event.target.files));
$('modisGranuleFilter').addEventListener('change',applyModisFilters);
function compareSelectedModisGranules(){
 const first=$('modisCompareFirst').value,second=$('modisCompareSecond').value;
 const result=ANKA_MODIS_FILTER.compareGranules(modisGeoJsonFeatures,first,second,ANKA_MODIS_CLOUD_MASK.decodeCloudMaskByte0,{minLatitude:$('modisMinLat').value,maxLatitude:$('modisMaxLat').value,minLongitude:$('modisMinLon').value,maxLongitude:$('modisMaxLon').value});
 if(!result.valid){$('modisCompareResult').textContent='Karşılaştırma yapılamadı: '+(result.reason==='invalid-bounds'?'Coğrafi sınırları kontrol edin':result.reason);return}
 const fmt=value=>value===null?'—':value.toFixed(1)+'%';
 $('modisCompareResult').textContent=result.first.granule_id+': '+result.first.total.toLocaleString('tr-TR')+' nokta, açık '+fmt(result.first.clear_percent)+', bulutlu '+fmt(result.first.cloudy_percent)+' · '+result.second.granule_id+': '+result.second.total.toLocaleString('tr-TR')+' nokta, açık '+fmt(result.second.clear_percent)+', bulutlu '+fmt(result.second.cloudy_percent)+' · Açık oranı farkı: '+(result.delta.clear_percent===null?'—':(result.delta.clear_percent>0?'+':'')+result.delta.clear_percent.toFixed(1)+' puan');
}
$('compareModisGranules').addEventListener('click',compareSelectedModisGranules);
$('clearModisGeoJson').addEventListener('click',()=>{
 if(modisGeoJsonLayer&&viewer)viewer.dataSources.remove(modisGeoJsonLayer,true);
 modisGeoJsonLayer=null;modisGeoJsonFeatures=[];modisFilteredFeatures=[];['modisSummaryTotal','modisSummaryDetermined','modisSummaryClear','modisSummaryCloudy'].forEach(id=>$(id).textContent='—');$('exportModisCsv').disabled=true;$('exportModisGeoJson').disabled=true;$('modisFilterCount').textContent='MODIS katmanı kaldırıldı';$('modisGeoJsonFile').value='';$('modisGeoJsonStatus').textContent='MODIS katmanı kaldırıldı';$('clearModisGeoJson').disabled=true;$('modisGranuleFilter').innerHTML='<option value="all">Tüm granüller</option>';$('modisGranuleCount').textContent='Henüz granül yok';['modisCompareFirst','modisCompareSecond'].forEach(id=>$(id).innerHTML='<option value="">Granül seçin</option>');$('compareModisGranules').disabled=true;$('modisCompareResult').textContent='MODIS katmanı kaldırıldı.';
});

function applyModisFilters(){
 if(!modisGeoJsonLayer)return;
 const options={
  confidence:$('modisConfidence').value,determinedOnly:$('modisDeterminedOnly').checked,dayNight:$('modisDayNight').value,surface:$('modisSurface').value,granuleId:$('modisGranuleFilter').value,
  minLatitude:$('modisMinLat').value,maxLatitude:$('modisMaxLat').value,
  minLongitude:$('modisMinLon').value,maxLongitude:$('modisMaxLon').value
 };
 const result=ANKA_MODIS_FILTER.filterFeatures(modisGeoJsonFeatures,options,ANKA_MODIS_CLOUD_MASK.decodeCloudMaskByte0);
 if(!result.valid){$('modisFilterCount').textContent='Filtre sınırlarını kontrol edin';return}
 const keep=new Set(result.features.map(feature=>feature.properties?._anka_feature_key));
 modisGeoJsonLayer.entities.values.forEach(entity=>{
  const key=entity.properties?._anka_feature_key?.getValue();
  entity.show=keep.has(key);
 });
 $('modisFilterCount').textContent=result.matched.toLocaleString('tr-TR')+' / '+result.total.toLocaleString('tr-TR')+' nokta gösteriliyor';
 modisFilteredFeatures=result.features;
 const summary=ANKA_MODIS_FILTER.summarizeFeatures(modisFilteredFeatures,ANKA_MODIS_CLOUD_MASK.decodeCloudMaskByte0);
 $('modisSummaryTotal').textContent=summary.total.toLocaleString('tr-TR');
 $('modisSummaryDetermined').textContent=summary.determined.toLocaleString('tr-TR');
 $('modisSummaryClear').textContent=(summary.confidence['probably-clear']+summary.confidence['confident-clear']).toLocaleString('tr-TR');
 $('modisSummaryCloudy').textContent=(summary.confidence['probably-cloudy']+summary.confidence['confident-cloudy']).toLocaleString('tr-TR');
 $('exportModisCsv').disabled=!summary.total;$('exportModisGeoJson').disabled=!summary.total;
 viewer.scene.requestRender();
}
['modisConfidence','modisDeterminedOnly','modisDayNight','modisSurface','modisMinLat','modisMaxLat','modisMinLon','modisMaxLon'].forEach(id=>$(id).addEventListener('input',applyModisFilters));

function downloadModisFile(content,type,filename){
 const blob=new Blob([content],{type}),url=URL.createObjectURL(blob),link=document.createElement('a');
 link.href=url;link.download=filename;document.body.appendChild(link);link.click();link.remove();URL.revokeObjectURL(url);
}
$('exportModisCsv').addEventListener('click',()=>{
 if(!modisFilteredFeatures.length)return;
 const csv=ANKA_MODIS_FILTER.exportCsv(modisFilteredFeatures,ANKA_MODIS_CLOUD_MASK.decodeCloudMaskByte0);
 downloadModisFile(csv,'text/csv;charset=utf-8;','anka-modis-filtered.csv');
});
$('exportModisGeoJson').addEventListener('click',()=>{
 if(!modisFilteredFeatures.length)return;
 const geojson=ANKA_MODIS_FILTER.exportGeoJson(modisFilteredFeatures,{source:'uploaded-local-geojson',filter_count:modisFilteredFeatures.length});
 downloadModisFile(JSON.stringify(geojson,null,2),'application/geo+json;charset=utf-8;','anka-modis-filtered.geojson');
});
$('resetModisFilters').addEventListener('click',()=>{
 $('modisConfidence').value='all';$('modisDeterminedOnly').checked=false;$('modisDayNight').value='all';$('modisSurface').value='all';
 ['modisMinLat','modisMaxLat','modisMinLon','modisMaxLon'].forEach(id=>$(id).value='');
 applyModisFilters();
});
$('refreshQuality').addEventListener('click',()=>loadApiQuality(qualityPageOffset));
$('period').addEventListener('change',()=>loadApiQuality(0));
initMap();load();loadArchiveCoverage();