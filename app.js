const toastBox=document.getElementById('toast');let timer;function toast(message){toastBox.textContent=message;toastBox.classList.add('show');clearTimeout(timer);timer=setTimeout(()=>toastBox.classList.remove('show'),2400)}document.getElementById('date').textContent=new Intl.DateTimeFormat('tr-TR',{dateStyle:'long'}).format(new Date());document.querySelectorAll('.nav button').forEach(b=>b.addEventListener('click',()=>{document.querySelectorAll('.nav button').forEach(x=>x.classList.remove('active'));b.classList.add('active');toast(b.textContent.trim()+' alanı seçildi. Demo arayüz.')}));/* Administrative boundary layers are handled after map initialization. */document.querySelectorAll('.prompt').forEach(b=>b.addEventListener('click',()=>document.getElementById('question').value=b.textContent));document.getElementById('ask').addEventListener('submit',e=>{e.preventDefault();const q=document.getElementById('question').value.trim();if(q)toast('ANKA AI bağlantısı henüz kurulmadı; soru demo arayüzünde alındı.');else toast('Önce bir soru yazın.')});document.getElementById('search').addEventListener('keydown',e=>{if(e.key==='Enter'&&e.target.value.trim())toast('Arama altyapısı sonraki aşamada bağlanacak.')});document.getElementById('bell').addEventListener('click',()=>toast('Demo ortamında yeni bildirim yok.'));let mapViewer=null;const mapError=document.getElementById('mapError');const boundaryStatus=document.getElementById('boundaryStatus');const boundaryLayers={};function showMapError(){if(mapError)mapError.hidden=false}function setBoundaryStatus(message){if(boundaryStatus)boundaryStatus.textContent=message}async function loadBoundary(level){if(boundaryLayers[level])return boundaryLayers[level];setBoundaryStatus(level==='ADM1'?'81 il sınırı yükleniyor…':'İlçe sınırları yükleniyor…');const response=await fetch('https://www.geoboundaries.org/api/current/gbOpen/TUR/'+level+'/');if(!response.ok)throw new Error('geoBoundaries HTTP '+response.status);const metadata=await response.json();const url=metadata.simplifiedGeometryGeoJSON||metadata.gjDownloadURL;if(!url)throw new Error('GeoJSON adresi bulunamadı');const layer=await Cesium.GeoJsonDataSource.load(url,{stroke:Cesium.Color.fromCssColorString('#12c9df'),strokeWidth:2,fill:Cesium.Color.fromCssColorString('#1b7890').withAlpha(.10),clampToGround:true});layer.name=level==='ADM1'?'Türkiye il sınırları':'Türkiye ilçe sınırları';mapViewer.dataSources.add(layer);boundaryLayers[level]=layer;return layer}async function selectBoundary(level){if(!mapViewer)return;try{await loadBoundary(level);Object.keys(boundaryLayers).forEach(key=>boundaryLayers[key].show=key===level);document.querySelectorAll('[data-boundary]').forEach(button=>button.classList.toggle('chosen',button.dataset.boundary===level));setBoundaryStatus(level==='ADM1'?'81 il sınırı aktif · 2021':'İlçe sınırları aktif · 2021');mapViewer.scene.requestRender()}catch(error){console.error('ANKA boundary load:',error);setBoundaryStatus('Sınırlar yüklenemedi');toast('İdari sınırlar alınamadı. Bağlantıyı kontrol edin.')}}try{if(!window.Cesium)throw new Error('Cesium yüklenemedi');mapViewer=new Cesium.Viewer('cesiumContainer',{animation:false,timeline:false,baseLayerPicker:false,geocoder:false,homeButton:false,sceneModePicker:false,navigationHelpButton:false,fullscreenButton:false,infoBox:false,selectionIndicator:false,shouldAnimate:false,requestRenderMode:true,imageryProvider:new Cesium.UrlTemplateImageryProvider({url:'https://tile.openstreetmap.org/{z}/{x}/{y}.png',credit:'© OpenStreetMap contributors'}),terrainProvider:new Cesium.EllipsoidTerrainProvider()});mapViewer.scene.mode=Cesium.SceneMode.SCENE2D;mapViewer.scene.screenSpaceCameraController.enableRotate=false;mapViewer.scene.screenSpaceCameraController.enableTilt=false;mapViewer.camera.setView({destination:Cesium.Rectangle.fromDegrees(25.5,35.5,45.2,42.5)});mapViewer.scene.requestRender();selectBoundary('ADM1')}catch(error){console.error('ANKA map init:',error);showMapError()}document.querySelectorAll('[data-boundary]').forEach(button=>button.addEventListener('click',()=>selectBoundary(button.dataset.boundary)));document.getElementById('plus').onclick=()=>{if(mapViewer)mapViewer.camera.zoomIn(mapViewer.camera.positionCartographic.height*.25)};document.getElementById('minus').onclick=()=>{if(mapViewer)mapViewer.camera.zoomOut(mapViewer.camera.positionCartographic.height*.33)};document.getElementById('reset').onclick=()=>{if(mapViewer){mapViewer.camera.flyTo({destination:Cesium.Rectangle.fromDegrees(25.5,35.5,45.2,42.5),duration:.6});toast('Türkiye görünümüne dönüldü.')}};
/* AFAD official earthquake feed: GeoJSON, refreshed no more often than every 30 seconds. */
const AFAD_EARTHQUAKE_URL='https://servisnet.afad.gov.tr/apigateway/deprem/apiv2/event/filter?minlat=35&maxlat=43&minlon=25&maxlon=46&minmag=2.0&limit=100&format=geojson';
const quakeCount=document.getElementById('quakeCount');
const quakeStatus=document.getElementById('quakeStatus');
const quakeEvents=document.getElementById('quakeEvents');
let quakeLayer=null;
function propValue(properties,keys,fallback='—'){
 const entries=properties||{};
 for(const key of keys){const found=Object.keys(entries).find(k=>k.toLowerCase()===key.toLowerCase());if(found&&entries[found]!==null&&entries[found]!==undefined&&entries[found]!=='')return entries[found]}
 return fallback;
}
function formatQuakeTime(value){
 if(!value||value==='—')return 'Saat bilgisi yok';
 const date=new Date(value);
 return Number.isNaN(date.getTime())?String(value):new Intl.DateTimeFormat('tr-TR',{dateStyle:'short',timeStyle:'short',timeZone:'Europe/Istanbul'}).format(date);
}
function quakeMagnitudeColor(value){
 const m=Number(value);
 if(m>=4.5)return Cesium.Color.fromCssColorString('#ff5b62');
 if(m>=3)return Cesium.Color.fromCssColorString('#ffb347');
 return Cesium.Color.fromCssColorString('#29c6d8');
}
function renderQuakeList(features){
 if(!quakeEvents)return;
 if(!features.length){quakeEvents.innerHTML='<div class="empty"><b>Bu filtrede deprem kaydı yok</b><span>AFAD servisinden boş sonuç döndü.</span></div>';return}
 quakeEvents.innerHTML=features.slice(0,8).map(feature=>{
  const p=feature.properties||{};
  const magnitude=propValue(p,['magnitude','mag','ml','m']);
  const place=propValue(p,['location','place','title','name']);
  const time=propValue(p,['date','time','originTime','eventDate']);
  const depth=propValue(p,['depth','depthKm','depth_km']);
  return '<article class="quake-item"><div class="quake-mag">'+String(magnitude)+'</div><div class="quake-info"><b>'+String(place).replace(/[<>]/g,'')+'</b><small>'+formatQuakeTime(time)+' · Derinlik '+String(depth)+' km</small></div></article>';
 }).join('');
}
async function loadAfadEarthquakes(){
 if(quakeStatus)quakeStatus.textContent='AFAD verisi alınıyor…';
 try{
  const response=await fetch(AFAD_EARTHQUAKE_URL,{headers:{Accept:'application/geo+json, application/json'},cache:'no-store'});
  if(!response.ok)throw new Error('AFAD HTTP '+response.status);
  const payload=await response.json();
  const features=Array.isArray(payload.features)?payload.features:[];
  if(quakeLayer&&mapViewer)mapViewer.dataSources.remove(quakeLayer,true);
  if(mapViewer&&features.length){
   quakeLayer=await Cesium.GeoJsonDataSource.load(payload,{clampToGround:true});
   quakeLayer.name='AFAD son depremler';
   mapViewer.dataSources.add(quakeLayer);
   quakeLayer.entities.values.forEach(entity=>{
    const magnitude=Number(propValue(entity.properties?entity.properties.getValue(Cesium.JulianDate.now()):{},['magnitude','mag','ml','m'],0));
    entity.point=new Cesium.PointGraphics({pixelSize:Math.max(7,Math.min(18,6+magnitude*2)),color:quakeMagnitudeColor(magnitude),outlineColor:Cesium.Color.WHITE,outlineWidth:1});
    entity.billboard=undefined;
   });
   mapViewer.scene.requestRender();
  }
  if(quakeCount)quakeCount.textContent=String(features.length);
  if(quakeStatus)quakeStatus.textContent='AFAD · '+new Intl.DateTimeFormat('tr-TR',{timeStyle:'short'}).format(new Date())+' güncellendi';
  renderQuakeList(features);
 }catch(error){
  console.error('AFAD earthquake feed:',error);
  if(quakeStatus)quakeStatus.textContent='AFAD verisine erişilemedi';
  if(quakeEvents)quakeEvents.innerHTML='<div class="empty"><b>Veri bağlantısı kurulamadı</b><span>AFAD servisi veya tarayıcı erişimi yanıt vermedi. Daha sonra yeniden denenecek.</span></div>';
 }
}
loadAfadEarthquakes();
setInterval(loadAfadEarthquakes,30000);
