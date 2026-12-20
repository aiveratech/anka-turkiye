const toastBox=document.getElementById('toast');let timer;function toast(message){toastBox.textContent=message;toastBox.classList.add('show');clearTimeout(timer);timer=setTimeout(()=>toastBox.classList.remove('show'),2400)}document.getElementById('date').textContent=new Intl.DateTimeFormat('tr-TR',{dateStyle:'long'}).format(new Date());document.querySelectorAll('.nav button').forEach(b=>b.addEventListener('click',()=>{document.querySelectorAll('.nav button').forEach(x=>x.classList.remove('active'));b.classList.add('active');toast(b.textContent.trim()+' alanı seçildi. Demo arayüz.')}));/* Administrative boundary layers are handled after map initialization. */document.querySelectorAll('.prompt').forEach(b=>b.addEventListener('click',()=>document.getElementById('question').value=b.textContent));document.getElementById('ask').addEventListener('submit',e=>{e.preventDefault();const q=document.getElementById('question').value.trim();if(q)toast('ANKA Yapay Zekâ henüz etkinleştirilmedi. Sorunuz bu ön izleme ekranında alındı.');else toast('Lütfen önce sorunuzu yazın.')});document.getElementById('search').addEventListener('keydown',e=>{if(e.key==='Enter'&&e.target.value.trim())toast('Arama hizmeti henüz etkinleştirilmedi.')});document.getElementById('bell').addEventListener('click',()=>toast('Yeni bildiriminiz yok.'));let mapViewer=null;let is3DView=false;const globeModeButton=document.getElementById('globeMode');const satelliteModeButton=document.getElementById('satelliteMode');const mapAttribution=document.getElementById('mapAttribution');let streetLayer=null;let satelliteLayer=null;let satelliteEnabled=false;const mapError=document.getElementById('mapError');const boundaryStatus=document.getElementById('boundaryStatus');const boundaryLayers={};function showMapError(){if(mapError)mapError.hidden=false}function setBoundaryStatus(message){if(boundaryStatus)boundaryStatus.textContent=message}async function loadBoundary(level){if(boundaryLayers[level])return boundaryLayers[level];setBoundaryStatus(level==='ADM1'?'81 il sınırı yükleniyor…':'İlçe sınırları yükleniyor…');const response=await fetch('https://www.geoboundaries.org/api/current/gbOpen/TUR/'+level+'/');if(!response.ok)throw new Error('geoBoundaries HTTP '+response.status);const metadata=await response.json();const url=metadata.simplifiedGeometryGeoJSON||metadata.gjDownloadURL;if(!url)throw new Error('GeoJSON adresi bulunamadı');const layer=await Cesium.GeoJsonDataSource.load(url,{stroke:Cesium.Color.fromCssColorString('#12c9df'),strokeWidth:2,fill:Cesium.Color.fromCssColorString('#1b7890').withAlpha(.10),clampToGround:true});layer.name=level==='ADM1'?'Türkiye il sınırları':'Türkiye ilçe sınırları';mapViewer.dataSources.add(layer);boundaryLayers[level]=layer;return layer}async function selectBoundary(level){if(!mapViewer)return;try{await loadBoundary(level);Object.keys(boundaryLayers).forEach(key=>boundaryLayers[key].show=key===level);document.querySelectorAll('[data-boundary]').forEach(button=>button.classList.toggle('chosen',button.dataset.boundary===level));setBoundaryStatus(level==='ADM1'?'81 il sınırı aktif · 2021':'İlçe sınırları aktif · 2021');mapViewer.scene.requestRender()}catch(error){console.error('ANKA boundary load:',error);setBoundaryStatus('Sınırlar yüklenemedi');toast('İdari sınırlar yüklenemedi. İnternet bağlantınızı kontrol edin.')}}try{if(!window.Cesium)throw new Error('Cesium yüklenemedi');mapViewer=new Cesium.Viewer('cesiumContainer',{animation:false,timeline:false,baseLayerPicker:false,geocoder:false,homeButton:false,sceneModePicker:false,navigationHelpButton:false,fullscreenButton:false,infoBox:false,selectionIndicator:false,shouldAnimate:false,requestRenderMode:true,imageryProvider:new Cesium.UrlTemplateImageryProvider({url:'https://tile.openstreetmap.org/{z}/{x}/{y}.png',credit:'© OpenStreetMap contributors'}),terrainProvider:new Cesium.EllipsoidTerrainProvider()});streetLayer=mapViewer.imageryLayers.get(0);
const imageryDateInput=document.getElementById('imageryDate');
const imageryStatus=document.getElementById('imageryStatus');
const applyImageryDateButton=document.getElementById('applyImageryDate');
const imageryDate=new Date();imageryDate.setUTCDate(imageryDate.getUTCDate()-2);
const imageryDateText=imageryDate.toISOString().slice(0,10);
const earliestImageryDate='2000-02-24';
let activeImageryDate=imageryDateText;
function makeNasaImageryLayer(dateText){
 const provider=new Cesium.UrlTemplateImageryProvider({url:'https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/MODIS_Terra_CorrectedReflectance_TrueColor/default/'+dateText+'/GoogleMapsCompatible_Level9/{z}/{y}/{x}.jpg',credit:'NASA EOSDIS GIBS · MODIS Terra Corrected Reflectance True Color',maximumLevel:9});
 return mapViewer.imageryLayers.addImageryProvider(provider);
}
satelliteLayer=makeNasaImageryLayer(activeImageryDate);satelliteLayer.show=false;
if(imageryDateInput){imageryDateInput.value=activeImageryDate;imageryDateInput.min=earliestImageryDate;imageryDateInput.max=imageryDateText}
if(applyImageryDateButton){applyImageryDateButton.addEventListener('click',()=>{
 const selectedDate=imageryDateInput?.value;
 if(!selectedDate||selectedDate<earliestImageryDate||selectedDate>imageryDateText){toast('Tarih 24.02.2000 ile '+imageryDateText+' arasında olmalı.');return}
 if(selectedDate===activeImageryDate){toast('Seçtiğiniz tarih zaten görüntüleniyor.');return}
 const previousLayer=satelliteLayer;
 const nextLayer=makeNasaImageryLayer(selectedDate);
 nextLayer.show=satelliteEnabled;
 satelliteLayer=nextLayer;
 activeImageryDate=selectedDate;
 if(previousLayer)mapViewer.imageryLayers.remove(previousLayer,true);
 if(imageryStatus)imageryStatus.textContent='Seçilen tarih: '+activeImageryDate;
 if(mapAttribution&&satelliteEnabled)mapAttribution.textContent='NASA EOSDIS GIBS · MODIS Terra · '+activeImageryDate+' · OSM / AFAD katmanları';
 mapViewer.scene.requestRender();
 toast('Uydu görüntüsünün tarihi güncellendi.');
})}
const compareModeButton=document.getElementById('compareMode');
const comparePanel=document.getElementById('imageryCompare');
const compareStatus=document.getElementById('compareStatus');
const compareDateA=document.getElementById('compareDateA');
const compareDateB=document.getElementById('compareDateB');
const regionFocus=document.getElementById('regionFocus');
const applyRegionFocus=document.getElementById('applyRegionFocus');
const regionBounds={
 turkey:[25.5,35.5,45.2,42.5],
 marmara:[26.0,39.0,30.8,42.2],
 ege:[26.0,36.4,30.5,40.6],
 akdeniz:[28.0,35.5,37.5,38.5],
 central:[30.5,37.0,36.8,40.8],
 blacksea:[31.0,40.0,42.0,42.2],
 east:[37.0,36.5,44.8,41.5],
 southeast:[36.0,36.5,42.5,38.8],
 sivas:[36.0,38.5,39.5,41.8],
 istanbul:[27.8,40.6,29.8,41.6],
 izmir:[26.5,37.8,28.8,39.5],
 hatay:[35.7,35.7,37.2,37.2]
};
function applyRegionFocusView(){
 const bounds=regionBounds[regionFocus?.value]||regionBounds.turkey;
 const rectangle=Cesium.Rectangle.fromDegrees(bounds[0],bounds[1],bounds[2],bounds[3]);
 mapViewer.camera.flyTo({destination:rectangle,duration:.7});
 if(compareViewerA&&compareViewerB){
  compareViewerA.camera.flyTo({destination:rectangle,duration:.7});
  compareViewerB.camera.flyTo({destination:rectangle,duration:.7});
 }
 const selectedLabel=regionFocus?.selectedOptions?.[0]?.textContent||'Türkiye geneli';
 if(compareStatus)compareStatus.textContent='Odak: '+selectedLabel+' · Kamera iki tarihte eşitlenir';
}
if(applyRegionFocus)applyRegionFocus.addEventListener('click',applyRegionFocusView);

let compareViewerA=null,compareViewerB=null,compareLayerA=null,compareLayerB=null,compareSyncing=false;
function setCompareDate(viewer,currentLayer,dateText){
 const next=makeCompareLayer(viewer,dateText);
 next.show=true;
 if(currentLayer)viewer.imageryLayers.remove(currentLayer,true);
 return next;
}
function makeCompareLayer(viewer,dateText){
 const provider=new Cesium.UrlTemplateImageryProvider({url:'https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/MODIS_Terra_CorrectedReflectance_TrueColor/default/'+dateText+'/GoogleMapsCompatible_Level9/{z}/{y}/{x}.jpg',credit:'NASA EOSDIS GIBS · MODIS Terra · '+dateText,maximumLevel:9});
 return viewer.imageryLayers.addImageryProvider(provider);
}
function copyMainCameraToCompare(){
 if(!mapViewer||!compareViewerA||!compareViewerB)return;
 const camera=mapViewer.camera;
 const destination=camera.positionWC;
 const orientation={direction:camera.directionWC,up:camera.upWC};
 compareViewerA.camera.setView({destination,orientation});
 compareViewerB.camera.setView({destination,orientation});
}
function syncCompareCamera(){
 if(!compareViewerA||!compareViewerB||compareSyncing)return;
 compareSyncing=true;
 const camera=compareViewerA.camera;
 compareViewerB.camera.setView({destination:camera.positionWC,orientation:{direction:camera.directionWC,up:camera.upWC}});
 compareSyncing=false;
}
function createCompareViewer(containerId,dateText){
 const viewer=new Cesium.Viewer(containerId,{animation:false,timeline:false,baseLayerPicker:false,geocoder:false,homeButton:false,sceneModePicker:false,navigationHelpButton:false,fullscreenButton:false,infoBox:false,selectionIndicator:false,shouldAnimate:false,requestRenderMode:true,imageryProvider:false,terrainProvider:new Cesium.EllipsoidTerrainProvider()});
 viewer.imageryLayers.removeAll(true);
 const layer=makeCompareLayer(viewer,dateText);
 viewer.scene.mode=Cesium.SceneMode.SCENE2D;
 viewer.scene.screenSpaceCameraController.enableRotate=false;
 viewer.scene.screenSpaceCameraController.enableTilt=false;
 viewer.camera.setView({destination:Cesium.Rectangle.fromDegrees(25.5,35.5,45.2,42.5)});
 return {viewer,layer};
}
function toggleCompareMode(enabled){
 if(!comparePanel||!mapViewer)return;
 comparePanel.hidden=!enabled;
 document.getElementById('cesiumContainer').style.visibility=enabled?'hidden':'visible';
 if(compareModeButton){compareModeButton.setAttribute('aria-pressed',String(enabled));compareModeButton.textContent=enabled?'Karşılaştırmayı kapat':'Tarihleri karşılaştır'}
 if(enabled){
  if(!satelliteEnabled){satelliteEnabled=true;satelliteLayer.show=true;streetLayer.show=false;if(satelliteModeButton){satelliteModeButton.textContent='Standart harita';satelliteModeButton.setAttribute('aria-pressed','true')}}
  const previous=new Date(activeImageryDate+'T00:00:00Z');previous.setUTCDate(previous.getUTCDate()-1);
  const previousText=previous.toISOString().slice(0,10);
  compareDateA.value=previousText;compareDateB.value=activeImageryDate;appliedCompareDateA=previousText;appliedCompareDateB=activeImageryDate;
  compareDateA.min=earliestImageryDate;compareDateB.min=earliestImageryDate;compareDateA.max=imageryDateText;compareDateB.max=imageryDateText;
  if(!compareViewerA){const a=createCompareViewer('compareMapA',previousText);compareViewerA=a.viewer;compareLayerA=a.layer;const b=createCompareViewer('compareMapB',activeImageryDate);compareViewerB=b.viewer;compareLayerB=b.layer;compareViewerA.camera.changed.addEventListener(syncCompareCamera)}
  else{compareLayerA=setCompareDate(compareViewerA,compareLayerA,previousText);compareLayerB=setCompareDate(compareViewerB,compareLayerB,activeImageryDate)}
  copyMainCameraToCompare();
  refreshCompareStatus();
 }else{
  if(compareStatus)compareStatus.textContent='Karşılaştırma devre dışı';
 }
 mapViewer.scene.requestRender();
}
if(compareModeButton)compareModeButton.addEventListener('click',()=>toggleCompareMode(comparePanel.hidden));
let appliedCompareDateA='',appliedCompareDateB='';
function refreshCompareStatus(){
 if(!compareStatus||!compareDateA||!compareDateB)return;
 const result=window.ANKA_IMAGERY_COMPARE.validateDatePair(compareDateA.value,compareDateB.value,earliestImageryDate,imageryDateText);
 if(!result.valid){
  compareStatus.textContent=result.reason==='same-date'?'Aynı tarih seçildi · Fark karşılaştırması yapılamaz':result.reason==='out-of-range'?'Tarih aralığı geçersiz':'Geçerli iki tarih seçin';
  return;
 }
 compareStatus.textContent='Görüntüler arasında '+result.daysApart+' gün var · Görsel inceleme; otomatik hasar tespiti değildir';
}
function updateCompareDate(input,which){
 const dateText=input.value;
 const otherDate=which==='A'?compareDateB.value:compareDateA.value;
 const result=window.ANKA_IMAGERY_COMPARE.validateDatePair(which==='A'?dateText:otherDate,which==='B'?dateText:otherDate,earliestImageryDate,imageryDateText);
 if(!result.valid){
  input.value=which==='A'?appliedCompareDateA:appliedCompareDateB;
  refreshCompareStatus();
  toast(result.reason==='same-date'?'İki görüntü için farklı tarihler seçin.':'Karşılaştırma tarihi geçerli aralıkta değil.');
  return;
 }
 if(which==='A'&&compareViewerA){compareLayerA=setCompareDate(compareViewerA,compareLayerA,dateText);appliedCompareDateA=dateText}
 if(which==='B'&&compareViewerB){compareLayerB=setCompareDate(compareViewerB,compareLayerB,dateText);appliedCompareDateB=dateText}
 refreshCompareStatus();
}
if(compareDateA)compareDateA.addEventListener('change',()=>updateCompareDate(compareDateA,'A'));
if(compareDateB)compareDateB.addEventListener('change',()=>updateCompareDate(compareDateB,'B'));
if(satelliteModeButton){satelliteModeButton.addEventListener('click',()=>{if(!mapViewer||!satelliteLayer||!streetLayer)return;satelliteEnabled=!satelliteEnabled;satelliteLayer.show=satelliteEnabled;streetLayer.show=!satelliteEnabled;satelliteModeButton.textContent=satelliteEnabled?'Standart harita':'Uydu';satelliteModeButton.setAttribute('aria-pressed',String(satelliteEnabled));if(mapAttribution)mapAttribution.textContent=satelliteEnabled?'NASA EOSDIS GIBS · MODIS Terra · '+activeImageryDate+' · OSM / AFAD katmanları':'© OpenStreetMap contributors · AFAD / ANKA API';mapViewer.scene.requestRender()})}mapViewer.scene.mode=Cesium.SceneMode.SCENE2D;mapViewer.scene.screenSpaceCameraController.enableRotate=false;mapViewer.scene.screenSpaceCameraController.enableTilt=false;if(globeModeButton){globeModeButton.addEventListener('click',()=>{if(!mapViewer)return;is3DView=!is3DView;if(is3DView){mapViewer.scene.morphTo3D(.8);mapViewer.scene.screenSpaceCameraController.enableRotate=true;mapViewer.scene.screenSpaceCameraController.enableTilt=true;globeModeButton.textContent='2D Harita';globeModeButton.setAttribute('aria-pressed','true')}else{mapViewer.scene.morphTo2D(.8);mapViewer.scene.screenSpaceCameraController.enableRotate=false;mapViewer.scene.screenSpaceCameraController.enableTilt=false;globeModeButton.textContent='3D Küre';globeModeButton.setAttribute('aria-pressed','false')}mapViewer.scene.requestRender()})}mapViewer.camera.setView({destination:Cesium.Rectangle.fromDegrees(25.5,35.5,45.2,42.5)});mapViewer.scene.requestRender();selectBoundary('ADM1')}catch(error){console.error('ANKA map init:',error);showMapError()}document.querySelectorAll('[data-boundary]').forEach(button=>button.addEventListener('click',()=>selectBoundary(button.dataset.boundary)));document.getElementById('plus').onclick=()=>{if(mapViewer)mapViewer.camera.zoomIn(mapViewer.camera.positionCartographic.height*.25)};document.getElementById('minus').onclick=()=>{if(mapViewer)mapViewer.camera.zoomOut(mapViewer.camera.positionCartographic.height*.33)};document.getElementById('reset').onclick=()=>{if(mapViewer){mapViewer.camera.flyTo({destination:Cesium.Rectangle.fromDegrees(25.5,35.5,45.2,42.5),duration:.6});toast('Türkiye görünümüne geçildi.')}};
/* ANKA API-backed earthquake layer. Public read-only API base; ingestion credentials stay server-side. */
const API_BASE_URL=(window.ANKA_API_BASE_URL||'https://anka-api-preview.onrender.com').replace(/\/$/,'');
const quakeCount=document.getElementById('quakeCount');
const quakeStatus=document.getElementById('quakeStatus');
const quakeEvents=document.getElementById('quakeEvents');
let quakeLayer=null;
function magnitudeColor(value){
 const m=Number(value);
 if(m>=4.5)return Cesium.Color.fromCssColorString('#ff5b62');
 if(m>=3)return Cesium.Color.fromCssColorString('#ffb347');
 return Cesium.Color.fromCssColorString('#29c6d8');
}
function escapeText(value){
 return String(value??'—').replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
}
function formatQuakeTime(value){
 const date=new Date(value);
 return Number.isNaN(date.getTime())?'Saat bilgisi yok':new Intl.DateTimeFormat('tr-TR',{dateStyle:'short',timeStyle:'short',timeZone:'Europe/Istanbul'}).format(date);
}
function toFeatureCollection(observations){
 return {type:'FeatureCollection',features:observations.filter(item=>item.geometry?.type==='Point'&&Array.isArray(item.geometry.coordinates)).map(item=>({
  type:'Feature',
  geometry:item.geometry,
  properties:{
   magnitude:item.value?.magnitude??null,
   location:item.value?.location||item.value?.province||item.value?.district||'Konum bilgisi yok',
   date:item.observed_at,
   depth:item.value?.depth_km??null,
   source_id:item.source_id,
   quality:item.quality,
   record_id:item.source_record_id
  }
 }))};
}
function renderQuakeList(items){
 if(!quakeEvents)return;
 if(!items.length){
  quakeEvents.innerHTML='<div class="empty"><b>Deprem gözlemi bulunamadı</b><span>Seçilen zaman aralığında kayıt bulunamadı.</span></div>';
  return;
 }
 quakeEvents.innerHTML=items.slice().sort((a,b)=>new Date(b.observed_at)-new Date(a.observed_at)).slice(0,8).map(item=>{
  const value=item.value||{};
  const magnitude=value.magnitude??'—';
  const place=value.location||value.province||value.district||'Konum bilgisi yok';
  const depth=value.depth_km??'—';
  return '<article class="quake-item"><div class="quake-mag">'+escapeText(magnitude)+'</div><div class="quake-info"><b>'+escapeText(place)+'</b><small>'+escapeText(formatQuakeTime(item.observed_at))+' · Derinlik '+escapeText(depth)+' km</small></div></article>';
 }).join('');
}
async function loadAfadEarthquakes(){
 if(quakeStatus)quakeStatus.textContent='AFAD verileri ANKA API üzerinden alınıyor…';
 try{
  const response=await fetch(API_BASE_URL+'/observations?source_id=afad-earthquake&measurement_type=earthquake&limit=100&min_magnitude=2',{method:'GET',headers:{Accept:'application/json'},cache:'no-store'});
  if(!response.ok)throw new Error('ANKA API HTTP '+response.status);
  const payload=await response.json();
  const items=Array.isArray(payload.data)?payload.data:[];
  const collection=toFeatureCollection(items);
  if(quakeLayer&&mapViewer)mapViewer.dataSources.remove(quakeLayer,true);
  if(mapViewer&&collection.features.length){
   quakeLayer=await Cesium.GeoJsonDataSource.load(collection,{clampToGround:true});
   quakeLayer.name='AFAD deprem gözlemleri · ANKA API';
   mapViewer.dataSources.add(quakeLayer);
   quakeLayer.entities.values.forEach(entity=>{
    const magnitude=Number(entity.properties?.magnitude?.getValue(Cesium.JulianDate.now())??0);
    entity.point=new Cesium.PointGraphics({
     pixelSize:Math.max(7,Math.min(20,6+magnitude*2)),
     color:magnitudeColor(magnitude),
     outlineColor:Cesium.Color.WHITE,
     outlineWidth:1
    });
   });
   mapViewer.scene.requestRender();
  }
  if(quakeCount)quakeCount.textContent=String(items.length);
  if(quakeStatus)quakeStatus.textContent='AFAD · ANKA API · '+new Intl.DateTimeFormat('tr-TR',{timeStyle:'short'}).format(new Date());
  renderQuakeList(items);
 }catch(error){
  console.error('ANKA AFAD layer:',error);
  if(quakeStatus)quakeStatus.textContent='API bağlantısı bekleniyor';
  if(quakeEvents)quakeEvents.innerHTML='<div class="empty"><b>Deprem gözlemleri alınamadı</b><span>ANKA API adresini, AFAD veri akışını ve servis durumunu kontrol edin.</span></div>';
 }
}
loadAfadEarthquakes();
/* AFAD service recommends no polling more frequently than 10 seconds. */
setInterval(loadAfadEarthquakes,60000);

/* Live backend health indicator — reflects the API /health response only. */
(async function initApiHealthIndicator(){
 const indicator=document.getElementById('apiStatus');
 if(!indicator)return;
 const base=(window.ANKA_API_BASE_URL||'').replace(/\/$/,'');
 if(!base){indicator.classList.add('is-unknown');indicator.innerHTML='<i></i> API adresi yapılandırılmadı';return}
 async function refresh(){
  try{
   const response=await fetch(base+'/health',{headers:{Accept:'application/json'},cache:'no-store'});
   if(!response.ok)throw new Error('HTTP '+response.status);
   const payload=await response.json();
   const status=payload.status==='healthy'?'healthy':payload.status==='degraded'?'degraded':'unknown';
   indicator.classList.remove('is-healthy','is-degraded','is-unknown');
   indicator.classList.add('is-'+status);
   const db=payload.database==='connected'?'PostGIS bağlı':payload.database==='not_configured'?'Veritabanı yapılandırılmadı':'Veritabanı erişilemiyor';
   indicator.innerHTML='<i></i> API '+(status==='healthy'?'çalışıyor':status==='degraded'?'kısıtlı':'durumu belirsiz')+' · '+db;
   indicator.title='Son kontrol: '+(payload.timestamp||'zaman bilgisi yok');
  }catch(error){
   indicator.classList.remove('is-healthy','is-degraded');
   indicator.classList.add('is-unknown');
   indicator.innerHTML='<i></i> API bağlantısı kurulamıyor';
   indicator.title='Sağlık kontrolü başarısız: '+error.message;
  }
 }
 await refresh();
 window.setInterval(refresh,60000);
})();

/* Stored source coverage; deliberately not represented as upstream uptime. */
(async function initSourceStatus(){
 const root=document.getElementById('sourceStatusList');if(!root)return;
 const updated=document.getElementById('sourceStatusUpdated');
 const base=(window.ANKA_API_BASE_URL||'').replace(/\/$/,'');
 if(!base){root.textContent='API adresi yapılandırılmadı.';return}
 const esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const date=v=>v?new Intl.DateTimeFormat('tr-TR',{dateStyle:'medium',timeStyle:'short'}).format(new Date(v)):'Kayıt yok';
 async function refresh(){try{
  const response=await fetch(base+'/sources/status',{headers:{Accept:'application/json'},cache:'no-store'});
  if(!response.ok)throw Error('HTTP '+response.status);
  const body=await response.json();if(body.status_scope!=='local_storage_only'||!Array.isArray(body.data))throw Error('Invalid status payload');
  root.innerHTML=body.data.map(s=>'<article class="source-status-item"><div class="source-status-name"><i class="'+(s.status==='has_stored_data'?'has-data':'no-data')+'"></i><b>'+esc(s.label)+'</b></div><div class="source-status-metrics"><span><b>'+esc(s.stored_record_count)+'</b> kayıt</span>'+(s.granule_manifest_count===null?'':'<span><b>'+esc(s.granule_manifest_count)+'</b> granül manifesti</span>')+'<span>Son gözlem: '+esc(date(s.newest_observed_at))+'</span><span>Son kayıt: '+esc(date(s.last_ingested_at||s.manifest_last_ingested_at))+'</span></div><small>'+(s.status==='has_stored_data'?'ANKA deposunda kayıt mevcut':'Henüz kayıt yok')+'</small></article>').join('');
  if(updated)updated.textContent='Son kontrol: '+new Intl.DateTimeFormat('tr-TR',{timeStyle:'short'}).format(new Date());
 }catch(e){root.textContent='Kaynak kayıt durumu alınamadı.';if(updated)updated.textContent='Kontrol başarısız'}}
 await refresh();window.setInterval(refresh,60000);
})();
