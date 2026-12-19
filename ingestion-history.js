/* Recent ingestion history — records attempts, not upstream source uptime. */
(async function initIngestionHistory(){
 const root=document.getElementById('ingestionHistoryList');
 if(!root)return;
 const base=(window.ANKA_API_BASE_URL||'').replace(/\/$/,'');
 const updated=document.getElementById('ingestionHistoryUpdated');
 if(!base){root.textContent='API adresi yapılandırılmadı; işlem geçmişi görüntülenemiyor.';return}
 const esc=value=>String(value??'—').replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
 const date=value=>{if(!value)return '—';const parsed=new Date(value);return Number.isNaN(parsed.getTime())?'Tarih bilinmiyor':new Intl.DateTimeFormat('tr-TR',{dateStyle:'short',timeStyle:'short'}).format(parsed)};
 const duration=value=>Number.isFinite(Number(value))?Math.max(0,Number(value)).toFixed(0)+' ms':'—';
 async function refresh(){
  root.innerHTML='<div class="ingestion-empty">Son işlemler yükleniyor…</div>';
  try{
   const response=await fetch(base+'/sources/ingestion-runs?source_id=afad-earthquake&limit=8',{headers:{Accept:'application/json'},cache:'no-store'});
   if(!response.ok)throw new Error('HTTP '+response.status);
   const body=await response.json();
   if(!Array.isArray(body.data))throw new Error('Geçersiz işlem geçmişi yanıtı');
   if(!body.data.length){root.innerHTML='<div class="ingestion-empty">Henüz kaydedilmiş AFAD veri toplama işlemi yok.</div>'}
   else root.innerHTML=body.data.map(run=>{
    const status=run.status==='succeeded'?'Başarılı':run.status==='failed'?'Başarısız':run.status==='partial'?'Kısmi başarı':run.status==='running'?'Devam ediyor':'Bilinmiyor';
    const cls=run.status==='succeeded'?'success':run.status==='failed'?'failed':run.status==='partial'?'partial':'running';
    return '<article class="ingestion-run"><div class="ingestion-run-top"><b>AFAD veri senkronizasyonu</b><span class="ingestion-state '+cls+'">'+status+'</span></div><div class="ingestion-metrics"><span>Alınan <b>'+esc(run.records_fetched)+'</b></span><span>Kaydedilen <b>'+esc(run.records_inserted)+'</b></span><span>Süre <b>'+esc(duration(run.duration_ms))+'</b></span></div><div class="ingestion-meta">'+esc(date(run.started_at||run.completed_at))+(run.error_message?' · '+esc(run.error_message):'')+'</div></article>';
   }).join('');
   if(updated)updated.textContent='Son kontrol: '+new Intl.DateTimeFormat('tr-TR',{timeStyle:'short'}).format(new Date());
  }catch(error){root.innerHTML='<div class="ingestion-empty">İşlem geçmişi alınamadı. API bağlantısını kontrol edin.</div>';if(updated)updated.textContent='Kontrol başarısız'}
 }
 await refresh();
 window.setInterval(refresh,60000);
})();