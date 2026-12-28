export const AREAS=['Punta del Este','Maldonado','La Barra','Manantiales','Balneario Buenos Aires','José Ignacio','Piriápolis'];
export const SOURCES=['CobraTicket','Entraste','Passline','RedTickets'];
export const TZ='America/Montevideo';
export const areaLabel=e=>e.locationApproximate===true?'Cerca de '+e.area:e.area;
export function mapsUrl(e){
  const {lat,lon}=e.coordinates||{};
  const valid=Number.isFinite(lat)&&Number.isFinite(lon)&&lat>=-90&&lat<=90&&lon>=-180&&lon<=180&&(lat!==0||lon!==0);
  const query=valid?lat+','+lon:e.venue+', '+e.area+', Maldonado, Uruguay';
  return 'https://www.google.com/maps/search/?api=1&query='+encodeURIComponent(query);
}
export function localDay(date=new Date()) {
  const parts=Object.fromEntries(new Intl.DateTimeFormat('en-CA',{timeZone:TZ,year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(date).map(p=>[p.type,p.value]));
  return parts.year+'-'+parts.month+'-'+parts.day;
}
export function addDays(day,n){const d=new Date(day+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10)}
export function normalize(s=''){return String(s).normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().trim()}
const restricted=/\b(canje|puntos|santander|itau|invitacion|codigo|cupon|socios?|clientes?|club el pais|la diaria|members?|millas|cortesia|parking|estacionamiento|guardarropa|locker|consumicion extra|after party add.on)\b/;
const groupPattern=/\b(?:[2-9]|[1-9][0-9]+)\s*[x×]\s*[1-9]\b|\b(grupal|grupo|doble|duo|pareja|pack|combo|mesa)\b|(?:para|ingreso de|incluye)\s+(?:[2-9]|[1-9][0-9]+)\s+personas|\b[x×]\s*(?:[2-9]|[1-9][0-9]+)\b/;
const ticketText=t=>normalize([t.name,t.condition,t.description].filter(Boolean).join(' '));
export function isMultiDatePack(t){return t.multiDatePack===true||/\b(?:pack|abono|combo)\b.*\b(?:fechas|noches|dias|jornadas)\b/.test(ticketText(t))}
export function isGroupTicket(t){return !isMultiDatePack(t)&&(t.groupPromo===true||(t.minQuantity??1)>1||groupPattern.test(ticketText(t)))}
export function groupPromos(e){
  return (e.tickets||[]).filter(t=>t.status==='available'&&t.public===true&&isGroupTicket(t)&&!restricted.test(ticketText(t)));
}
export function eventSoldOut(e){
  if(e.pricePerformance)return false; // A sold-out function need not mean every date is sold out.
  if(e.availability==='sold_out')return true;
  const publicTickets=(e.tickets||[]).filter(t=>!restricted.test(ticketText(t))&&(t.public===true||isGroupTicket(t)));
  return publicTickets.length>0&&publicTickets.every(t=>t.status==='sold_out');
}
export function exchangeRate(quote,day=localDay()) {
  if(quote?.base!=='USD'||quote?.quote!=='UYU'||quote?.source!=='BCU'||!Number.isFinite(quote.rate)||quote.rate<=0||quote.rate>=10000||typeof quote.date!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(quote.date))return null;
  const parsed=new Date(quote.date+'T12:00:00Z');
  if(!Number.isFinite(parsed.getTime())||parsed.toISOString().slice(0,10)!==quote.date||quote.date>day||quote.date<addDays(day,-7))return null;
  return quote.rate;
}
export function priceInUYU(ticket,rate=null) {
  if(!ticket||!Number.isFinite(ticket.amount)||ticket.amount<0)return null;
  if(ticket.currency==='UYU')return ticket.amount;
  if(ticket.currency==='USD'&&Number.isFinite(rate)&&rate>0)return ticket.amount*rate;
  return null;
}
export function conversionText(ticket,rate) {
  if(ticket?.currency!=='USD'||ticket.amount<=0)return '';
  const amount=priceInUYU(ticket,rate);
  return amount===null?'':'≈ '+priceText({amount:Math.round(amount),currency:'UYU'})+' UYU';
}
export function minTicket(event,rate=null) {
  if(!Array.isArray(event.tickets))return null;
  const eligible=event.tickets.filter(t=>t.status==='available'&&t.public===true&&!restricted.test(ticketText(t))&&!isGroupTicket(t)&&!isMultiDatePack(t)&&Number.isFinite(t.amount)&&t.amount>=0&&['UYU','USD'].includes(t.currency)&&(t.amount!==0||t.freeForAll===true));
  // Never compare numbers in different currencies without an exchange rate.
  const currencies=new Set(eligible.map(t=>t.currency));
  if(currencies.size>1){
    if(!Number.isFinite(rate)||rate<=0)return null;
    return eligible.sort((a,b)=>priceInUYU(a,rate)-priceInUYU(b,rate))[0]||null;
  }
  return eligible.sort((a,b)=>a.amount-b.amount)[0]||null;
}
export function isUpcoming(event,day=localDay()){if(event.endAt&&day===localDay()&&Date.parse(event.endAt)<=Date.now())return false;return (event.endDate||event.date)>=day}
export function eventDay(event){return event.nightDate||event.date}
export function matchPeriod(event,period,day=localDay(),custom=''){
  const dates=[eventDay(event),event.date,...(event.performanceDates||[])];
  const within=(start,end)=>dates.some(d=>d>=start&&d<=end)||(event.dateRange===true&&event.date<=end&&(event.endDate||event.date)>=start);
  if(period==='all')return true;
  if(period==='today')return within(day,day);
  if(period==='date')return !!custom&&within(custom,custom);
  if(period==='week')return within(day,addDays(day,6));
  if(period==='weekend'){
    const dow=new Date(day+'T12:00:00Z').getUTCDay();
    const start=dow===0?addDays(day,-2):dow===6?addDays(day,-1):addDays(day,5-dow);
    return within(start,addDays(start,2));
  }
  return true;
}
export function getEvents(events,state,day=localDay()){
  const q=normalize(state.query); 
  return events.filter(event=>{
    if(!isUpcoming(event,day))return false;
    if(state.onlyFavorites&&!state.favorites.has(event.id))return false;
    if(state.newOnly&&!state.newIds?.has(event.id))return false;
    if(state.area!=='all'&&event.area!==state.area&&!event.nearby?.includes(state.area))return false;
    if(state.category!=='all'&&state.category!==event.category)return false;
    if(state.source!=='all'&&state.source!==event.source)return false;
    if(!matchPeriod(event,state.period,day,state.customDate))return false;
    if(q&&!normalize([event.title,event.venue,event.area,event.category,event.source,...(event.nearby||[])].join(' ')).includes(q))return false;
    const price=minTicket(event,state.exchangeRate);
    if(state.currency==='free'&&price?.amount!==0)return false;
    if(state.currency==='unknown'&&price)return false;
    if(['UYU','USD'].includes(state.currency)&&price?.currency!==state.currency)return false;
    return true;
  }).sort((a,b)=>{
    if(state.sort==='name')return a.title.localeCompare(b.title,'es');
    if(state.sort==='priceAll'&&Number.isFinite(state.exchangeRate)&&state.exchangeRate>0){
      const av=priceInUYU(minTicket(a,state.exchangeRate),state.exchangeRate)??Infinity,bv=priceInUYU(minTicket(b,state.exchangeRate),state.exchangeRate)??Infinity;
      if(av!==bv)return av-bv;
    }
    if(state.sort==='priceUYU'||state.sort==='priceUSD'){
      const c=state.sort.slice(5);const x=minTicket(a,state.exchangeRate),y=minTicket(b,state.exchangeRate);
      const av=x?.currency===c?x.amount:Infinity,bv=y?.currency===c?y.amount:Infinity;
      if(av!==bv)return av-bv;
    }
    return (a.date+a.time).localeCompare(b.date+b.time)||a.title.localeCompare(b.title,'es');
  });
}
export function priceText(ticket){if(!ticket)return 'Consultar precio';if(ticket.amount===0)return 'Gratis';return (ticket.currency==='USD'?'US$ ':'$ ')+new Intl.NumberFormat('es-UY',{maximumFractionDigits:2}).format(ticket.amount)}
export function checkedLabel(date,day=localDay(),timestamp){if(timestamp){const age=Date.now()-new Date(timestamp).getTime();return age>=0&&age<90*60*1000?'Desde':'Último precio'}return date===day?'Desde':'Último precio'}
export function isSafeUrl(raw,kind='ticket'){
  try{const u=new URL(raw);if(u.protocol!=='https:')return false;
    const allowed=kind==='image'?['files.redtickets.uy','imagenes.passline.com','storage.googleapis.com','app.entraste.com','img.cobraticket.uy','storage.cobraticket.uy']:['redtickets.uy','www.redtickets.uy','boleteria.redtickets.uy','www.passline.com','passline.com','app.entraste.com','cobraticket.uy','www.cobraticket.uy'];return allowed.includes(u.hostname)||(kind==='image'&&['www.passline.com','passline.com'].includes(u.hostname)&&u.pathname.startsWith('/imagenes/eventos/'))
  }catch{return false}
}

// Cached v4 catalogs used Entraste UTC wall-clock values. Normalize without
// changing IDs; newer catalogs carry an explicit local time zone per event.
export function normalizeCatalogTimes(data) {
  const events=data.events.map(e=>{
    if(e.timeZone===TZ)return e;
    const local={...e,timeZone:TZ};
    if(e.source==='Entraste'&&/^\d{2}:\d{2}$/.test(e.time||'')){
      const instant=new Date(e.date+'T'+e.time+':00Z');
      if(!Number.isNaN(instant.getTime())){
        local.date=localDay(instant);
        local.time=new Intl.DateTimeFormat('en-GB',{timeZone:TZ,hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(instant);
        delete local.nightDate;
        if(local.time<'06:00'&&['Fiesta','Electrónica'].includes(e.category))local.nightDate=addDays(local.date,-1);
        if(e.endAt){
          const end=new Date(e.endAt.slice(0,19)+'Z');
          if(!Number.isNaN(end.getTime())){local.endAt=end.toISOString();local.endDate=localDay(end)}
        }else if(e.endDate===e.date)local.endDate=local.date;
      }
    }
    return local;
  });
  return {...data,timeZone:TZ,events};
}
// A first visit establishes a baseline. Only unfamiliar event IDs from a
// newer catalog produce an alert, not ticket/price changes or time corrections.
export function newEventState(previous,events,stamp){
  const ids=events.map(e=>e.id);
  const currentIds=new Set(ids);
  const prior=previous&&Array.isArray(previous.known)&&Array.isArray(previous.pending)?previous:null;
  if(!prior)return {known:ids,pending:[],stamp};
  if(prior.stamp&&stamp<prior.stamp)return prior;
  const known=new Set(prior.known);
  const pending=new Set(prior.pending.filter(id=>currentIds.has(id)));
  for(const id of ids)if(!known.has(id)){known.add(id);pending.add(id)}
  return {known:[...known],pending:[...pending],stamp};
}
