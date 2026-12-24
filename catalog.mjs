export const AREAS=['Punta del Este','Maldonado','La Barra','Manantiales','Balneario Buenos Aires','José Ignacio'];
export const SOURCES=['Entraste','Passline','RedTickets'];
export const TZ='America/Montevideo';
export function localDay(date=new Date()) {
  const parts=Object.fromEntries(new Intl.DateTimeFormat('en-CA',{timeZone:TZ,year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(date).map(p=>[p.type,p.value]));
  return parts.year+'-'+parts.month+'-'+parts.day;
}
export function addDays(day,n){const d=new Date(day+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10)}
export function normalize(s=''){return String(s).normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().trim()}
export function minTicket(event) {
  if(!Array.isArray(event.tickets))return null;
  const eligible=event.tickets.filter(t=>{
    const text=normalize([t.name,t.condition,t.description].filter(Boolean).join(' '));
    const special=/(\bcanje\b|\bpuntos\b|santander|itau|\bcortesia\b|\binvitacion\b|\bcodigo\b|\bcupon\b|\bclientes?\b|\bexclusiv[oa]s? para socios\b|\bmesa\b|\bpack\b|\bcombo\b|\bgrupal\b|\bdoble\b|\bpareja\b|\bduo\b|\bpara [2-9] personas\b|[2345]\s*x\s*[1234])/.test(text);
    return t.status==='available'&&t.public===true&&!special&&Number.isFinite(t.amount)&&t.amount>=0&&['UYU','USD'].includes(t.currency)&&(t.minQuantity??1)===1&&(t.amount!==0||t.freeForAll===true);
  });
  // Never compare numbers in different currencies without an exchange rate.
  const currencies=new Set(eligible.map(t=>t.currency));
  if(currencies.size>1)return null;
  return eligible.sort((a,b)=>a.amount-b.amount)[0]||null;
}
export function isUpcoming(event,day=localDay()){return (event.endDate||event.date)>=day}
export function eventDay(event){return event.nightDate||event.date}
export function matchPeriod(event,period,day=localDay(),custom=''){
  const dates=[eventDay(event),event.date];
  if(period==='all')return true;
  if(period==='today')return dates.includes(day);
  if(period==='date')return !!custom&&dates.includes(custom);
  if(period==='week')return dates.some(d=>d>=day&&d<=addDays(day,6));
  if(period==='weekend'){
    const dow=new Date(day+'T12:00:00Z').getUTCDay();
    const start=dow===0?addDays(day,-2):dow===6?addDays(day,-1):addDays(day,5-dow);
    return dates.some(d=>d>=start&&d<=addDays(start,2));
  }
  return true;
}
export function getEvents(events,state,day=localDay()){
  const q=normalize(state.query); 
  return events.filter(event=>{
    if(!isUpcoming(event,day))return false;
    if(state.onlyFavorites&&!state.favorites.has(event.id))return false;
    if(state.area!=='all'&&event.area!==state.area&&!event.nearby?.includes(state.area))return false;
    if(state.category!=='all'&&state.category!==event.category)return false;
    if(state.source!=='all'&&state.source!==event.source)return false;
    if(!matchPeriod(event,state.period,day,state.customDate))return false;
    if(q&&!normalize([event.title,event.venue,event.area,event.category,event.source,...(event.nearby||[])].join(' ')).includes(q))return false;
    const price=minTicket(event);
    if(state.currency==='free'&&price?.amount!==0)return false;
    if(state.currency==='unknown'&&price)return false;
    if(['UYU','USD'].includes(state.currency)&&price?.currency!==state.currency)return false;
    return true;
  }).sort((a,b)=>{
    if(state.sort==='name')return a.title.localeCompare(b.title,'es');
    if(state.sort==='priceUYU'||state.sort==='priceUSD'){
      const c=state.sort.slice(5);const x=minTicket(a),y=minTicket(b);
      const av=x?.currency===c?x.amount:Infinity,bv=y?.currency===c?y.amount:Infinity;
      if(av!==bv)return av-bv;
    }
    return (eventDay(a)+a.time).localeCompare(eventDay(b)+b.time)||a.title.localeCompare(b.title,'es');
  });
}
export function priceText(ticket){if(!ticket)return 'Consultar precio';if(ticket.amount===0)return 'Gratis';return (ticket.currency==='USD'?'US$ ':'$ ')+new Intl.NumberFormat('es-UY',{maximumFractionDigits:2}).format(ticket.amount)}
export function checkedLabel(date,day=localDay(),timestamp){if(timestamp){const age=Date.now()-new Date(timestamp).getTime();return age>=0&&age<90*60*1000?'Desde':'Último precio'}return date===day?'Desde':'Último precio'}
export function isSafeUrl(raw,kind='ticket'){
  try{const u=new URL(raw);if(u.protocol!=='https:')return false;
    const allowed=kind==='image'?['files.redtickets.uy','imagenes.passline.com','storage.googleapis.com','app.entraste.com']:['redtickets.uy','www.redtickets.uy','boleteria.redtickets.uy','www.passline.com','passline.com','app.entraste.com'];return allowed.includes(u.hostname)
  }catch{return false}
}
