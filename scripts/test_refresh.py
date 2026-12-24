import datetime as dt
import json
import unittest
from refresh import *

NOW=dt.datetime(2026,12,24,12,tzinfo=ZONE)
class TestRefresh(unittest.TestCase):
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
    def test_red_pagination_and_group_x2(self):
        class Fake:
            def get(self,url,source):
                if url.endswith(",1"):
                    return '<a href="/evento/After/2/">After</a><a href="/busqueda?,,Punta%20del%20Este,0">1</a>'
                return '<a href="/evento/Custom/1/">CUSTOM</a><a href="/busqueda?,,Punta%20del%20Este,0,1">2</a><a href="/busqueda?,,Montevideo,0,1">no</a>'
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
if __name__=="__main__": unittest.main()
