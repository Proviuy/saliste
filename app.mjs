import {AREAS,localDay,addDays,minTicket,getEvents,priceText,checkedLabel,isSafeUrl,groupPromos,eventSoldOut,normalizeCatalogTimes,newEventState,areaLabel,mapsUrl,exchangeRate,conversionText} from './catalog.mjs?v=13';
const $=id=>document.getElementById(id);
const APP_BUILD=13;
const timeoutSignal=ms=>{if(typeof AbortSignal.timeout==='function')return AbortSignal.timeout(ms);const c=new AbortController();setTimeout(()=>c.abort(),ms);return c.signal};
const icons={
 compass:'<circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5z"/>',
 heart:'<path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1.1-1.1a5.5 5.5 0 0 0-7.8 7.8L12 21l8.8-8.6a5.5 5.5 0 0 0 0-7.8z"/>',
 info:'<circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-8h.01"/>',
 map:'<path d="M20 10c0 5-8 11-8 11S4 15 4 10a8 8 0 1 1 16 0z"/><circle cx="12" cy="10" r="2.5"/>',
 calendar:'<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 10h18"/>',
 search:'<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 4 4"/>',
 x:'<path d="m6 6 12 12M18 6 6 18"/>',
 tag:'<path d="M20 13 13 20 3 10V3h7z"/><circle cx="7.5" cy="7.5" r="1"/>',
 ticket:'<path d="M3 5h18v4a3 3 0 0 0 0 6v4H3v-4a3 3 0 0 0 0-6zM14 5v2m0 3v2m0 3v4"/>',
 wallet:'<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M21 10h-5v4h5M17 12h.01"/>',
 sort:'<path d="M4 7h12M4 12h9M4 17h6m10-12v14m-3-3 3 3 3-3"/>',
 clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
 arrow:'<path d="M7 17 17 7M7 7h10v10"/>',
 bell:'<path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9m-9 12a3 3 0 0 0 6 0"/>',
 refresh:'<path d="M20 7v5h-5M4 17v-5h5M20 12a8 8 0 0 0-14-5M4 12a8 8 0 0 0 14 5"/>',
 share:'<path d="M12 15V3m-4 4 4-4 4 4M5 13v7h14v-7"/>'
};
const icon=n=>'<svg viewBox="0 0 24 24" aria-hidden="true">'+(icons[n]||'')+'</svg>';
document.querySelectorAll('[data-icon]').forEach(el=>el.innerHTML=icon(el.dataset.icon));
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let catalog={events:[],updatedAt:null},dataError=false,exchange=null;
let favorites;
try{favorites=new Set(JSON.parse(localStorage.getItem('saliste-favorites')||'[]'))}catch{favorites=new Set()}
const state={query:'',area:'all',period:'all',customDate:'',category:'all',source:'all',currency:'all',sort:'date',exchangeRate:null,onlyFavorites:false,newOnly:false,newIds:new Set(),favorites};
const monthAbbr=date=>new Date(date+'T12:00:00Z').toLocaleDateString('es-UY',{month:'short',timeZone:'UTC'}).replace('.','');
const prettyDay=date=>new Date(date+'T12:00:00Z').toLocaleDateString('es-UY',{weekday:'short',day:'numeric',month:'short',timeZone:'UTC'}).replaceAll('.','');
const fullDay=date=>new Date(date+'T12:00:00Z').toLocaleDateString('es-UY',{weekday:'long',day:'numeric',month:'long',year:'numeric',timeZone:'UTC'});
let detailId=null, toastTimer,installPrompt=null;
const toast=msg=>{const el=$('toast');el.textContent=msg;el.hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>el.hidden=true,2200)};
function safeImage(event){return isSafeUrl(event.image,'image')?event.image:''}
function posterMarkup(event){const img=safeImage(event);return '<div class="poster-fallback"><img src="assets/icon-192.png" alt=""><span>Flyer no disponible</span></div>'+(img?'<img class="event-flyer" src="'+esc(img)+'" alt="Flyer de '+esc(event.title)+'" loading="lazy" referrerpolicy="no-referrer">':'')}
function bindImageFallback(root=document){root.querySelectorAll('img.event-flyer').forEach(img=>{const fail=()=>img.remove();img.addEventListener('error',fail,{once:true});if(img.complete&&img.naturalWidth===0)fail()})}
function priceMarkup(event){const ticket=minTicket(event,state.exchangeRate);if(!ticket)return eventSoldOut(event)?'<span class="price-label">Disponibilidad</span><span class="price-value sold-out">Agotadas</span>':'<span class="price-label">Precio</span><span class="price-value unknown">Consultar precio</span>';const conversion=conversionText(ticket,state.exchangeRate);return '<span class="price-label">'+esc(checkedLabel(event.checkedAt,undefined,event.priceCheckedAt))+'</span><span class="price-value">'+esc(priceText(ticket))+(ticket.amount>0&&ticket.currency==='UYU'?' <span class="currency">UYU</span>':'')+'</span>'+(conversion?'<span class="price-converted">'+esc(conversion)+'</span>':'')+(event.pricePerformance?'<span class="price-note">Para '+esc(prettyDay(event.pricePerformance.date))+' · '+esc(event.pricePerformance.time)+'</span>':'')+(ticket.condition?'<span class="price-note">'+esc(ticket.condition)+'</span>':'')}
function promoMarkup(e){const promos=groupPromos(e);return promos.length?'<span class="promo-badge">'+icon('tag')+' Promos grupales disponibles</span>':''}
function card(e){
  const day=e.date,saved=favorites.has(e.id);
  const dateLabel=(e.dateRange&&e.endDate&&e.endDate!==e.date?prettyDay(e.date)+' – '+prettyDay(e.endDate):prettyDay(e.date)+(e.performanceDates?.length>1?' + '+(e.performanceDates.length-1)+' fechas':''))+' · '+(e.time||'Horario a confirmar');
  return '<article class="event-card"><button type="button" class="poster" data-detail="'+esc(e.id)+'" aria-label="Ver flyer y detalles de '+esc(e.title)+'">'+posterMarkup(e)+'<span class="date-badge"><strong>'+Number(day.slice(-2))+'</strong><small>'+esc(monthAbbr(day))+'</small></span>'+promoMarkup(e)+'</button><button type="button" class="fav '+(saved?'saved':'')+'" data-fav="'+esc(e.id)+'" aria-pressed="'+saved+'" aria-label="'+(saved?'Quitar de favoritos':'Guardar en favoritos')+'">'+icon('heart')+'</button><div class="event-body"><div class="meta-row"><span>'+esc(e.category)+'</span>'+(e.age?'<span class="age">+'+esc(e.age)+'</span>':'')+'<span class="source">'+esc(e.source)+'</span></div><h3 class="event-title"><button type="button" data-detail="'+esc(e.id)+'" class="title-btn">'+esc(e.title)+'</button></h3><div class="event-meta">'+icon('calendar')+'<span>'+esc(dateLabel)+'</span></div><div class="event-meta">'+icon('map')+'<span class="location-text">'+esc(e.venue)+' · '+esc(areaLabel(e))+'</span></div><div class="price-block"><div>'+priceMarkup(e)+'</div><a class="ticket-link" href="'+esc(e.url)+'" target="_blank" rel="noopener noreferrer">Entradas '+icon('arrow')+'</a></div></div></article>';
}
function render(){
 const events=getEvents(catalog.events,state);
 $('resultsTitle').textContent=state.onlyFavorites?'Tus favoritos':state.newOnly?'Eventos nuevos':'Próximos eventos';
 $('counter').textContent=events.length+' '+(events.length===1?'evento':'eventos')+(state.area!=='all'?' en '+state.area:'');
 $('grid').innerHTML=events.map(card).join('');
 bindImageFallback($('grid'));
 $('empty').hidden=events.length!==0;
 $('emptyTitle').textContent=dataError?'No pudimos cargar la cartelera':state.onlyFavorites?'No tenés favoritos con estos filtros':'No hay eventos para estos filtros';
 $('emptyText').textContent=dataError?'Revisá tu conexión y volvé a cargar.':state.onlyFavorites?'Guardá tus próximos planes tocando el corazón de un evento.':'Probá otra ubicación, fecha o categoría. Estamos ampliando la cartelera.';
 $('favCount').hidden=favorites.size===0;$('favCount').textContent=favorites.size;
 $('clearSearch').hidden=!state.query;
 $('exploreBtn').classList.toggle('active',!state.onlyFavorites);$('exploreBtn').setAttribute('aria-pressed',String(!state.onlyFavorites));
 $('favoritesBtn').classList.toggle('active',state.onlyFavorites);$('favoritesBtn').setAttribute('aria-pressed',String(state.onlyFavorites));
 document.querySelectorAll('[data-area]').forEach(b=>{const v=b.dataset.area===state.area;b.classList.toggle('active',v);b.setAttribute('aria-pressed',String(v))});
 document.querySelectorAll('[data-period]').forEach(b=>{const v=b.dataset.period===state.period;b.classList.toggle('active',v);b.setAttribute('aria-pressed',String(v))});
 document.querySelector('.date-custom').classList.toggle('active',state.period==='date');
}
function toggleFavorite(id){
 if(favorites.has(id)){favorites.delete(id);toast('Quitado de favoritos')}else{favorites.add(id);toast('Guardado en favoritos')}
 try{localStorage.setItem('saliste-favorites',JSON.stringify([...favorites]))}catch{}
 render();if(detailId===id&&$('eventDialog').open)renderDetail(id);
}
function renderDetail(id){
 const e=catalog.events.find(e=>e.id===id);if(!e)return;
 const ticket=minTicket(e,state.exchangeRate),saved=favorites.has(id),img=safeImage(e),promos=groupPromos(e);
 const detailDate=e.dateRange&&e.endDate&&e.endDate!==e.date?fullDay(e.date)+' – '+fullDay(e.endDate):e.performanceDates?.length>1?e.performanceDates.map(prettyDay).join(' · '):fullDay(e.date);
 const priceNote=ticket?('Entrada individual pública: '+ticket.name+'. '+(ticket.condition?ticket.condition+'. ':'')+'Última revisión: '+(e.priceCheckedAt?new Date(e.priceCheckedAt).toLocaleString('es-UY',{timeZone:'America/Montevideo'}):e.checkedAt.split('-').reverse().join('/'))+'. Puede variar y no necesariamente incluye cargos.'):(eventSoldOut(e)?'Las entradas públicas verificadas figuran agotadas. Consultá la ticketera por si se liberan cupos.':'No pudimos confirmar un precio individual disponible. Consultá directamente en la ticketera.');
 $('eventDetail').innerHTML='<div class="detail-layout"><div class="detail-image">'+(img?'<img class="event-flyer" src="'+esc(img)+'" alt="Flyer oficial de '+esc(e.title)+'" referrerpolicy="no-referrer">':'<span>Flyer no disponible</span>')+'</div><div class="detail-info"><div class="meta-row"><span>'+esc(e.category)+'</span><span>'+esc(e.source)+'</span></div><h2 id="detailTitle">'+esc(e.title)+'</h2><div class="event-meta">'+icon('calendar')+'<span>'+esc(detailDate)+(e.time?' · '+esc(e.time)+' (hora de Uruguay)':'')+'</span></div><div class="event-meta">'+icon('map')+'<span>'+esc(e.venue)+' · '+esc(areaLabel(e))+'</span></div>'+(e.age?'<div class="event-meta"><span>Edad mínima indicada: +'+esc(e.age)+'</span></div>':'')+(e.notes?'<p class="fineprint">'+esc(e.notes)+'</p>':'')+'<div class="price-panel">'+priceMarkup(e)+'<p>'+esc(priceNote)+'</p>'+(ticket&&state.exchangeRate&&(ticket.currency==='USD'||!minTicket(e))?'<p class="fx-note">'+esc(exchangeLabel())+'. Conversión estimada; tu banco o tarjeta puede aplicar otra cotización.</p>':'')+'</div>'+(promos.length?'<div class="promo-detail"><strong>'+icon('tag')+' Promociones grupales disponibles</strong><ul>'+promos.map(t=>'<li>'+esc(t.name)+'</li>').join('')+'</ul><small>Consultá las condiciones y el precio total en la ticketera.</small></div>':'')+'<div class="detail-actions"><a class="primary" href="'+esc(e.url)+'" target="_blank" rel="noopener noreferrer">Comprar en '+esc(e.source)+' '+icon('arrow')+'</a><a class="secondary" href="'+esc(mapsUrl(e))+'" target="_blank" rel="noopener noreferrer">'+icon('map')+' Ubicación</a><button class="secondary" type="button" data-fav="'+esc(e.id)+'" aria-pressed="'+saved+'">'+icon('heart')+' '+(saved?'Guardado':'Guardar')+'</button><button class="secondary" type="button" data-share="'+esc(e.id)+'">'+icon('share')+' Compartir</button></div><p class="fineprint">Confirmá fecha, ubicación, edad mínima y disponibilidad en la plataforma oficial antes de comprar.</p></div></div>';
 bindImageFallback($('eventDetail'));
}
function openDetail(id){if(!catalog.events.some(e=>e.id===id))return;detailId=id;renderDetail(id);if(!$('eventDialog').open)$('eventDialog').showModal();document.body.classList.add('dialog-open');}
function reset({explore=false}={}){state.query='';state.area='all';state.period='all';state.customDate='';state.category='all';state.source='all';state.currency='all';state.sort='date';if(explore){state.onlyFavorites=false;state.newOnly=false;}$('search').value='';$('customDate').value='';$('category').value='all';$('source').value='all';$('currency').value='all';$('sort').value='date';render();}
$('locs').innerHTML=['all',...AREAS].map(a=>'<button type="button" class="chip" data-area="'+esc(a)+'" aria-pressed="false">'+esc(a==='all'?'Todas las zonas':a)+'</button>').join('');
$('search').addEventListener('input',e=>{state.query=e.target.value;render()});$('clearSearch').onclick=()=>{$('search').value='';state.query='';render();$('search').focus()};
$('customDate').min=addDays(localDay(),-1);$('customDate').addEventListener('change',e=>{state.customDate=e.target.value;state.period=e.target.value?'date':'all';render()});
for(const name of ['category','source','currency','sort']) $(name).addEventListener('change',e=>{state[name]=e.target.value;render()});
$('reset').onclick=()=>reset();$('emptyReset').onclick=()=>{if(dataError){location.reload();return}reset({explore:true})};
$('home').onclick=()=>{reset({explore:true});window.scrollTo({top:0,behavior:'smooth'})};
$('exploreBtn').onclick=()=>{state.onlyFavorites=false;state.newOnly=false;render()};$('favoritesBtn').onclick=()=>{reset();state.onlyFavorites=true;state.newOnly=false;render();$('resultsTitle').scrollIntoView({block:'start',behavior:'smooth'})};
document.addEventListener('click',async e=>{
 const b=e.target.closest('button');if(!b)return;
 if(b.dataset.area){state.area=b.dataset.area;render()}
 if(b.dataset.period){state.period=b.dataset.period;state.customDate='';$('customDate').value='';render()}
 if(b.dataset.detail)openDetail(b.dataset.detail);
 if(b.dataset.fav)toggleFavorite(b.dataset.fav);
 if(b.dataset.share){const e=catalog.events.find(e=>e.id===b.dataset.share);if(!e)return;const url=new URL(location.href);url.search='';url.hash='';url.searchParams.set('evento',e.id);try{if(navigator.share){await navigator.share({title:e.title,text:e.title+' en Saliste',url:url.href});}else if(navigator.clipboard){await navigator.clipboard.writeText(url.href);toast('Enlace copiado')}else{toast('Copiá el enlace desde la barra de direcciones')}}catch(err){if(err.name!=='AbortError')toast('No se pudo compartir')}}
});
function openHistory(){$('historyDialog').showModal();$('historyDialog').querySelector('.history-list').scrollTop=0;document.body.classList.add('dialog-open')}
$('footerUpdates').onclick=openHistory;$('closeHistory').onclick=()=>$('historyDialog').close();
function openAbout(){$('aboutDialog').showModal();document.body.classList.add('dialog-open')}
$('aboutBtn').onclick=openAbout;$('footerAbout').onclick=openAbout;$('closeAbout').onclick=()=>$('aboutDialog').close();$('closeDetail').onclick=()=>$('eventDialog').close();
for(const id of ['eventDialog','aboutDialog','historyDialog']){$(id).addEventListener('click',e=>{if(e.target===$(id))$(id).close()});$(id).addEventListener('close',()=>{document.body.classList.remove('dialog-open');if(id==='eventDialog')detailId=null})}
window.addEventListener('beforeinstallprompt',e=>{e.preventDefault();installPrompt=e;$('installBtn').hidden=false});
$('installBtn').onclick=async()=>{if(!installPrompt)return;await installPrompt.prompt();installPrompt=null;$('installBtn').hidden=true};
window.addEventListener('appinstalled',()=>{$('installBtn').hidden=true;installPrompt=null});
let catalogLoaded=false,refreshing=false;
const liveCatalog='https://raw.githubusercontent.com/Proviuy/saliste/main/events.json';
async function readCatalog(url){
 const r=await fetch(url,{cache:'no-cache',signal:timeoutSignal(12000)});
 if(!r.ok)throw Error(r.status);
 const d=await r.json();
 if(d.schemaVersion!==1||!Array.isArray(d.events)||!d.updatedAt)throw Error('Invalid data');
 return d;
}
function catalogTimestamp(d){return d?.publishedAt||d?.lastAttemptAt||d?.updatedAt||''}
async function refreshCatalog(){
 if(refreshing)return;refreshing=true;
 try{
  let saved=null;
  try{saved=JSON.parse(localStorage.getItem('saliste-live-catalog')||'null')}catch{}
  const [live,local]=await Promise.allSettled([readCatalog(liveCatalog+'?minute='+Math.floor(Date.now()/60000)),readCatalog('events.json')]);
  const candidates=[live.status==='fulfilled'?live.value:null,local.status==='fulfilled'?local.value:null,saved,catalogLoaded?catalog:null].filter(d=>d?.schemaVersion===1&&Array.isArray(d.events)&&d.updatedAt);
  const data=candidates.sort((a,b)=>catalogTimestamp(b).localeCompare(catalogTimestamp(a))||(b.timeZone==='America/Montevideo')-(a.timeZone==='America/Montevideo'))[0];
  if(!data)throw Error('No hay catálogo disponible');
  if(live.status==='fulfilled'&&data===live.value){try{localStorage.setItem('saliste-live-catalog',JSON.stringify(data))}catch{}}
  if(catalogLoaded&&catalogTimestamp(data)===catalogTimestamp(catalog))return;
  const selectedCategory=state.category;
  const firstLoad=!catalogLoaded;
  catalogLoaded=true;dataError=false;
 if(!Array.isArray(data.events))throw Error('Invalid data');
 catalog=normalizeCatalogTimes({...data,events:data.events.filter(e=>e.id&&e.title&&AREAS.includes(e.area)&&isSafeUrl(e.url))});
 updateNewEvents(catalog);
 const categories=[...new Set(catalog.events.map(e=>e.category))].sort((a,b)=>a.localeCompare(b,'es'));
 $('category').innerHTML='<option value="all">Todas las categorías</option>'+categories.map(c=>'<option value="'+esc(c)+'">'+esc(c)+'</option>').join('');
 if(categories.includes(selectedCategory))$('category').value=selectedCategory;else state.category='all';
 $('catalogStatus').hidden=!data.updatedAt;
 let status='Cartelera revisada: '+data.updatedAt.split('-').reverse().join('/')+' · no es disponibilidad en tiempo real';
 if(data.lastAttemptAt){
  const last=new Date(data.lastAttemptAt);
  const time=Number.isNaN(last.getTime())?'':last.toLocaleString('es-UY',{timeZone:'America/Montevideo',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'});
  const pending=Object.entries(data.sources||{}).filter(([,s])=>s.status!=='ok').map(([name])=>name);
  status='Última búsqueda: '+time+' · '+(pending.length?'Revisión parcial: '+pending.join(', '):'Precios sujetos a disponibilidad');
 }
 $('lastUpdate').textContent=status;
 render();
 if(firstLoad){const id=new URLSearchParams(location.search).get('evento');if(id&&catalog.events.some(e=>e.id===id))openDetail(id);}
 }catch(err){console.error(err);if(!catalogLoaded){dataError=true;render()}}
 finally{refreshing=false}
}
function exchangeLabel(){
  return exchange?'BCU: 1 US$ = $ '+new Intl.NumberFormat('es-UY',{maximumFractionDigits:4}).format(exchange.rate)+' UYU · '+exchange.date.split('-').reverse().join('/'):'Cotización no disponible';
}
let exchangeRefreshing=false;
async function refreshExchange(){
  if(exchangeRefreshing)return;exchangeRefreshing=true;
  const parse=async url=>{
    const r=await fetch(url,{cache:'no-cache',signal:timeoutSignal(10000)});
    if(!r.ok)throw Error(r.status);
    const d=await r.json();
    if(!exchangeRate(d))throw Error('Cotización no válida o desactualizada');
    return d;
  };
  try{
    const before=JSON.stringify(exchange), beforeRate=state.exchangeRate;
    let stored=null;
    try{stored=JSON.parse(localStorage.getItem('saliste-exchange')||'null')}catch{}
    // First prefer the freshest published quote, then a saved quote offline.
    const results=await Promise.allSettled([parse('https://raw.githubusercontent.com/Proviuy/saliste/main/exchange.json?minute='+Math.floor(Date.now()/60000)),parse('exchange.json')]);
    const choices=[...results.map(r=>r.status==='fulfilled'?r.value:null),exchange,stored].filter(q=>exchangeRate(q));
    choices.sort((a,b)=>b.date.localeCompare(a.date));
    exchange=choices[0]||null;
    state.exchangeRate=exchangeRate(exchange);
    if(exchange){try{localStorage.setItem('saliste-exchange',JSON.stringify(exchange))}catch{}}
    $('exchangeStatus').hidden=!exchange;
    $('exchangeLabel').textContent=exchangeLabel()+' · referencia';
    $('sort').querySelector('option[value="priceAll"]').disabled=!state.exchangeRate;
    if(!state.exchangeRate&&state.sort==='priceAll'){state.sort='date';$('sort').value='date'}
    if(before!==JSON.stringify(exchange)||beforeRate!==state.exchangeRate){
      if(catalogLoaded){render();if(detailId&&$('eventDialog').open)renderDetail(detailId)}
    }
  }finally{exchangeRefreshing=false}
}
refreshExchange();
refreshCatalog();
setInterval(()=>{if(!document.hidden){refreshCatalog();refreshExchange()}},5*60*1000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden){refreshCatalog();refreshExchange()}});
if('serviceWorker' in navigator&&location.protocol!=='file:')navigator.serviceWorker.register('sw.js?v=13',{updateViaCache:'none'}).catch(()=>{});
let seenEvents=null;
try{seenEvents=JSON.parse(localStorage.getItem('saliste-seen-events')||'null')}catch{}
function storeSeen(){
  try{localStorage.setItem('saliste-seen-events',JSON.stringify(seenEvents))}catch{}
}
function updateNewEvents(data){
  const upcoming=getEvents(data.events,{query:'',area:'all',category:'all',source:'all',currency:'all',period:'all',sort:'date'});
  seenEvents=newEventState(seenEvents,upcoming,catalogTimestamp(data));
  storeSeen();
  const available=new Set(upcoming.map(e=>e.id));
  state.newIds=new Set(seenEvents.pending.filter(id=>available.has(id)));
  showNotice();
}
function showNotice(){
  const n=state.newIds.size;
  $('newEventsNotice').hidden=!n;
  $('newEventsTitle').textContent=n===1?'¡Hay un evento nuevo!':'¡Hay '+n+' eventos nuevos!';
  if(!n)state.newOnly=false;
}
$('showNewEvents').onclick=()=>{
  reset({explore:true});
  state.newOnly=true;render();
  $('resultsTitle').scrollIntoView({block:'start',behavior:'smooth'});
};
$('dismissNewEvents').onclick=()=>{
  if(seenEvents){seenEvents.pending=[];storeSeen()}
  state.newIds.clear();showNotice();render();
};
let latestBuild=null,remindAfter=0,checkingVersion=false;
function showUpdate(){
  if(!latestBuild||latestBuild.build<=APP_BUILD||Date.now()<remindAfter||document.hidden)return;
  if(document.querySelector('dialog[open]'))return;
  $('updateMessage').textContent='Actualizá Saliste para tener las últimas mejoras.'+(latestBuild.message?' '+latestBuild.message:'');
  $('updateDialog').showModal();document.body.classList.add('dialog-open');
}
async function checkVersion(){
  if(document.hidden||checkingVersion)return;
  checkingVersion=true;
  try{
    const r=await fetch('version.json?check='+Date.now(),{cache:'no-store',signal:timeoutSignal(10000)});
    if(!r.ok)return;
    const info=await r.json();
    if(Number.isInteger(info.build)&&info.build>APP_BUILD){latestBuild=info;showUpdate()}
  }catch{}finally{checkingVersion=false}
}
$('laterUpdate').onclick=()=>$('updateDialog').close();
$('updateDialog').addEventListener('close',()=>{
  remindAfter=Date.now()+10*60*1000;
  document.body.classList.remove('dialog-open');
});
$('applyUpdate').onclick=async()=>{
  if(!latestBuild)return;
  const b=$('applyUpdate');b.disabled=true;b.textContent='Actualizando…';
  try{
    if('serviceWorker' in navigator){
      const reg=await navigator.serviceWorker.getRegistration();
      if(reg){await reg.update().catch(()=>{});reg.waiting?.postMessage({type:'SKIP_WAITING'})}
    }
  }catch{}
  const url=new URL(location.href);
  url.searchParams.set('v',String(latestBuild.build));
  location.replace(url.href);
};
for(const id of ['eventDialog','aboutDialog','historyDialog'])$(id).addEventListener('close',showUpdate);
setInterval(checkVersion,30000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)checkVersion()});
window.addEventListener('focus',checkVersion);
checkVersion();
