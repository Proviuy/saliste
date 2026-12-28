import datetime as dt
import json
import unittest
from unittest.mock import patch, Mock
from refresh import *

NOW=dt.datetime(2026,12,24,12,tzinfo=ZONE)
class TestRefresh(unittest.TestCase):
    def test_cobra_listing_ignores_history_and_promoter_aliases(self):
        root=SOURCES["CobraTicket"]["root"]
        doc=parse_doc('<html><a href="/e/meller-open-bar-50127-468751"><time>05</time></a><a href="https://www.cobraticket.uy/e/meller-open-bar-50127-468751/fiestas-punta-194775"><time>05</time></a><a href="https://evil.example/e/meller-468751"><time>05</time></a><h2>Eventos pasados</h2><a href="/e/past-123456"><time>27</time></a></html>')
        self.assertEqual(cobra_listing(doc,root),["https://cobraticket.uy/e/meller-open-bar-50127-468751"])
        self.assertEqual(event_key({"source":"CobraTicket","url":"https://cobraticket.uy/e/new-slug-468751"}),("CobraTicket","468751"))
    @staticmethod
    def cobra_fixture(title="Meller Open Bar - 5.01.27",extra="",location="La Barra, Maldonado",timestamp="2027-01-05 23:30:00"):
        return f"""<html><head><meta property="og:title" content="{title}"><meta property="og:locale" content="es_UY"><meta property="og:image" content="https://img.cobraticket.uy/example.jpg"></head>
        <h1>{title}</h1><p>Categoría</p><p>Fiestas</p><p>Edad</p><p>+25 años</p>
        <h3><time datetime="{timestamp}">05 enero, 2027</time></h3><h3><time datetime="{timestamp}">23:30</time></h3>
        <div><div><svg class="icon icon-tabler icon-tabler-map-pin"></svg></div><div><p>Casablanca by Cipriani</p><p>Ruta 10, Parada 48</p><p>{location}</p></div></div>
        {extra}</html>"""
    def test_cobra_ticket_price_modal(self):
        def card(name,price="",badge="",plus=False,description=""):
            text=f'<p><small>{price.split(" ",1)[0]}</small> {price.split(" ",1)[1]}</p>' if price else ""
            return f'<div class="w-full group"><div class="flex"><div><h3>Meller Silver +25</h3><h3 class="text-md font-semibold">{name}</h3>{text}</div><div>{"<button>+</button>" if plus else ""}<div class="rounded-full text-xs">{badge}</div></div></div><div><p>{description}</p></div></div>'
        modal='<h3>Tu compra</h3>'+card("Lote 3 Silver +25","U$S 115",plus=True,description="POCA DISPONIBILIDAD - PRÓXIMAMENTE LOTE 4")+card("Lote 3 Club +28","U$S 125",plus=True)+card("Lote 2","",badge="Agotadas")+card("Lote 4","",badge="Próximamente")+card("Canje millas Itaú","$ 0",plus=True)+card("Combo x2","U$S 60",plus=True)
        doc=parse_doc(self.cobra_fixture(extra=modal+'<a href="https://www.google.com/maps/dir/?api=1&amp;destination=-34.9119982233,-54.8437523498">Mapa</a>'))
        e=parse_cobra(doc,"https://cobraticket.uy/e/meller-open-bar-50127-468751",NOW,None)
        self.assertEqual((e["id"],e["date"],e["time"],e["area"],e["age"],e["category"]),("cobraticket-468751","2027-01-05","23:30","La Barra",25,"Fiesta"))
        self.assertEqual(e["coordinates"]["lat"],-34.9119982233)
        eligible=[t["amount"] for t in e["tickets"] if t["public"] and t["status"]=="available" and t["minQuantity"]==1]
        self.assertEqual(eligible,[115,125])
        self.assertEqual(e["tickets"][0]["currency"],"USD")
        self.assertEqual(e["tickets"][2]["status"],"sold_out")
        self.assertIsNone(e["tickets"][2]["amount"])
        self.assertEqual(e["tickets"][3]["status"],"upcoming")
        self.assertFalse(e["tickets"][4]["public"])
        self.assertTrue(e["tickets"][5]["groupPromo"])
        # No modal, no newly verified price; retain the last verified tickets.
        b=parse_cobra(parse_doc(self.cobra_fixture()),e["url"],NOW+dt.timedelta(hours=1),e)
        self.assertEqual(b["tickets"],e["tickets"]);self.assertEqual(b["priceCheckedAt"],e["priceCheckedAt"])
    def test_cobra_range_and_nearby(self):
        ext='<span>Desde</span><span>Hasta</span><h3><time datetime="2027-01-07 06:00:00">7 enero</time></h3>'
        e=parse_cobra(parse_doc(self.cobra_fixture(title="Festivales",extra=ext)),"https://cobraticket.uy/e/festival-123456",NOW,{})
        self.assertTrue(e["dateRange"]);self.assertEqual(e["endAt"],"2027-01-07T06:00:00-03:00")
        e=parse_cobra(parse_doc(self.cobra_fixture(title="Combo x2",extra=ext)),"https://cobraticket.uy/e/combo-123456",NOW,{})
        self.assertEqual(e,"removed")
        e=parse_cobra(parse_doc(self.cobra_fixture(location="Punta Ballena, Maldonado",extra='<a href="https://www.google.com/maps/dir/?api=1&amp;destination=-34.9084449959,-55.0445854320">Mapa</a>')),"https://cobraticket.uy/e/demo-123456",NOW,{})
        self.assertEqual(e["area"],"Maldonado");self.assertTrue(e["locationApproximate"])
        self.assertIsNone(parse_cobra(parse_doc(self.cobra_fixture(location="Montevideo, Uruguay")),"https://cobraticket.uy/e/demo-123456",NOW,{}))
        self.assertEqual(parse_cobra(parse_doc(self.cobra_fixture(timestamp="2026-12-20 23:30:00")),"https://cobraticket.uy/e/demo-123456",NOW,{}),"removed")
    def test_entraste_excludes_points_and_sold_out(self):
        url="https://app.entraste.com/events/demo"
        ld={"@type":"Event","name":"Fiesta","startDate":"2027-01-02T02:59:00Z","location":{"name":"Soho","address":{"addressLocality":"Punta del Este","addressCountry":"UY"}},"image":["https://storage.googleapis.com/demo.webp"]}
        def card(name,price,enabled=True,badge=""):
            return f'<div data-testid="ticket-card-grid"><div data-testid="ticket-card-header"><p>{name}</p></div><div data-testid="ticket-card-badges">{badge}</div><div data-testid="ticket-card-price">{price}</div><div data-testid="ticket-card-stepper"><button {"disabled" if not enabled else ""}>+</button></div></div>'
        doc=parse_doc('<html><script type="application/ld+json">'+json.dumps(ld)+'</script>'+card('General','UYU 1200.00')+card('Puntos Santander','UYU 0.00 GRATIS',True,'Canje')+card('Preventa','UYU 500.00',False,'Agotado')+card('Combo para 2 personas','UYU 700.00')+'</html>')
        result=parse_entraste(doc,url,NOW,{})
        self.assertEqual(result["area"],"Punta del Este"); self.assertEqual(result["date"],"2027-01-01"); self.assertEqual(result["time"],"23:59"); self.assertNotIn("nightDate",result)
        valid=[t["amount"] for t in result["tickets"] if t["public"] and t["status"]=="available" and t["minQuantity"]==1]
        self.assertEqual(valid,[1200])
    def test_timezone_and_migration(self):
        self.assertEqual(dates_from_iso("2027-01-02T02:59:00Z"),("2027-01-01","23:59"))
        self.assertEqual(dates_from_iso("2027-01-01T23:59:00-03:00"),("2027-01-01","23:59"))
        self.assertEqual(dates_from_iso("2027-01-01T23:59:00"),("2027-01-01","23:59"))
        self.assertEqual(dates_from_iso("2027-01-01"),("2027-01-01",""))
        e={"source":"Entraste","id":"demo","date":"2027-01-02","time":"02:59","nightDate":"2027-01-01","endDate":"2027-01-02","endAt":"2027-01-02T08:00:00-03:00","category":"Fiesta"}
        red={"source":"RedTickets","id":"red","date":"2027-01-01","time":"23:59"}
        data={"events":[e,red]}
        migrate_local_times(data); migrate_local_times(data)
        self.assertEqual((e["date"],e["time"]),("2027-01-01","23:59"))
        self.assertEqual(e["endAt"],"2027-01-02T05:00:00-03:00")
        self.assertNotIn("nightDate",e)
        self.assertEqual(red["time"],"23:59")
    def test_unknown_currency_and_free(self):
        self.assertIsNone(explicit_price("$8.400.-"))
        self.assertEqual(explicit_price("UYU 8.400,50"),(8400.5,"UYU"))
        self.assertFalse(ticket("Canje Santander",(0,"UYU"),"available","gratis",True)["public"])
        self.assertFalse(ticket("General",(0,"UYU"),"available")["public"])
    def test_geography(self):
        self.assertEqual(area_for("Balneario Buenos Aires, Maldonado, Uruguay"),"Balneario Buenos Aires")
        self.assertEqual(area_for("Piriápolis, departamento de Maldonado, Uruguay"),"Piriápolis"); self.assertEqual(area_for("Castillo de Piria"),"Piriápolis")
        self.assertEqual(area_for("Narbona"),"Manantiales")
    def test_red_options(self):
        doc=parse_doc('''<html><meta property="og:title" content="Fiesta"><meta property="og:image" content="https://files.redtickets.uy/x.jpg"><span id="W0010TXTADDRESS">Open Park, Punta del Este</span><span id="W0010TXTDATELONG">Viernes 1 de Enero - 23:59 hs</span><input id="W0010CTLSALEENABLED1" value="true"><select id="comboDate"><option>1 de Enero</option></select><select id="comboTime"><option>23:59</option></select><select id="comboTicket"><option value="0">Elegir</option><option value="22">General (US$ 32)</option><option value="23">VIP (US$ 50)</option></select></html>''')
        e=parse_red(doc,"https://redtickets.uy/evento/Fiesta/123/",NOW,{})
        self.assertEqual(e["date"],"2027-01-01"); self.assertEqual(e["time"],"23:59"); self.assertEqual(e["tickets"][0]["amount"],32)
    def test_red_future_soldout_group_and_parking(self):
        doc=parse_doc('<html><meta property="og:title" content="Festival"><span id="W0010TXTADDRESS">Punta del Este</span><span id="W0010TXTDATELONG">6 de Enero - 21 hs</span><select id="comboDate"><option>6 de Enero</option></select><select id="comboTime"><option>21:00</option></select><select id="comboTicket"><option value="1">Preventa (US$ 40) Agotado</option><option value="2">General (US$ 50)</option><option value="3">VIP (US$ 30) Próximamente</option><option value="4">Ticket Parking (US$ 10)</option><option value="5">3x2 General (US$ 20)</option><option value="6">2x1 Club El Pais (US$ 25)</option></select></html>')
        e=parse_red(doc,"https://redtickets.uy/evento/Festival/123/",NOW,{},rendered=True)
        available=[t["amount"] for t in e["tickets"] if t["public"] and t["status"]=="available" and t["minQuantity"]==1]
        self.assertEqual(available,[50])
        self.assertTrue(e["tickets"][4]["groupPromo"])
        self.assertFalse(e["tickets"][5]["groupPromo"])
    def test_merge_preserves_failed_source_and_id(self):
        old={"source":"Entraste","url":"https://app.entraste.com/events/demo","id":"old","date":"2027-01-02","time":"00:00","tickets":[{"amount":1000}]}
        data={"events":[old]}
        merge(data,"Entraste",{},NOW)
        self.assertEqual(data["events"],[old])
    def test_red_city_filter_all_categories(self):
        class Fake:
            def __init__(self): self.urls=[]
            def get(self,url,source):
                self.urls.append(url)
                if url==red_city_url("Maldonado"):
                    return '<article><a href="/evento/K4OS--Open-Park/34772/">K4OS</a></article>'
                return '<html></html>'
        fake=Fake()
        self.assertEqual(red_city_url("Maldonado"),"https://www.redtickets.uy/busqueda?,,Maldonado,0")
        self.assertIn("https://redtickets.uy/evento/K4OS--Open-Park/34772/",discover(fake,"RedTickets"))
        self.assertEqual(area_for("Open Park - Maldonado"),"Punta del Este")
        self.assertIsNone(area_for("Castillo Pittamiglio Las Flores, Maldonado"))
        self.assertIsNone(area_for("Departamento de Maldonado"))
    def test_red_single_time_from_selector(self):
        doc=parse_doc('<meta property="og:title" content="Matrimonio por conveniencia"><span id="W0010TXTADDRESS">Teatro Casa de la Cultura de Maldonado</span><span id="W0010TXTDATELONG">07 de enero</span><select id="comboDate"><option>07 de enero</option></select><select id="comboTime"><option>21:30</option></select><select id="comboTicket"><option value="1">General ($ 750)</option></select>')
        event=parse_red(doc,"https://redtickets.uy/evento/Teatro/123/",NOW,{},rendered=True)
        self.assertEqual((event["date"],event["time"]),("2027-01-07","21:30"))
    def test_red_multidate_next_function(self):
        doc=parse_doc('<meta property="og:title" content="Teatro"><span id="W0010TXTADDRESS">Casa Trompo, Maldonado</span><span id="W0010TXTDATELONG">2 de Enero - 21 hs &amp; 1 más</span><select id="comboDate"><option>2 de Enero</option><option>9 de Enero</option></select>')
        event=parse_red(doc,"https://redtickets.uy/evento/Teatro/123/",dt.datetime(2027,1,5,tzinfo=ZONE),{})
        self.assertEqual((event["date"],event["time"]),("2027-01-09",""))
    def test_red_selected_performance_price(self):
        doc=parse_doc('<meta property="og:title" content="Ñu"><span id="W0010TXTADDRESS">Punta del Este</span><span id="W0010TXTDATELONG">28 de Diciembre - 21 hs &amp; 4 más</span><input id="W0010CTLSALEENABLED1" value="true"><select id="comboDate"><option value="0">¿Que día vas?</option><option value="2">28 de Diciembre</option><option value="3">4 de Enero</option></select><select id="comboTime"><option value="2">21:00</option></select><select id="comboTicket"><option value="1">Entrada general ($ 450)</option></select>')
        now=dt.datetime(2026,12,28,16,tzinfo=ZONE)
        url="https://redtickets.uy/evento/Nu/35631/"
        self.assertEqual(parse_red(doc,url,now,{},rendered=True)["tickets"],[])
        doc.set("data-saliste-performance-date","2026-12-28")
        doc.set("data-saliste-performance-time","21:00")
        event=parse_red(doc,url,now,{},rendered=True)
        self.assertEqual(event["tickets"][0]["amount"],450)
        self.assertEqual(event["pricePerformance"],{"date":"2026-12-28","time":"21:00"})
        # When the next performance arrives, never carry today's price over.
        later=parse_red(doc,url,dt.datetime(2026,12,29,tzinfo=ZONE),event,rendered=True)
        self.assertEqual(later["date"],"2027-01-04")
        self.assertEqual(later["tickets"],[])
        self.assertNotIn("pricePerformance",later)
    def test_red_group_x10_not_individual(self):
        t=ticket("Amigos x10 - c/u",(1512,"UYU"),"available")
        self.assertEqual(t["minQuantity"],10)
        self.assertTrue(t["groupPromo"])
    def test_red_pagination_and_group_x2(self):
        class Fake:
            def get(self,url,source):
                if url.endswith(",1"):
                    return '<a href="/evento/After/2/">After</a><a href="/busqueda?,,Punta%20del%20Este,0">1</a>'
                return '<a href="/evento/Custom/1/">CUSTOM</a><a href="/busqueda?,,Punta del Este,0,1">2</a><a href="/busqueda?,,Montevideo,0,1">no</a>'
        self.assertEqual(len(red_city_links(Fake(),"Punta del Este")),2)
        self.assertTrue(ticket("General x2",(27.5,"USD"),"available")["groupPromo"])
        self.assertTrue(ticket("Pack 2 fechas",(70,"USD"),"available")["multiDatePack"])
    def test_red_numeric_date_range(self):
        doc=parse_doc('<meta property="og:title" content="AÑO NUEVO EN EL MAR"><span id="W0010TXTADDRESS">Puerto de Punta del Este</span><span id="W0010TXTDATELONG">31/12/2026 - 01/01/2027</span><select id="comboDate"><option>31/12/2026 - 01/01/2027</option></select><select id="comboTime"><option>16:00</option></select><select id="comboTicket"><option value="1">Primer Lote: 31/12 (US$ 80)</option></select>')
        event=parse_red(doc,"https://redtickets.uy/evento/Mar/123/",NOW,{},rendered=True)
        self.assertEqual((event["date"],event["endDate"],event["time"]),("2026-12-31","2027-01-01","16:00"))
        self.assertTrue(event["dateRange"])
    def test_passline_uruguay_public_markup(self):
        doc=parse_doc('<a class="cambiar">Uruguay</a><h1>SUN (+18)</h1><li id="li_fecha_inicio">Jueves 07 de Enero 2027 - 17:00 hrs.</li><a><i class="icon-location"></i><p><strong>Puerto de Punta del Este (Barco)</strong>20100 Punta del Este</p></a><meta property="og:image" content="https://www.passline.com/imagenes/eventos/-123-rec.jpg"><table><tr><td>EARLY BIRDS</td><td>$2.000.-</td><td><select><option value="0|12">0</option><option value="1|12">1</option></select></td></tr></table>')
        e=parse_passline(doc,"https://www.passline.com/eventos/sun",NOW,None)
        self.assertEqual((e["area"],e["date"],e["time"]),("Punta del Este","2027-01-07","17:00"))
        self.assertEqual((e["tickets"][0]["amount"],e["tickets"][0]["currency"],e["tickets"][0]["status"]),(2000,"UYU","available"))
        self.assertTrue(e["image"])
    def test_passline_venue_and_producer_discovery(self):
        known="https://www.passline.com/eventos/sun"
        pink="https://www.passline.com/eventos/pnk-plop-on-sea-fiesta-en-el-yate"
        producer="https://www.passline.com/productora/example"
        class Fake:
            def __init__(self):self.visited=[]
            def get(self,url,source):
                self.visited.append(url)
                if url==known:return '<a href="/productora/example">Más eventos</a><a href="https://fake.example/venue/bad">Bad</a>'
                if url==PASSLINE_LISTINGS[0]:return '<html><a href="/eventos/pnk-plop-on-sea-fiesta-en-el-yate">P!NK + PLOP!</a></html>'
                if url==producer:return '<html><a href="/eventos/other">Another</a></html>'
                return '<html></html>'
        f=Fake()
        urls=discover(f,"Passline",NOW,[known])
        self.assertIn(pink,urls)
        self.assertIn("https://www.passline.com/eventos/other",urls)
        self.assertNotIn(SOURCES["Passline"]["root"],f.visited)
        self.assertNotIn("https://fake.example/venue/bad",f.visited)
        passline_read(f,known)
        self.assertEqual(f.visited.count(known),1)
    def test_passline_unreadable_price_preserves_verified_ticket(self):
        doc=parse_doc('<h1>Fiesta</h1><li id="li_fecha_inicio">8 de Enero 2027 - 23:00 hrs.</li><a><i class="icon-location"></i>Punta del Este</a><table><tr><td>General</td><td>$1.800.-</td><td><select><option value="1|12">1</option></select></td></tr></table>')
        old={"tickets":[{"amount":1800,"currency":"UYU","status":"available"}],"priceCheckedAt":"2026-12-24T09:00:00-03:00"}
        e=parse_passline(doc,"https://www.passline.com/eventos/demo",NOW,old)
        self.assertEqual(e["tickets"],old["tickets"])
        self.assertEqual(e["priceCheckedAt"],old["priceCheckedAt"])
    def test_passline_stops_on_access_denial(self):
        class Fake:
            def get(self,url,source):raise AccessDenied("robots")
        with self.assertRaises(AccessDenied):discover(Fake(),"Passline",NOW)
    def test_refresh_budget_preserves_discovery(self):
        existing={i:{"url":f"known-{i}"} for i in range(120)}
        candidates=[f"new-{i}" for i in range(100)]
        a=refresh_urls(existing,candidates,NOW)
        b=refresh_urls(existing,candidates,NOW+dt.timedelta(hours=1))
        self.assertEqual(len(a),MAX_LINKS)
        self.assertTrue(any(u.startswith("new-") for u in a))
        self.assertNotEqual(a,b)
    def test_discovery_links(self):
        doc=parse_doc('<a href="/events/a">A</a><a href="/events/a">A</a><a href="https://fake.example/events/a">Fake</a>')
        self.assertEqual(links(doc,"Entraste","https://app.entraste.com/"),["https://app.entraste.com/events/a"])

    def test_nearby_geography_san_vicente(self):
        # Reference point for San Vicente; no real event is fabricated.
        point=(-34.87661,-54.76581)
        self.assertEqual(location_area("Chacra sin nombre",point),("Balneario Buenos Aires",True))
        self.assertEqual(location_area("San Vicente, Maldonado",point),("Balneario Buenos Aires",True))
        self.assertEqual(location_area("San Vicente, Maldonado"),("Balneario Buenos Aires",True))
        self.assertEqual(location_area("Departamento de Maldonado",point),("Balneario Buenos Aires",True))
        self.assertEqual(location_area("Chacra sin mapa"),(None,False))
        self.assertEqual(location_area("Campo",(-34.87,-54.71)),("José Ignacio",True))
        self.assertEqual(location_area("Chacra",(-34.84,-55.30)),("Piriápolis",True))
        self.assertEqual(location_area("Chacra",(-34.90,-56.16)),(None,False))
        self.assertEqual(location_area("Chacra",(-34.30,-54.77)),(None,False))
    def test_red_map_q_and_unnamed_venue(self):
        doc=parse_doc('<meta property="og:title" content="Fiesta de prueba"><span id="W0010TXTADDRESS">Chacra en el campo</span><span id="W0010TXTDATELONG">1 de Enero - 23:59 hs</span><iframe src="https://www.google.com/maps/embed/v1/place?key=demo&amp;q=-34.87661%20,%20-54.76581&amp;zoom=16"></iframe>')
        e=parse_red(doc,"https://redtickets.uy/evento/Demo/123/",NOW,{})
        self.assertEqual(e["area"],"Balneario Buenos Aires")
        self.assertTrue(e["locationApproximate"])
        self.assertEqual(e["venue"],"Chacra en el campo")
        self.assertEqual(e["coordinates"],{"lat":-34.87661,"lon":-54.76581})
        self.assertNotIn("key",json.dumps(e))
        doc2=parse_doc('<meta property="og:title" content="Demo"><span id="W0010TXTDATELONG">01 de Enero</span><iframe src="https://www.google.com/maps/embed/v1/place?q=-34.87661,-54.76581"></iframe>')
        self.assertEqual(parse_red(doc2,"https://redtickets.uy/evento/Demo/124/",NOW,{})["area"],"Balneario Buenos Aires")
    def test_entraste_and_passline_geolocation(self):
        ld={"@type":"Event","name":"Demo","startDate":"2027-01-02T02:59:00Z","location":{"name":"Chacra","geo":{"latitude":"-34.87661","longitude":"-54.76581"},"address":{"addressCountry":"UY"}}}
        doc=parse_doc('<script type="application/ld+json">'+json.dumps(ld)+'</script>')
        for source,url in [("Entraste","https://app.entraste.com/events/demo"),("Passline","https://www.passline.com/eventos/demo")]:
            e=PARSERS[source](doc,url,NOW,{})
            self.assertEqual(e["area"],"Balneario Buenos Aires")
            self.assertTrue(e["locationApproximate"])
        doc=parse_doc('<h1>Demo</h1><li id="li_fecha_inicio">1 de Enero 2027 - 23:59 hs</li><a href="https://www.google.com/maps/search/?api=1&amp;query=-34.87661,-54.76581"><i class="icon-location"></i><strong>Chacra</strong></a>')
        e=parse_passline(doc,"https://www.passline.com/eventos/demo",NOW,{})
        self.assertEqual(e["area"],"Balneario Buenos Aires")
    def test_map_marker_validation(self):
        self.assertEqual(map_coordinates("https://www.google.com/maps/place/Chacra/data=!3d-34.87661!4d-54.76581"),(-34.87661,-54.76581))
        self.assertIsNone(map_coordinates("https://www.google.com/maps/@-34.87661,-54.76581,15z"))
        self.assertIsNone(map_coordinates("https://fake.example/maps?q=-34.87661,-54.76581"))
        self.assertIsNone(map_coordinates("https://www.google.com/maps?q=Chacra"))
        self.assertIsNone(coordinates("NaN",0))
        self.assertIsNone(event_coordinates(parse_doc('<iframe src="https://www.google.com/maps?q=-34.87,-54.76"></iframe><iframe src="https://www.google.com/maps?q=-34.84,-55.27"></iframe>')))
    def test_red_broad_category_pagination(self):
        class Fake:
            def __init__(self):self.visited=[]
            def get(self,url,source):
                self.visited.append(url)
                if url.endswith(",,,9"):
                    return '<article><a href="/evento/Unknown/123/">Lugar sin nombre</a></article><a href="/busqueda?,,,9,1">Siguiente</a>'
                if url.endswith(",,,9,1"):
                    return '<article><a href="/evento/Field/124/">Carpa junto a ruta 10</a></article>'
                return '<html></html>'
        fake=Fake()
        candidates=discover(fake,"RedTickets",NOW)
        self.assertIn("https://redtickets.uy/evento/Unknown/123/",candidates)
        self.assertIn("https://redtickets.uy/evento/Field/124/",candidates)
        self.assertTrue(any(u.endswith(",,,9,1") for u in fake.visited))
    def test_red_discovery_keeps_unknown_venues(self):
        class Fake:
            def get(self,url,source):
                if url==SOURCES["RedTickets"]["root"]:return '<article><a href="/evento/Chacra/123/">Chacra sin nombre</a></article>'
                return '<html></html>'
        self.assertIn("https://redtickets.uy/evento/Chacra/123/",discover(Fake(),"RedTickets"))
        self.assertIn("San Vicente",RED_CITIES)

    def test_browser_start_failure_is_cleaned_up_once(self):
        f=Fetcher()
        engine=Mock()
        engine.chromium.launch.side_effect=RuntimeError("Chromium missing")
        entry=Mock()
        entry.start.return_value=engine
        with patch("playwright.sync_api.sync_playwright",return_value=entry) as start:
            with self.assertRaises(RuntimeError):
                f.render_red("https://redtickets.uy/evento/Demo/123/")
            self.assertIsNone(f.render_red("https://redtickets.uy/evento/Otra/124/"))
            start.assert_called_once()
            engine.stop.assert_called_once()
            self.assertIsNone(f.red_pw)
            f.close()
            engine.stop.assert_called_once()

    def test_red_render_failure_keeps_static_events(self):
        urls=["https://redtickets.uy/evento/Demo/34168/","https://redtickets.uy/evento/Otra/124/"]
        markup='<meta property="og:title" content="Demo"><span id="TXTADDRESS">Playa Montoya, La Barra</span><span id="TXTDATELONG">31 de Diciembre - 23:59 hs</span><iframe src="https://www.google.com/maps?q=-34.915399,-54.848363"></iframe>'
        for error,expected in [(RuntimeError("missing Chromium"),2),(AccessDenied("HTTP 429"),1)]:
            with self.subTest(error=type(error).__name__):
                f=Mock()
                f.blocked=set()
                f.get.return_value=markup
                f.render_red.side_effect=error
                data={"timeZone":"America/Montevideo","events":[]}
                with patch("refresh.discover",side_effect=lambda f,source,*args: urls if source=="RedTickets" else []):
                    refresh(data,f,NOW)
                self.assertEqual(len(data["events"]),expected)
                event=next(e for e in data["events"] if e["id"]=="redtickets-34168")
                self.assertEqual((event["area"],event["date"],event["time"]),("La Barra","2026-12-31","23:59"))
                self.assertEqual(event["coordinates"],{"lat":-34.915399,"lon":-54.848363})
                self.assertEqual(event["tickets"],[])
                self.assertNotIn("priceCheckedAt",event)
                self.assertEqual(data["sources"]["RedTickets"]["status"],"partial")
                self.assertEqual(data["sources"]["RedTickets"]["checked"],expected)
                self.assertEqual(data["sources"]["RedTickets"]["priceChecked"],0)

if __name__=="__main__": unittest.main()
