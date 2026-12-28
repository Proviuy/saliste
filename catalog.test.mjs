import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {minTicket,localDay,getEvents,matchPeriod,AREAS,isSafeUrl,groupPromos,eventSoldOut,normalizeCatalogTimes,newEventState,areaLabel,mapsUrl,exchangeRate,priceInUYU,conversionText} from './catalog.mjs';
const t=(name,amount,options={})=>({name,amount,currency:'UYU',status:'available',public:true,minQuantity:1,...options});
test('ignora agotadas, puntos, códigos, packs y canjes',()=>{const e={tickets:[t('Primera tanda',20,{status:'sold_out'}),t('Canje Santander',0),t('Cortesía',0),t('Promo 2x1',10,{minQuantity:2}),t('Entrada con código',15),t('Entrada general',900),t('VIP',1200)]};assert.equal(minTicket(e).amount,900)});
test('cero no significa gratis salvo validación pública explícita',()=>{assert.equal(minTicket({tickets:[t('Sin verificar',0)]}),null);assert.equal(minTicket({tickets:[t('Acceso libre',0,{freeForAll:true})]}).amount,0)});
test('no compara importes de monedas distintas sin cotización',()=>{assert.equal(minTicket({tickets:[t('General',300),t('General USD',20,{currency:'USD'})]}),null)});
test('fecha local Uruguay se calcula independientemente del dispositivo',()=>{assert.equal(localDay(new Date('2026-12-25T01:00:00Z')),'2026-12-24')});
test('fiesta que cruza medianoche aparece ambos días',()=>{const e={date:'2027-01-01',nightDate:'2026-12-31'};assert.equal(matchPeriod(e,'today','2026-12-31'),true);assert.equal(matchPeriod(e,'today','2027-01-01'),true)});
test('catálogo válido y URLs oficiales',()=>{const data=JSON.parse(readFileSync(new URL('./events.json',import.meta.url),'utf8'));assert.equal(data.schemaVersion,1);assert(Array.isArray(data.events));assert.equal(new Set(data.events.map(e=>e.id)).size,data.events.length);for(const e of data.events){assert(AREAS.includes(e.area));assert(isSafeUrl(e.url));assert(!e.image||isSafeUrl(e.image,'image'));assert(e.checkedAt);assert.match(e.date,/^\d{4}-\d{2}-\d{2}$/);assert(e.tickets==null||Array.isArray(e.tickets));}});
test('promos públicas sobre el flyer, sin canjes, parking, promociones agotadas ni futuras',()=>{const e={tickets:[t('3x2 General',200,{minQuantity:3}),t('2x1 agotado',100,{status:'sold_out'}),t('2x1 Club El Pais',80),t('Pack Santander',0),t('3x2 futura',90,{status:'upcoming'}),t('Ticket Parking',10),t('General',400)]};assert.equal(groupPromos(e).length,1);assert.equal(minTicket(e).amount,400)});
test('agotado solo si todas las entradas públicas están agotadas',()=>{assert(eventSoldOut({tickets:[t('General',100,{status:'sold_out'})]}));assert(!eventSoldOut({tickets:[t('General',100,{status:'sold_out'}),t('VIP',200,{status:'available'})]}));assert(!eventSoldOut({tickets:[]}))});

test('normaliza cache anterior de Entraste sin doble conversión ni modificar RedTickets',()=>{
 const old={events:[{id:'a',source:'Entraste',date:'2027-01-02',time:'02:59',nightDate:'2027-01-01',category:'Fiesta'},{id:'b',source:'RedTickets',date:'2027-01-02',time:'23:59'}]};
 const normalized=normalizeCatalogTimes(old);
 assert.equal(normalized.events[0].date,'2027-01-01');
 assert.equal(normalized.events[0].time,'23:59');
 assert.equal(normalized.events[0].nightDate,undefined);
 assert.equal(normalized.events[1].time,'23:59');
 assert.deepEqual(normalizeCatalogTimes(normalized),normalized);
});
test('avisos al abrir: no avisa primera vez ni por cambios de precio, conserva nuevos hasta descartar',()=>{
 const events=[{id:'a'},{id:'b'}];
 const initial=newEventState(null,events,'2026-12-24T01:00:00-03:00');
 assert.deepEqual(initial.pending,[]);
 const updated=newEventState(initial,[{id:'a',price:20},{id:'b'},{id:'c'}],'2026-12-24T02:00:00-03:00');
 assert.deepEqual(updated.pending,['c']);
 assert.deepEqual(newEventState(updated,[{id:'a'},{id:'b'},{id:'c'}],'2026-12-24T03:00:00-03:00').pending,['c']);
 const dismissed={...updated,pending:[]};
 assert.deepEqual(newEventState(dismissed,[{id:'a'},{id:'c'}],'2026-12-24T03:00:00-03:00').pending,[]);
 assert.deepEqual(newEventState(dismissed,events,'2026-12-24T00:00:00-03:00'),dismissed);
});
test('la versión publicada coincide con los recursos que invalidan caché',()=>{
  const read=p=>readFileSync(new URL(p,import.meta.url),'utf8');
  const build=JSON.parse(read('./version.json')).build;
  assert(Number.isInteger(build));
  assert(read('./index.html').includes('app.mjs?v='+build));
  assert(read('./index.html').includes('style.css?v='+build));
  assert(read('./app.mjs').includes('APP_BUILD='+build+';'));
  assert(read('./app.mjs').includes('catalog.mjs?v='+build));
  assert(read('./app.mjs').includes('sw.js?v='+build));
  assert(read('./sw.js').includes('saliste-v'+build));
  assert(read('./.github/workflows/refresh-events.yml').includes('version.json'));
});

test('Piriápolis, fechas múltiples y promociones x2 no alteran el precio individual',()=>{
 assert(AREAS.includes('Piriápolis'));
 assert.equal(minTicket({tickets:[t('General x2',27.5,{currency:'USD'}),t('General',45,{currency:'USD'})]}).amount,45);
 assert.equal(minTicket({tickets:[t('Pack 2 fechas c/u',70,{currency:'USD'}),t('Primer lote',80,{currency:'USD'})]}).amount,80);
 assert.equal(groupPromos({tickets:[t('Pack 2 fechas',70)]}).length,0);
 assert(matchPeriod({date:'2026-12-31',endDate:'2027-01-01',dateRange:true},'today','2027-01-01'));
 assert(isSafeUrl('https://www.passline.com/imagenes/eventos/123-rec.jpg','image'));
});

test('chacra cercana aparece en el filtro de la localidad y abre su pin real',()=>{
  const e={id:'demo',title:'Fiesta de prueba',venue:'Chacra sin nombre',area:'Balneario Buenos Aires',date:'2027-01-01',locationApproximate:true,coordinates:{lat:-34.87661,lon:-54.76581},tickets:[]};
  const state={query:'',area:'Balneario Buenos Aires',period:'all',category:'all',source:'all',currency:'all',sort:'date'};
  assert.equal(getEvents([e],state,'2026-12-24').length,1);
  assert.equal(areaLabel(e),'Cerca de Balneario Buenos Aires');
  assert.equal(new URL(mapsUrl(e)).searchParams.get('query'),'-34.87661,-54.76581');
  assert.equal(areaLabel({...e,locationApproximate:false}),'Balneario Buenos Aires');
  assert.match(new URL(mapsUrl({...e,coordinates:null})).searchParams.get('query'),/Chacra sin nombre/);
});

test('cotización fechada: acepta el cierre de BCU y rechaza datos vencidos, futuros o inválidos',()=>{
  const quote=JSON.parse(readFileSync(new URL('./exchange.json',import.meta.url),'utf8'));
  assert.equal(exchangeRate(quote,quote.date),quote.rate);
  const sample={base:'USD',quote:'UYU',source:'BCU',date:'2026-12-23',rate:41.363};
  assert.equal(exchangeRate(sample,'2026-12-24'),41.363);
  assert.equal(exchangeRate(sample,'2026-12-27'),41.363);
  assert.equal(exchangeRate(sample,'2027-01-01'),null);
  assert.equal(exchangeRate(sample,'2026-12-22'),null);
  assert.equal(exchangeRate({...sample,rate:0},'2026-12-24'),null);
  assert.equal(exchangeRate({...sample,quote:'ARS'},'2026-12-24'),null);
});
test('conversión estimada y comparación respetan el importe original y las restricciones',()=>{
  const usd=t('General',32,{currency:'USD'});
  assert.equal(priceInUYU(usd,41.363),1323.616);
  assert.match(conversionText(usd,41.363),/^≈ \$ [\d.,]+ UYU$/);
  assert.equal(conversionText(usd,null),'');
  assert.equal(conversionText(t('General',1000),41.363),'');
  const mixed={tickets:[t('General',1500),usd,t('Puntos Santander',0,{freeForAll:true}),t('Preventa',10,{currency:'USD',status:'sold_out'}),t('Promo grupal',15,{currency:'USD',minQuantity:2})]};
  assert.equal(minTicket(mixed,41.363),usd);
  assert.equal(minTicket(mixed,50).amount,1500);
  assert.equal(minTicket(mixed),null);
});
test('ordena entradas de distintas monedas por su equivalente en pesos',()=>{
  const common={date:'2027-01-01',time:'23:59',area:'Maldonado',category:'Fiesta',source:'RedTickets'};
  const events=[{...common,id:'usd',title:'Dólares',tickets:[t('General',32,{currency:'USD'})]},{...common,id:'uyu',title:'Pesos',tickets:[t('General',1400)]},{...common,id:'unknown',title:'Sin precio',tickets:[]}];
  const state={query:'',area:'all',period:'all',category:'all',source:'all',currency:'all',sort:'priceAll',exchangeRate:41.363};
  assert.deepEqual(getEvents(events,state,'2026-12-24').map(e=>e.id),['usd','uyu','unknown']);
  assert.deepEqual(getEvents(events,{...state,exchangeRate:50},'2026-12-24').map(e=>e.id),['uyu','usd','unknown']);
});


test('CobraTicket: fuente, flyer, precio en USD y filtros funcionan',()=>{
 const e={id:'cobraticket-468751',title:'Meller Open Bar',source:'CobraTicket',date:'2027-01-05',time:'23:30',area:'La Barra',category:'Fiesta',venue:'Casablanca',tickets:[t('Lote 2',null,{currency:null,status:'sold_out'}),t('Canje Itaú',0),t('Lote 3 Silver +25',115,{currency:'USD'}),t('Lote 3 Club +28',125,{currency:'USD'})]};
 assert(isSafeUrl('https://cobraticket.uy/e/meller-open-bar-50127-468751'));
 assert(isSafeUrl('https://www.cobraticket.uy/e/meller-open-bar-50127-468751'));
 assert(isSafeUrl('https://img.cobraticket.uy/bv7thhOxkr6Kwm02KYUgn.jpg','image'));
 assert(!isSafeUrl('https://cobraticket.uy.example/e/fake'));
 assert.equal(minTicket(e).amount,115);
 assert.equal(getEvents([e],{source:'CobraTicket',query:'meller',area:'all',category:'all',period:'all',currency:'all',sort:'date'},'2026-12-28').length,1);
});

test('grupos de diez no compiten con el precio individual',()=>{
 const e={tickets:[t('Amigos x10 - c/u',1512),t('General',3300)]};
 assert.equal(minTicket(e).amount,3300);
 assert.equal(groupPromos(e).length,1);
});
test('el historial tiene un botón al final, versión coherente y entradas anteriores',()=>{
 const html=readFileSync(new URL('./index.html',import.meta.url),'utf8');
 const app=readFileSync(new URL('./app.mjs',import.meta.url),'utf8');
 const sw=readFileSync(new URL('./sw.js',import.meta.url),'utf8');
 const version=JSON.parse(readFileSync(new URL('./version.json',import.meta.url),'utf8'));
 assert.match(html,/<footer[\s\S]*id="footerUpdates"[^>]*>Actualizaciones<\/button>[\s\S]*<\/footer>/);
 assert.match(html,/<div class="footer-links">[\s\S]*id="footerAbout"[\s\S]*>GitHub<\/a><button[^>]*id="footerUpdates"/);
 assert.match(html,/<dialog id="historyDialog"[\s\S]*Primera versión/);
 assert.match(html,new RegExp('Versión '+version.version.replaceAll('.','\\.')+' '));
 assert.match(app,new RegExp('APP_BUILD='+version.build+';'));
 assert.match(sw,new RegExp('saliste-v'+version.build));
 assert.match(app,/'footerUpdates'\)\.onclick=openHistory/);
 assert.match(app,/'closeHistory'\)\.onclick=/);
 assert.match(html,/<style id="historyStyles">[\s\S]*#historyDialog\[open\]\{display:flex;flex-direction:column\}/);
 assert.match(html,/class="history-entry history-latest"/);
});
