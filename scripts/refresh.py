"""Refresh public listings; fail closed on unavailable/ambiguous data."""
import argparse
from contextlib import suppress
import datetime as dt
import hashlib
import json
import math
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from pathlib import Path
from zoneinfo import ZoneInfo
from lxml import html

ROOT = Path(__file__).resolve().parents[1]
ZONE = ZoneInfo("America/Montevideo")
AREAS = ["Balneario Buenos Aires", "José Ignacio", "Manantiales", "La Barra", "Punta del Este", "Piriápolis", "Maldonado"]
SOURCES = {
    "CobraTicket": {"hosts": {"cobraticket.uy", "www.cobraticket.uy"}, "root": "https://cobraticket.uy/eventos", "path": r"^/e/[A-Za-z0-9_-]+-\d{6}(?:/[A-Za-z0-9_-]+)?/?$"},
    "Entraste": {"hosts": {"app.entraste.com"}, "root": "https://app.entraste.com/", "path": r"^/events/[^/]+/?$"},
    "RedTickets": {"hosts": {"redtickets.uy", "www.redtickets.uy", "boleteria.redtickets.uy"}, "root": "https://www.redtickets.uy/com.redtickets.wmain", "path": r"^/evento/[^/]+/\d+/?$"},
    "Passline": {"hosts": {"home.passline.com", "www.passline.com", "passline.com"}, "root": "https://home.passline.com/", "path": r"^/eventos/[^/]+/?$"}
}
IMAGE_HOSTS = {"files.redtickets.uy", "imagenes.passline.com", "storage.googleapis.com", "app.entraste.com", "img.cobraticket.uy", "storage.cobraticket.uy"}
MONTHS = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
MONTHS += ["setiembre"]
AGENT = "Saliste/1.0 (+https://github.com/Proviuy/saliste)"
RESTRICTED = re.compile(r'\b(canje|puntos|santander|itau|cortesia|invitacion|codigo|cupon|socios?|clientes?|club el pais|la diaria|members?|millas|parking|estacionamiento|guardarropa|locker)\b', re.I)
GROUP = re.compile(r'\b([2-9]|[1-9][0-9]+)\s*[x×]\s*[1-9]\b|\b(grupal|grupo|doble|duo|pareja|pack|combo|mesa)\b|(?:para|ingreso de|incluye)\s+([2-9]|[1-9][0-9]+)\s+personas|\bmin(?:imo)?\.?\s*[:=]?\s*([2-9]|[1-9][0-9]+)|\b[x×]\s*([2-9]|[1-9][0-9]+)\b', re.I)
MAX_LINKS = 100
# Public venue catalogues linked by official Passline event pages.
PASSLINE_LISTINGS = (
    "https://www.passline.com/venue/puerto-de-punta-del-este-barco",
    "https://www.passline.com/venue/huma-rooftop-bar-lounge",
    "https://www.passline.com/venue/narbona",
)
PASSLINE_LIST_BUDGET = 24
PASSLINE_KNOWN_BUDGET = 16
# RedTickets' public search UI separates the search text, city and category.
# Category 0 means all categories, not just nightlife.
RED_CITIES = ["Punta del Este", "Maldonado", "La Barra", "Manantiales", "Faro de José Ignacio", "Departamento de Maldonado", "Balneario Buenos Aires", "José Ignacio", "Piriápolis",
              "San Vicente", "Santa Mónica", "Edén Rock", "La Juanita", "Punta Ballena", "San Carlos", "Punta Colorada", "Playa Hermosa", "Punta Negra", "Las Flores", "Sauce de Portezuelo", "ESTACION LAS FLORES, MALDONADO", "Estación Las Flores", "El Caracol"]
# Public RedTickets category values, confirmed in the public filter menu.
RED_BROAD_CATEGORIES = (9, 30, 3, 7) # Fiestas, Festivales, Música, Especiales
RED_BROAD_BUDGET = 24
# Reference points (town centres, not administrative borders). GeoNames /
# OpenStreetMap via Mapcarta. A 10 km straight-line radius covers rural venues
# between neighboring coastal towns, without incorporating distant cities.
AREA_CENTERS = {
    "Punta del Este": (-34.9632, -54.9440), # https://mapcarta.com/es/Punta_del_Este
    "Maldonado": (-34.9087, -54.9583), # https://mapcarta.com/es/Maldonado
    "La Barra": (-34.91459, -54.86141), # https://mapcarta.com/es/19230002
    "Manantiales": (-34.90591, -54.82386), # https://mapcarta.com/es/19229418
    "Balneario Buenos Aires": (-34.88840, -54.79311), # https://www.geonames.org/10098425
    "José Ignacio": (-34.84482, -54.63769), # https://mapcarta.com/es/19230136
    "Piriápolis": (-34.86287, -55.27471), # https://www.geonames.org/3441074
}
NEARBY_RADIUS_KM = 10
# Only use this known geographic reference for an explicit local address,
# never as the coordinates of an unnamed venue.
KNOWN_NEARBY = {"san vicente": (-34.87661, -54.76581)} # https://mapcarta.com/es/N1978309901

def norm(s):
    return "".join(c for c in unicodedata.normalize("NFD", str(s or "").lower()) if not unicodedata.combining(c))

def clean(s):
    return " ".join(str(s or "").split())

def xtext(node, xpath):
    nodes = node.xpath(xpath)
    return clean(" ".join(n.text_content() if hasattr(n, "text_content") else str(n) for n in nodes))

def parse_doc(text):
    return html.fromstring(text)

def area_for(location):
    n = norm(location)
    if "castillo de piria" in n:return "Piriápolis"
    # A department in an address does not prove the city; exclude other localities.
    for other in ["punta ballena", "san carlos", "solis", "pueblo eden", "el eden", "garzon", "montevideo", "canelones", "atlantida", "rocha", "la paloma", "carmelo", "paysandu", "salto", "sauce de portezuelo", "las flores", "santa monica", "el caracol", "sacromonte", "pan de azucar", "san vicente", "eden rock", "la juanita", "banados de jose ignacio", "punta colorada", "playa hermosa", "punta negra"]:
        if re.search(r"\b"+other+r"\b", n):
            return None
    for area in AREAS[:-1]:
        if re.search(r"\b"+norm(area)+r"\b", n):
            return area
    # Confirmed venues also resolve abbreviated address labels.
    for venue, area in [("open park","Punta del Este"),("soho","Punta del Este"),("huma rooftop","Punta del Este"),("narbona","Manantiales"),("lobos rugby","Maldonado"),("museo del mar","La Barra"),("casa trompo","Maldonado"),("casatrompo","Maldonado"),("agua verde","Maldonado"),("casa hamsa","Manantiales"),("atchugarry","Manantiales"),("roll and rock beach house","Punta del Este"),("roll & rock","Punta del Este"),("faro de jo","José Ignacio"),("centro de convenciones de punta","Punta del Este"),("lotus club","La Barra"),("oak club","La Barra"),("atlantico shopping","Maldonado"),("punta shopping","Punta del Este"),("barco oceania","Punta del Este"),("la rinconada","Piriápolis"),("castillo de piria","Piriápolis"),("argentino hotel","Piriápolis")]:
        if venue in n:
            return area
    # A department name alone is not evidence of being in Maldonado city.
    n=re.sub(r"\b(?:departamento|depto\.?) de maldonado\b", "", n)
    if re.search(r"\bmaldonado\b",n): return "Maldonado"
    return None

def coordinates(lat, lon):
    """Accept actual numeric coordinates, never addresses or a map API key."""
    try:
        if isinstance(lat,bool) or isinstance(lon,bool):return None
        lat,lon=float(lat),float(lon)
        if math.isfinite(lat) and math.isfinite(lon) and -90<=lat<=90 and -180<=lon<=180 and (lat,lon)!=(0,0):
            return (lat,lon)
    except (ValueError,TypeError): pass
    return None

def coordinate_pair(value):
    m=re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*",str(value or ""))
    return coordinates(*m.groups()) if m else None

def map_coordinates(url):
    """Read an explicit map marker from publicly published map URLs, offline.
    A Google Maps @lat,lng viewport is not necessarily a location marker.
    Shortened URLs, plain addresses and viewport centres are intentionally ignored.
    """
    try:
        p=urllib.parse.urlsplit(url)
        if p.scheme not in {"https","http"}:return None
        query=urllib.parse.parse_qs(p.query)
        if p.hostname in {"www.google.com","maps.google.com","google.com","www.google.com.uy","maps.google.com.uy"} and (p.path.startswith("/maps") or p.hostname.startswith("maps.")):
            for key in ("q","query","destination"):
                if key in query and (point:=coordinate_pair(query[key][0])):return point
            # Google Maps place embeds share an explicit !3d latitude !4d longitude.
            match=re.search(r"!3d(-?\d+(?:\.\d+)?)!4d(-?\d+(?:\.\d+)?)",urllib.parse.unquote(url))
            return coordinates(*match.groups()) if match else None
        if p.hostname in {"www.openstreetmap.org","openstreetmap.org"}:
            return coordinates(query.get("mlat",[None])[0],query.get("mlon",[None])[0])
    except (TypeError,ValueError):pass
    return None

def event_coordinates(doc, location=None, address_link=None):
    # Structured event Place.geo is authoritative. Otherwise prefer the
    # event's address link, map embeds, then unambiguous public map links.
    if isinstance(location,dict):
        for item in [location.get("geo"),location]:
            if isinstance(item,dict):
                point=coordinates(item.get("latitude",item.get("lat")),item.get("longitude",item.get("lng",item.get("lon"))))
                if point:return point
        if isinstance(location.get("hasMap"),str):
            point=map_coordinates(location["hasMap"])
            if point:return point
    if address_link is not None:
        point=map_coordinates(address_link.get("href",""))
        if point:return point
    for urls in (doc.xpath('//iframe/@src|//iframe/@data-src'),doc.xpath('//a[@href]/@href')):
        points=list(dict.fromkeys(p for u in urls if (p:=map_coordinates(u))))
        if points:
            # Multiple distinct map pins can describe unrelated locations.
            if all(distance_km(points[0],p)<=0.25 for p in points[1:]):return points[0]
            return None
    return None

def distance_km(a,b):
    lat1,lon1,lat2,lon2=map(math.radians,(*a,*b))
    h=math.sin((lat2-lat1)/2)**2+math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
    return 6371.0088*2*math.asin(min(1,math.sqrt(h)))

def location_area(location,point=None):
    """Return locality, approximate classification flag; do not geocode guesses."""
    named=area_for(location)
    n=norm(location)
    if point is not None:
        distances={area:distance_km(point,center) for area,center in AREA_CENTERS.items()}
        closest=min(distances,key=distances.get)
        if distances[closest]>NEARBY_RADIUS_KM:return None,False
        # Preserve a specific known location within range. "Maldonado" often
        # merely means the department, so prefer the nearest point for it.
        if named and named!="Maldonado" and distances[named]<=NEARBY_RADIUS_KM:return named,False
        return closest,named!=closest
    if named:return named,False
    if re.search(r"\b(?:maldonado|uruguay)\b",n):
        for alias,center in KNOWN_NEARBY.items():
            if re.search(r"\b"+re.escape(alias)+r"\b",n):
                return min(AREA_CENTERS,key=lambda area:distance_km(center,AREA_CENTERS[area])),True
    return None,False

def canonical(url, source, base=None):
    try:
        p=urllib.parse.urlsplit(urllib.parse.urljoin(base or SOURCES[source]["root"],url))
        if p.scheme not in {"http","https"} or p.hostname not in SOURCES[source]["hosts"] or p.username or p.password or p.port not in (None,443,80): return None
        if not re.match(SOURCES[source]["path"],p.path): return None
        host=p.hostname
        if source=="RedTickets": host="redtickets.uy"
        if source=="Passline": host="www.passline.com"
        if source=="CobraTicket":
            # Promoter links contain a second path segment; it is the same
            # public event. Preserve the canonical event slug and numeric ID.
            return "https://cobraticket.uy/e/"+p.path.split("/")[2]
        return urllib.parse.urlunsplit(("https",host,p.path.rstrip("/") + ("/" if source=="RedTickets" else ""),"",""))
    except (ValueError,TypeError): return None

def safe_image(url):
    try:
        p=urllib.parse.urlsplit(url)
        return url if p.scheme=="https" and (p.hostname in IMAGE_HOSTS or p.hostname in {"www.passline.com","passline.com"} and p.path.startswith("/imagenes/eventos/")) else ""
    except (ValueError,TypeError): return ""

def event_key(e):
    source=e["source"]
    u=canonical(e["url"],source)
    if not u: return None
    if source=="RedTickets": return (source,u.rstrip("/").split("/")[-1])
    if source=="CobraTicket": return (source,u.rsplit("-",1)[-1])
    return (source,u.rstrip("/").split("/")[-1].lower())

def explicit_price(s, default=None):
    n=clean(s)
    m=re.search(r'(U\$S|US\$|USD|UYU|\$U|\$)\s*([\d.,]+)',n,re.I)
    if not m: return None
    currency={"U$S":"USD","US$":"USD","USD":"USD","UYU":"UYU","$U":"UYU","$":default}[m[1].upper()]
    if not currency: return None
    number=m[2].rstrip(".,")
    # decimal separators with exactly 1-2 trailing digits; otherwise grouping
    last=re.search(r'([.,])(\d{1,2})$',number)
    if last: number=re.sub(r'[.,]','',number[:last.start()])+"."+last[2]
    else: number=re.sub(r'[.,]','',number)
    try:
        value=float(number)
        return (int(value) if value.is_integer() else value,currency)
    except ValueError: return None

def ticket(name, price, availability, description="", explicitly_free=False):
    if not price: return None
    amount,currency=price
    combined=norm(name+" "+description)
    group=GROUP.search(combined)
    multi_date=bool(re.search(r"\b(?:pack|abono|combo)\b.*\b(?:fechas|noches|dias|jornadas)\b",combined))
    quantity=int(next((g for g in (group[1],group[3],group[4],group[5]) if g),2)) if group else 1
    public=not RESTRICTED.search(combined) and (amount>0 or explicitly_free)
    return {"name":name,"amount":amount,"currency":currency,"status":availability,"public":bool(public),"minQuantity":quantity,"groupPromo":bool(group and public and not multi_date),"multiDatePack":multi_date,"freeForAll":amount==0 and explicitly_free and bool(public)}

def json_events(doc):
    def walk(obj):
        if isinstance(obj,list):
            for x in obj: yield from walk(x)
        elif isinstance(obj,dict):
            kinds=obj.get("@type",[])
            if isinstance(kinds,str): kinds=[kinds]
            if any(k=="Event" or k.endswith("Event") for k in kinds) and obj.get("startDate"): yield obj
            if "@graph" in obj: yield from walk(obj["@graph"])
    for raw in doc.xpath('//script[@type="application/ld+json"]/text()'):
        try: yield from walk(json.loads(raw))
        except (ValueError,TypeError): pass

def dates_from_iso(s):
    if not isinstance(s,str): return None
    try:
        d=dt.datetime.fromisoformat(s.replace("Z","+00:00"))
        # Timestamp offsets describe an instant, not Uruguay's wall-clock time.
        # A date-only value or a timestamp without an offset is already local.
        if d.tzinfo is not None: d=d.astimezone(ZONE)
        return d.date().isoformat(), d.strftime("%H:%M") if "T" in s else ""
    except ValueError: return None

def date_range(s):
    m=re.fullmatch(r"\s*(\d{1,2}/\d{1,2}/\d{4})\s*[-–—]\s*(\d{1,2}/\d{1,2}/\d{4})\s*",s or "")
    if not m:return None
    try:
        a,b=[dt.datetime.strptime(v,"%d/%m/%Y").date() for v in m.groups()]
        if a<=b:return a.isoformat(),b.isoformat()
    except ValueError:pass
    return None

def dates_from_text(s,today):
    n=norm(s)
    match=re.search(r'\b(\d{1,2})\s+de\s+('+"|".join(MONTHS)+r')(?:\s+(?:de\s+)?(20\d{2}))?\b',n)
    if not match: return None
    # Reject ranges and vague recurring dates, rather than invent a date.
    if re.search(r'\b(?:todos los|lunes a|martes a|al \d+ de)\b',n): return None
    month=9 if match[2]=="setiembre" else MONTHS.index(match[2])+1
    year=int(match[3]) if match[3] else today.year+(today.month==12 and month<=3)
    try: date=dt.date(year,month,int(match[1]))
    except ValueError: return None
    t=re.search(r'\b(\d{1,2})(?::(\d{2}))?\s*(?:hs\b|hrs\b|h\b)',n)
    if not t: t=re.search(r'\b(\d{1,2}):(\d{2})\b',n)
    hour=int(t[1]) if t else 0
    minute=int(t[2] or 0) if t else 0
    return date.isoformat(), f"{hour:02}:{minute:02}" if t and hour<24 and minute<60 else ""

def category(title, description=""):
    n=norm(title+" "+description)
    for pat,c in [(r"meditacion|yoga|sound healing","Bienestar"),(r"teatro|stand.up|comedia","Teatro"),(r"sunset|atardecer","Sunset"),(r"solomun|techno|electronica|house|dj set|live set","Electrónica"),(r"concierto|recital|en vivo|orquesta|show musical|musica en directo|cantautor","Concierto")]:
        if re.search(pat,n): return c
    return "Fiesta" if re.search(r"fiesta|nye|navidad|bresh|blavicio|reggaeton|night|party|boliche",n) else "Otros"

def make_event(source,url,title,location,venue,date,time_,image,tickets,now,old=None,description="",end_date=None,end_time=None,point=None):
    old=old or {}
    area,approximate=location_area(location,point)
    if not area or not title or not date: return None
    if point is None and not approximate and old.get("area") and (area=="Maldonado" or area==old.get("area")): area=old["area"]
    old_id=old.get("id")
    identity=event_key({"source":source,"url":url})
    if not identity: return None
    e={"id":old_id or source.lower()+"-"+identity[1],"title":clean(title),"area":old.get("area",area) if old.get("area")==area else area,"venue":(clean(venue) if approximate else old.get("venue") or clean(venue)) or clean(location) or "Ubicación publicada en el mapa","date":date,"time":time_ or "", "timeZone":"America/Montevideo", "source":source,"url":url,"image":safe_image(image) or safe_image(old.get("image","")),"category":old.get("category") or category(title,description),"checkedAt":old.get("checkedAt",now.date().isoformat()),"tickets":old.get("tickets") or []}
    if point is not None:
        e["coordinates"]={"lat":point[0],"lon":point[1]}
    if approximate:e["locationApproximate"]=True
    if end_date and end_date>=date:
        e["endDate"]=end_date
        if end_time: e["endAt"]=dt.datetime.fromisoformat(end_date+"T"+end_time).replace(tzinfo=ZONE).isoformat(timespec="seconds")
    elif old.get("endAt") and old.get("date")==date: e["endAt"]=old["endAt"]
    if old.get("nearby") and old.get("area")==area: e["nearby"]=old["nearby"]
    if old.get("age"): e["age"]=old["age"]
    if time_ and "00:00"<=time_<"06:00" and e["category"] in {"Fiesta","Electrónica"}:
        e["nightDate"]=(dt.date.fromisoformat(date)-dt.timedelta(days=1)).isoformat()
    if tickets is not None:
        e["tickets"]=tickets
        e["checkedAt"]=now.date().isoformat()
        e["priceCheckedAt"]=now.isoformat(timespec="seconds")
    elif "priceCheckedAt" in old: e["priceCheckedAt"]=old["priceCheckedAt"]
    # Don't keep stale note claiming an earlier entry restriction or price.
    return e

def parse_entraste(doc,url,now,old):
    ld=next(json_events(doc),None)
    if not ld: raise ValueError("No hay datos estructurados de evento")
    if str(ld.get("eventStatus","")).endswith(("EventCancelled","EventPostponed")): return "removed"
    loc=ld.get("location") or {}
    addr=loc.get("address") or {}
    if not isinstance(addr,dict): addr={"streetAddress":addr}
    if addr.get("addressCountry") not in (None,"UY","Uruguay"): return None
    venue=loc.get("name","")
    location=" ".join(str(x) for x in (addr.get("addressLocality",""),addr.get("streetAddress",""),venue))
    point=event_coordinates(doc,loc)
    if not location_area(location,point)[0]: return None
    start=dates_from_iso(ld.get("startDate")); end=dates_from_iso(ld.get("endDate"))
    if not start: raise ValueError("Fecha no reconocida")
    rows=doc.xpath('//*[@data-testid="ticket-card-grid"]')
    tickets=None
    if rows:
        tickets=[]
        for row in rows:
            name=xtext(row,'.//*[@data-testid="ticket-card-header"]//p[1]')
            badges=xtext(row,'.//*[@data-testid="ticket-card-badges"]')
            desc=xtext(row,'.//*[@data-testid="ticket-card-description"]')+" "+xtext(row,'.//*[@data-testid="ticket-card-limits"]')+" "+badges
            price=explicit_price(xtext(row,'.//*[@data-testid="ticket-card-price"]'))
            plus=row.xpath('.//*[@data-testid="ticket-card-stepper"]//button[not(@disabled) and not(@aria-disabled="true")]')
            status="sold_out" if re.search(r'agotad|sin stock|sold out',norm(badges)) else "available" if any(clean(b.text_content())=="+" for b in plus) else "unknown"
            t=ticket(name,price,status,desc,explicitly_free=bool(re.search(r'\bgratis\b|entrada libre|acceso libre',norm(xtext(row,'.//*[@data-testid="ticket-card-price"]')))))
            if t and name: tickets.append(t)
    elif isinstance(ld.get("offers"),dict) and ld["offers"].get("availability","").endswith("SoldOut"):
        tickets=[]
    images=ld.get("image") or []
    image=images[0] if isinstance(images,list) and images else images if isinstance(images,str) else ""
    e=make_event("Entraste",url,ld.get("name",""),location,venue,*start,image,tickets,now,old,ld.get("description",""),end[0] if end else None,end[1] if end else None,point=point)
    if e and isinstance(ld.get("offers"),dict) and ld["offers"].get("availability","").endswith("SoldOut"): e["availability"]="sold_out"
    return e

def parse_red(doc,url,now,old,rendered=False):
    title=xtext(doc,'//meta[@property="og:title"]/@content')
    location=xtext(doc,'//*[contains(@id,"TXTADDRESS")]/text()')
    date_str=xtext(doc,'//*[contains(@id,"TXTDATELONG")]/text()')
    image=xtext(doc,'//meta[@property="og:image"]/@content')
    point=event_coordinates(doc)
    if not title or not date_str or (not location and point is None): raise ValueError("Ficha RedTickets incompleta")
    if not location_area(location,point)[0]: return None
    start=dates_from_text(date_str,now.date())
    span=date_range(date_str)
    if not start and span:start=(span[0],"")
    # Multiple performances are visible even before the public date selector
    # is used. Keep the next actual date, not a guessed date or stale first show.
    date_options=[d for o in doc.xpath('//select[@id="comboDate"]/option') if (d:=dates_from_text(clean(o.text_content()),now.date()))]
    future_dates=sorted({d[0] for d in date_options if d[0]>=now.date().isoformat()})
    if future_dates and (not start or start[0]!=future_dates[0]):
        start=(future_dates[0],"")
    if not start: return None
    time_options=[clean(o.text_content()) for o in doc.xpath('//select[@id="comboTime"]/option') if re.fullmatch(r"\d{2}:\d{2}",clean(o.text_content()))]
    if not start[1] and len(future_dates)<=1 and len(time_options)==1: start=(start[0],time_options[0])
    sale=xtext(doc,'//input[contains(@id,"CTLSALEENABLED1")]/@value').lower()
    available=sale=="true" or (rendered and sale!="false")
    # For multiple performances, only use tickets when rendering confirmed
    # which public date and time were selected. Never generalize one show's price.
    options=doc.xpath('//select[@id="comboTicket"]/option[@value and @value!="0" and @value!=""]')
    single=len(doc.xpath('//select[@id="comboDate"]/option'))==1 and len(doc.xpath('//select[@id="comboTime"]/option'))==1
    scope=None
    if rendered and not single:
        chosen_date=doc.get("data-saliste-performance-date")
        chosen_time=doc.get("data-saliste-performance-time")
        if chosen_date==start[0] and chosen_date in future_dates and chosen_time and re.fullmatch(r"\d{2}:\d{2}",chosen_time):
            scope={"date":chosen_date,"time":chosen_time}
            start=(chosen_date,chosen_time)
    tickets=None
    if available and (single or scope) and options:
        tickets=[]
        for o in options:
            text=clean(o.text_content()); price=explicit_price(text,default="UYU")
            if not price: continue
            name=clean(re.sub(r'\((?:U\$S|US\$|USD|UYU|\$U|\$)\s*[\d.,]+\)', '',text,flags=re.I))
            status="sold_out" if re.search(r'agotad|sin stock|sold out',norm(text)) else "upcoming" if re.search(r'proximamente|no disponible|a la venta desde|venta proxima|no habilitad',norm(text)) else "unknown" if o.get("disabled") is not None or o.get("aria-disabled")=="true" else "available"
            # A zero hidden in dropdown markup is not evidence of public free admission.
            t=ticket(name,price,status,text)
            if t: tickets.append(t)
        if not tickets: tickets=None
    description=xtext(doc,'//*[@id="W0010MAINTABLE"]') or xtext(doc,'//meta[@property="og:description"]/@content')
    previous_scope=(old or {}).get("pricePerformance")
    # A previous date's price must not follow a recurring event to its next show.
    if tickets is None and previous_scope and previous_scope.get("date")!=start[0]:
        old={k:v for k,v in (old or {}).items() if k not in {"tickets","priceCheckedAt","pricePerformance"}}
        previous_scope=None
    e=make_event("RedTickets",url,title,location,location,*start,image,tickets,now,old,description,end_date=span[1] if span else (future_dates[-1] if len(future_dates)>1 else None),point=point)
    if e and tickets is not None and scope:e["pricePerformance"]=scope
    elif e and tickets is None and previous_scope:e["pricePerformance"]=previous_scope
    if e and span:
        e["dateRange"]=True
        e["endDate"]=span[1]
    if e and len(future_dates)>1:
        e["performanceDates"]=future_dates
        e["notes"]="Hay varias funciones disponibles; consultá las fechas, los horarios y los precios en la ticketera."
    return e

def parse_passline(doc,url,now,old):
    old=old or {}
    title=xtext(doc,'//h1[1]') or xtext(doc,'//meta[@property="og:title"]/@content')
    # Prefer structured public location if present; otherwise the address immediately near the title.
    ld=next(json_events(doc),None)
    point=None
    if ld:
        loc=ld.get("location") or {}; addr=loc.get("address") or {}
        if not isinstance(addr,dict): addr={"streetAddress":addr}
        if addr.get("addressCountry") not in (None,"UY","Uruguay"): return None
        venue=loc.get("name",""); location=" ".join(str(v) for v in addr.values())+" "+venue
        point=event_coordinates(doc,loc)
        start=dates_from_iso(ld.get("startDate")); title=ld.get("name",title)
        images=ld.get("image") or []
        image=images[0] if isinstance(images,list) and images else images if isinstance(images,str) else ""
    else:
        # The current public event page uses the address link beside the
        # heading and a named date element, not a single combined header.
        addr=doc.xpath('//a[i[contains(concat(" ",normalize-space(@class)," ")," icon-location ")]]')
        date_text=xtext(doc,'//*[@id="li_fecha_inicio"]')
        if addr and date_text:
            point=event_coordinates(doc,address_link=addr[0])
            location=clean(addr[0].text_content())
            venue=xtext(addr[0],'.//strong[1]') or location
            start=dates_from_text(date_text,now.date())
        else:
            h=doc.xpath('//h1[1]')
            if not h: raise ValueError("Ficha Passline incompleta")
            header=h[0].getparent()
            for _ in range(3):
                value=clean(header.text_content())
                if "Uruguay" in value and dates_from_text(value,now.date()): break
                if header.getparent() is not None: header=header.getparent()
            lines=[clean(t) for t in header.itertext() if clean(t)]
            point=event_coordinates(doc)
            addresses=[t for t in lines if "uruguay" in norm(t) and location_area(t,point)[0]]
            if not addresses: return None
            location=addresses[0]; venue=old.get("venue",location)
            start=dates_from_text(clean(header.text_content()),now.date())
        image=xtext(doc,'//meta[@property="og:image"]/@content')
    if not start or not location_area(location,point)[0]: return None
    rows=doc.xpath('//tr[td and (td//select or contains(translate(., "AGOTADO", "agotado"),"agotado"))]')
    tickets=None
    if rows:
        tickets=[]
        currency=None
        if ld and isinstance(ld.get("offers"),dict): currency=ld["offers"].get("priceCurrency")
        # Only infer pesos for the official Uruguay storefront and a local event.
        country=xtext(doc,'//a[contains(concat(" ",normalize-space(@class)," ")," cambiar ")]')
        if not currency and norm(country)=="uruguay":currency="UYU"
        for row in rows:
            cells=row.xpath('./td')
            if len(cells)<2: continue
            name=clean(cells[0].text_content()); value=clean(cells[1].text_content())
            opts=row.xpath('.//select[not(@disabled)]/option[not(@disabled)]')
            avail=any(v.isdigit() and int(v)>0 for o in opts if (v:=o.get("value","").split("|")[0]))
            status="sold_out" if re.search(r'agotad|sold out',norm(row.text_content())) else "available" if avail else "unknown"
            # Passline sometimes uses an unqualified dollar sign. Don't infer its currency.
            t=ticket(name,explicit_price(value,default=currency if currency in {"USD","UYU"} else None),status,name)
            if t: tickets.append(t)
        if not tickets: tickets=None  # Unreadable prices are not evidence of sold-out tickets.
    age=re.search(r"\(\+(\d{2})\)",title)
    e=make_event("Passline",url,re.sub(r"\s*\(\+\d{2}\)\s*$","",title),location,venue,*start,image,tickets,now,old,point=point)
    if e and age:e["age"]=int(age[1])
    return e

def cobra_tickets(doc):
    """Read the public ticket selection panel, never choose a quantity."""
    if not doc.xpath('//h3[normalize-space(.)="Tu compra"]'): return None
    rows=doc.xpath('//div[contains(concat(" ",normalize-space(@class)," ")," group ") and ./div//h3[contains(concat(" ",normalize-space(@class)," ")," text-md ")]]')
    tickets=[]
    for row in rows:
        name=xtext(row,'.//h3[contains(concat(" ",normalize-space(@class)," ")," text-md ")][1]')
        label=xtext(row,'.//h3[1]')
        if not name:continue
        # Some cards show "Próximamente Lote 4" as marketing copy below
        # an AVAILABLE Lote 3. Only the button or explicit status badge counts.
        plus=row.xpath('.//button[normalize-space(.)="+" and not(@disabled) and not(@aria-disabled="true")]')
        badge=norm(xtext(row,'.//div[contains(concat(" ",normalize-space(@class)," ")," rounded-full ") and contains(concat(" ",normalize-space(@class)," ")," text-xs ")]'))
        if plus:status="available"
        elif re.search(r'\bagotad',badge):status="sold_out"
        elif re.search(r'proximamente',badge):status="upcoming"
        else:status="unknown"
        # In the official Uruguayan storefront "$" means UYU; U$S is USD.
        currency="UYU" if xtext(doc,'//meta[@property="og:locale"]/@content')=="es_UY" else None
        value=xtext(row,'.//p[small]')
        free=bool(re.fullmatch(r'(?:gratis|entrada libre|gratuita)',norm(value)))
        price=(0,"UYU") if free else explicit_price(value,default=currency)
        descriptions=[clean(p.text_content()) for p in row.xpath('.//p[not(small)]')]
        description=clean(" ".join([label,*descriptions]))
        t=ticket(name,price,status,description,explicitly_free=free)
        if t is None and status in {"sold_out","upcoming","available"}:
            # The site intentionally hides the amount of future/sold-out lots.
            # Retain their status without inventing an amount or marking free.
            t=ticket(name,(1,"UYU"),status,description)
            t.update(amount=None,currency=None,freeForAll=False)
        if t:
            condition=clean(" ".join(([label] if label and label!=name and RESTRICTED.search(norm(label)) else [])+descriptions))
            if condition:t["condition"]=condition
            tickets.append(t)
    return tickets or None

def parse_cobra(doc,url,now,old):
    old=old or {}
    title=xtext(doc,'//meta[@property="og:title"]/@content') or xtext(doc,'//h1[1]')
    # The public HTML uses local timestamps with a space, not UTC.
    stamps=list(dict.fromkeys(doc.xpath('//time[@datetime][ancestor::h3 or ancestor::p]/@datetime')))
    starts=[d for v in stamps if (d:=dates_from_iso(v.replace(" ","T",1)))]
    if not starts: raise ValueError("Ficha CobraTicket sin fecha")
    start=starts[0]
    range_labels={norm(xtext(n,'.')) for n in doc.xpath('//*[not(*) and (normalize-space(.)="Desde" or normalize-space(.)="Hasta" or normalize-space(.)="DESDE" or normalize-space(.)="HASTA")]')}
    end=starts[1] if len(starts)==2 and {"desde","hasta"}<=range_labels else None
    if (end or start)[0]<now.date().isoformat():return "removed"
    # Location text comes from the map-pin block, not event descriptions
    # or related events. Both mobile/desktop copies share this structure.
    blocks=doc.xpath('//div[div/*[local-name()="svg" and contains(concat(" ",normalize-space(@class)," ")," icon-tabler-map-pin ")]]/div[p]')
    if not blocks:raise ValueError("Ficha CobraTicket sin dirección")
    addr=[clean(n.text_content()) for n in blocks[0].xpath('./p') if clean(n.text_content())]
    if not addr:raise ValueError("Ficha CobraTicket sin dirección")
    venue=addr[0]
    location=" ".join(addr)
    # Montoya is part of La Barra (Ministerio de Ambiente, ficha IAR
    # Parador Montoya, Maldonado); Narbona is a known Manantiales venue.
    if "montoya" in norm(location) and "maldonado" in norm(location):location="La Barra "+location
    if "narbona" in norm(venue) and "camino de la vid" in norm(location):location="Manantiales "+location
    point=event_coordinates(doc)
    image=xtext(doc,'//meta[@property="og:image"]/@content')
    labels={norm(xtext(p,'.')):xtext(p,'following-sibling::p[1]') for p in doc.xpath('//p[normalize-space(.)="Categoría" or normalize-space(.)="Edad"]')}
    cat=norm(labels.get("categoria",""))
    # Multi-night passes are separate packages, not a new single event.
    # Keep genuinely multi-day festivals/exhibitions, e.g. DEX.
    if re.search(r'^\s*(?:combo\b|acceso full verano\b|abono\b|pack\b)',norm(title)) and (end or "acceso full verano" in norm(title)):return "removed"
    tickets=cobra_tickets(doc)
    # make_event handles retention of old verified prices if the selector is
    # unavailable, geographic range, and stable event IDs.
    e=make_event("CobraTicket",url,title,location,venue,*start,image,tickets,now,old,point=point,end_date=end[0] if end else None,end_time=end[1] if end else None)
    if not e:return None
    e["category"]={"fiestas":"Fiesta","musica":"Concierto","teatro":"Teatro","deportes":"Deporte","otros":"Otros"}.get(cat,e["category"])
    if e["category"]=="Fiesta" and category(title)=="Sunset":e["category"]="Sunset"
    if end and end[0]!=start[0]:e["dateRange"]=True
    if e["category"] in {"Fiesta","Electrónica"} and "00:00"<=e["time"]<"06:00":e["nightDate"]=(dt.date.fromisoformat(e["date"])-dt.timedelta(days=1)).isoformat()
    age=re.search(r"\+\s*(\d{1,2})",labels.get("edad",""))
    if age:e["age"]=int(age[1])
    return e

def cobra_listing(doc,base):
    # The public /eventos page lists future cards then "Eventos pasados".
    # The history has hundreds of pages; never scrape that archive.
    result=[]
    for a in doc.xpath('//a[@href and .//time and not(preceding::h2[normalize-space(.)="Eventos pasados"])]'):
        if url:=canonical(a.get("href"),"CobraTicket",base):
            if url not in result:result.append(url)
    return result

PARSERS={"CobraTicket":parse_cobra,"Entraste":parse_entraste,"RedTickets":parse_red,"Passline":parse_passline}

class AccessDenied(Exception): pass
class Fetcher:
    def __init__(self):
        self.robots={}; self.blocked=set()
        self.red_pw=None; self.red_browser=None; self.red_page=None
        self.red_render_unavailable=False
        self.cobra_page=None; self.cobra_render_unavailable=False
    def render_red(self,url,location_only=False):
        if "RedTickets" in self.blocked: raise AccessDenied("Fuente detenida")
        # If browser startup fails, stop its Playwright context before any
        # future static reads. Do not repeatedly start the broken browser.
        if self.red_render_unavailable: return None
        if self.red_page is None:
            try:
                from playwright.sync_api import sync_playwright
                if self.red_browser is None:
                    self.red_pw=sync_playwright().start()
                    self.red_browser=self.red_pw.chromium.launch(headless=True)
                self.red_page=self.red_browser.new_page(user_agent=AGENT)
            except Exception:
                self.red_render_unavailable=True
                self.close()
                raise
        page=self.red_page
        response=page.goto(url,wait_until="domcontentloaded",timeout=20000)
        if response and response.status in (401,403,429,503):
            self.blocked.add("RedTickets"); raise AccessDenied(f"HTTP {response.status}")
        if urllib.parse.urlsplit(page.url).hostname not in SOURCES["RedTickets"]["hosts"]: raise AccessDenied("Redirección fuera de fuente")
        if re.search(r"security verification|just a moment|captcha",page.title()+" "+page.locator("body").inner_text()[:1200],re.I):
            self.blocked.add("RedTickets"); raise AccessDenied("Verificación de seguridad")
        if location_only:
            try:
                page.locator('iframe[src*="google.com/maps"],iframe[src*="openstreetmap.org"]').first.wait_for(state="attached",timeout=4000)
            except Exception:pass
            return parse_doc(page.content())
        # The ticket dropdown is public. A recurring event first requires a
        # date (and sometimes time); these choices only reveal the ticket list.
        # Never select a ticket, change quantity, submit a form or buy anything.
        scope=None
        date_select=page.locator("#comboDate")
        time_select=page.locator("#comboTime")
        if date_select.count() and date_select.locator("option").count()>1:
            today=dt.datetime.now(ZONE).date()
            dates=[]
            for option in date_select.locator("option").all():
                value=option.get_attribute("value")
                parsed=dates_from_text(option.text_content() or "",today)
                if value not in (None,"","0") and parsed and parsed[0]>=today.isoformat() and option.is_enabled():
                    dates.append((parsed[0],value))
            if not dates:return None
            chosen_date,chosen_value=min(dates)
            current=date_select.input_value()
            if current!=chosen_value:
                # If another function already has a populated ticket list, do
                # not risk reading its stale prices while a request is pending.
                if current not in ("","0") or not date_select.is_visible():return None
                date_select.select_option(value=chosen_value,timeout=5000)
            try:time_select.locator('option[value]:not([value="0"]):not([value=""])').first.wait_for(state="attached",timeout=6000)
            except Exception:return None
            times=[]
            for option in time_select.locator("option").all():
                value=option.get_attribute("value")
                label=clean(option.text_content() or "")
                if value not in (None,"","0") and re.fullmatch(r"\d{2}:\d{2}",label) and option.is_enabled():times.append((label,value))
            if not times:return None
            current=time_select.input_value()
            current_time=next((label for label,value in times if value==current),None)
            if current_time is None:
                if current not in ("","0") or not time_select.is_visible():return None
                current_time,value=min(times)
                time_select.select_option(value=value,timeout=5000)
            scope=(chosen_date,current_time)
        try:
            page.locator('#comboTicket option[value]:not([value="0"]):not([value=""])').first.wait_for(state="attached",timeout=10000)
        except Exception:return None
        if not page.locator('#comboTicket').count():return None
        # The source sometimes uses radio labels instead of a visible select;
        # the populated public dropdown still lists the available ticket tiers.
        doc=parse_doc(page.content())
        if scope:
            doc.set("data-saliste-performance-date",scope[0])
            doc.set("data-saliste-performance-time",scope[1])
        return doc
    def render_cobra(self,url):
        if "CobraTicket" in self.blocked:raise AccessDenied("Fuente detenida")
        if self.cobra_render_unavailable:return None
        if self.cobra_page is None:
            try:
                from playwright.sync_api import sync_playwright
                if self.red_browser is None:
                    self.red_pw=sync_playwright().start()
                    self.red_browser=self.red_pw.chromium.launch(headless=True)
                self.cobra_page=self.red_browser.new_page(user_agent=AGENT)
            except Exception:
                self.cobra_render_unavailable=True
                self.close()
                raise
        page=self.cobra_page
        response=page.goto(url,wait_until="domcontentloaded",timeout=15000)
        if response and response.status in (401,403,429,503):
            self.blocked.add("CobraTicket");raise AccessDenied(f"HTTP {response.status}")
        if urllib.parse.urlsplit(page.url).hostname not in SOURCES["CobraTicket"]["hosts"]:raise AccessDenied("Redirección fuera de fuente")
        if re.search(r"security verification|just a moment|captcha",page.title()+" "+page.locator("body").inner_text()[:1200],re.I):
            self.blocked.add("CobraTicket");raise AccessDenied("Verificación de seguridad")
        # On the verified event page this button opens the public ticket
        # listing. Never select a ticket, add to a cart or continue payment.
        button=page.get_by_role("button",name="Comprar",exact=True).first
        if not button.count():return None
        button.click(timeout=5000)
        # Wait for tickets, not for a checkout or account.
        try:page.get_by_role("heading",name="Tu compra",exact=True).wait_for(timeout=5000)
        except Exception:return None
        if urllib.parse.urlsplit(page.url).hostname not in SOURCES["CobraTicket"]["hosts"]:raise AccessDenied("Redirección fuera de fuente")
        try:page.locator("h3.text-md").first.wait_for(state="visible",timeout=5000)
        except Exception:return None
        return parse_doc(page.content())
    def close(self):
        browser,pw=self.red_browser,self.red_pw
        self.red_page=None; self.cobra_page=None; self.red_browser=None; self.red_pw=None
        if browser is not None:
            with suppress(Exception): browser.close()
        if pw is not None:
            with suppress(Exception): pw.stop()
    def get(self,url,source,robot=False):
        p=urllib.parse.urlsplit(url)
        if p.scheme!="https" or p.hostname not in SOURCES[source]["hosts"]: raise ValueError("URL fuera de la fuente")
        if source in self.blocked: raise AccessDenied("Fuente detenida por límite o bloqueo")
        origin=f"{p.scheme}://{p.netloc}"
        if not robot:
            if origin not in self.robots:
                rp=urllib.robotparser.RobotFileParser()
                try: rp.parse(self.get(origin+"/robots.txt",source,robot=True).splitlines())
                except urllib.error.HTTPError as er:
                    if er.code not in (404,410): raise
                    rp.parse([])
                self.robots[origin]=rp
            if not self.robots[origin].can_fetch(AGENT,url): raise AccessDenied("robots.txt no permite el acceso")
        time.sleep(.65)
        req=urllib.request.Request(url,headers={"User-Agent":AGENT,"Accept":"text/html,application/xhtml+xml,text/plain"})
        try:
            with urllib.request.urlopen(req,timeout=20) as resp:
                if urllib.parse.urlsplit(resp.geturl()).hostname not in SOURCES[source]["hosts"]: raise AccessDenied("Redirección fuera de la fuente")
                body=resp.read(8_000_001)
                if len(body)>8_000_000: raise ValueError("Respuesta demasiado grande")
                text=body.decode(resp.headers.get_content_charset() or "utf-8",errors="replace")
                if re.search(r'<title>\s*(?:just a moment|attention required)|performing security verification|cf-chl',text[:30000],re.I):
                    self.blocked.add(source); raise AccessDenied("Verificación de seguridad")
                return text
        except urllib.error.HTTPError as er:
            if er.code in (401,403,429,503): self.blocked.add(source); raise AccessDenied(f"HTTP {er.code}; no se reintenta") from er
            raise

def links(doc,source,base,filter_location=False):
    found=[]
    for a in doc.xpath('.//a[@href]'):
        url=canonical(a.get("href"),source,base)
        if not url: continue
        if filter_location:
            parents=a.xpath('ancestor::article[1]')
            if not parents: continue
            text=clean(parents[0].text_content())
            if not area_for(text): continue
        if url not in found: found.append(url)
    return found

def passline_read(fetcher,url):
    # Reuse public event pages already read during discovery in this refresh.
    if not hasattr(fetcher,"passline_docs"): fetcher.passline_docs={}
    if url not in fetcher.passline_docs:
        fetcher.passline_docs[url]=parse_doc(fetcher.get(url,"Passline"))
    return fetcher.passline_docs[url]

def passline_related(doc,base):
    """Only explicit public venue/producer links on the official event site."""
    result=[]
    for href in doc.xpath('//a[@href]/@href'):
        try:
            p=urllib.parse.urlsplit(urllib.parse.urljoin(base,href))
            if p.scheme not in {"https","http"} or p.hostname not in {"www.passline.com","passline.com"} or p.username or p.password or p.port not in (None,443,80):continue
            if not re.fullmatch(r"/(?:venue|productora)/[A-Za-z0-9_-]+/?",p.path):continue
            u="https://www.passline.com"+p.path.rstrip("/")
            if u not in result:result.append(u)
        except (ValueError,TypeError):continue
    return result

def passline_listing(fetcher,known=(),now=None):
    # Discover via published venue calendars and the local events we already
    # know. Respect robots.txt / access restrictions; never bypass a challenge.
    slot=int((now or dt.datetime.now(ZONE)).timestamp())//3600
    existing=list(dict.fromkeys(u for v in known if (u:=canonical(v,"Passline"))))
    if len(existing)>PASSLINE_KNOWN_BUDGET:
        start=(slot*PASSLINE_KNOWN_BUDGET)%len(existing)
        existing=(existing[start:]+existing[:start])[:PASSLINE_KNOWN_BUDGET]
    queue=list(PASSLINE_LISTINGS)
    found=[]; seen=set()
    # Known event pages link to more shows by the same venue and producer.
    for u in existing:
        try:
            doc=passline_read(fetcher,u)
            for v in passline_related(doc,u):
                if v not in queue:queue.append(v)
        except AccessDenied:raise
        except Exception as e:print(f"Passline ficha {u}: {e}",file=sys.stderr)
    # Always inspect the confirmed venue calendars; rotate other calendars
    # if their number grows beyond the hourly budget.
    other=queue[len(PASSLINE_LISTINGS):]
    budget=PASSLINE_LIST_BUDGET-len(PASSLINE_LISTINGS)
    if len(other)>budget:
        start=(slot*budget)%len(other)
        queue=list(PASSLINE_LISTINGS)+(other[start:]+other[:start])[:budget]
    for u in queue:
        if u in seen:continue
        seen.add(u)
        try:
            doc=passline_read(fetcher,u)
            found.extend(links(doc,"Passline",u))
        except AccessDenied:raise
        except Exception as e:print(f"Passline cartelera {u}: {e}",file=sys.stderr)
    # The event parser independently verifies geographic eligibility and date.
    return list(dict.fromkeys(found))


def red_city_url(city):
    return "https://www.redtickets.uy/busqueda?,,"+urllib.parse.quote(city,safe="")+",0"

def red_city_links(fetcher,city):
    return red_search_links(fetcher,red_city_url(city))[0]

def red_search_links(fetcher,root):
    root_query=urllib.parse.unquote(urllib.parse.urlsplit(root).query)
    queue=[root]; seen=set(); found=[]; likely=[]
    while queue and len(seen)<12:
        q=queue.pop(0)
        if q in seen:continue
        seen.add(q)
        doc=parse_doc(fetcher.get(q,"RedTickets"))
        found.extend(links(doc,"RedTickets",q))
        for article in doc.xpath('//article'):
            label=norm(article.text_content())
            # Prioritize possible local rural venues, but never use hints
            # as evidence of their geographic location.
            if area_for(label) or re.search(r"\b(chacra|carpa|campo|san vicente|santa monica|eden rock|ruta 10|ruta 104|ruta 9|balneario|punta ballena|punta colorada)\b",label):
                likely.extend(links(article,"RedTickets",q))
        for href in doc.xpath('//a[@href]/@href'):
            p=urllib.parse.urlsplit(urllib.parse.urljoin(q,href))
            query=urllib.parse.unquote(p.query)
            if p.scheme=="https" and p.hostname in SOURCES["RedTickets"]["hosts"] and p.path=="/busqueda" and re.fullmatch(re.escape(root_query)+r",\d+",query):
                page=urllib.parse.urlunsplit((p.scheme,p.netloc,p.path,urllib.parse.quote(p.query,safe=",%=&+"),""))
                if page not in seen and page not in queue:queue.append(page)
    return list(dict.fromkeys(found)),list(dict.fromkeys(likely))

def discover(fetcher,source,now=None,known_urls=()):
    root=SOURCES[source]["root"]
    if source=="Passline": return passline_listing(fetcher,known_urls,now)
    doc=parse_doc(fetcher.get(root,source))
    if source=="Entraste": return links(doc,source,root)
    if source=="CobraTicket": return cobra_listing(doc,root)
    found=links(doc,source,root,filter_location=True)
    # Verified against the public UI: /busqueda?,,Maldonado,0.
    # The former text-search parameter missed concerts whose names did not
    # mention their city. Use the locality slot, leaving category unrestricted.
    for city in RED_CITIES:
        try: found.extend(red_city_links(fetcher,city))
        except AccessDenied: raise
        except Exception as e: print(f"RedTickets búsqueda {city}: {e}",file=sys.stderr)
    # Never discard an unfamiliar venue based only on its card text. The
    # event detail may have a map even when the list has no recognized city.
    found.extend(links(doc,source,root))
    # The official category filter works without a selected city. Scan its
    # published pages as an additional discovery route. Only a rotating
    # bounded slice of unfamiliar national listings is probed each hour.
    broad=[]
    for category_id in RED_BROAD_CATEGORIES:
        try:
            category_links,likely=red_search_links(fetcher,"https://www.redtickets.uy/busqueda?,,,"+str(category_id))
            found.extend(likely)
            broad.extend(category_links)
        except AccessDenied: raise
        except Exception as e: print(f"RedTickets categoría {category_id}: {e}",file=sys.stderr)
    existing=set(found)
    broad=list(dict.fromkeys(u for u in broad if u not in existing))
    if broad:
        slot=int((now or dt.datetime.now(ZONE)).timestamp())//3600
        start=(slot*RED_BROAD_BUDGET)%len(broad)
        found.extend((broad[start:]+broad[:start])[:RED_BROAD_BUDGET])
    return list(dict.fromkeys(found))

def merge(data, source, updates, now):
    events={event_key(e):e for e in data["events"] if event_key(e)}
    for key,v in updates.items():
        if v=="removed": events.pop(key,None)
        elif isinstance(v,dict): events[key]=v
    today=now.date().isoformat()
    def still_open(e):
        if (e.get("endDate") or e["date"])<today: return False
        if e.get("endAt"):
            try: return dt.datetime.fromisoformat(e["endAt"])>now
            except ValueError: pass
        return True
    data["events"]=sorted([e for e in events.values() if still_open(e)],key=lambda e:(e["date"],e["time"],e["id"]))

def migrate_local_times(data):
    """Migrate legacy Entraste ISO (UTC wall clock) records once, including cached records."""
    for e in data["events"]:
        if e.get("timeZone")=="America/Montevideo": continue
        if e.get("source")=="Entraste" and e.get("time"):
            original_date=e["date"]
            start=dates_from_iso(original_date+"T"+e["time"]+":00Z")
            if start:
                e["date"],e["time"]=start
                e.pop("nightDate",None)
                if "00:00"<=e["time"]<"06:00" and e.get("category") in {"Fiesta","Electrónica"}:
                    e["nightDate"]=(dt.date.fromisoformat(e["date"])-dt.timedelta(days=1)).isoformat()
                if e.get("endAt"):
                    end=dt.datetime.fromisoformat(e["endAt"]).replace(tzinfo=dt.timezone.utc).astimezone(ZONE)
                    e["endAt"]=end.isoformat(timespec="seconds")
                    e["endDate"]=end.date().isoformat()
                elif e.get("endDate")==original_date:
                    e["endDate"]=e["date"]
        e["timeZone"]="America/Montevideo"
    data["timeZone"]="America/Montevideo"
    data["events"].sort(key=lambda e:(e["date"],e.get("time",""),e["id"]))
    return data

def refresh_urls(existing,candidates,now):
    """Keep refreshes bounded while reserving room for unfamiliar event URLs."""
    known=list(dict.fromkeys(e["url"] for e in existing.values()))
    new=list(dict.fromkeys(u for u in candidates if u not in set(known)))
    if len(known)+len(new)<=MAX_LINKS:return known+new
    new_budget=min(len(new),max(MAX_LINKS//3,MAX_LINKS-len(known)))
    known_budget=MAX_LINKS-new_budget
    if len(known)<known_budget:new_budget=min(len(new),MAX_LINKS-len(known))
    slot=int(now.timestamp())//3600
    def rotated(items,budget):
        if budget>=len(items):return items
        if not budget:return []
        start=(slot*budget)%len(items)
        return (items[start:]+items[:start])[:budget]
    return rotated(known,known_budget)+rotated(new,new_budget)

def refresh(data,fetcher,now):
    migrate_local_times(data)
    data["updateMode"]="hourly"
    data["lastAttemptAt"]=now.isoformat(timespec="seconds")
    data["publishedAt"]=data["lastAttemptAt"]
    status=data.setdefault("sources",{})
    successful=0
    for source in SOURCES:
        report={"attemptedAt":data["lastAttemptAt"], "status":"partial", "checked":0,"discovered":0,"priceChecked":0}
        previous=status.get(source,{})
        if "lastSuccessAt" in previous: report["lastSuccessAt"]=previous["lastSuccessAt"]
        existing={event_key(e):e for e in data["events"] if e["source"]==source and (e.get("endDate") or e["date"])>=now.date().isoformat()}
        candidates=[]; discovery=False; errors=0
        try:
            candidates=discover(fetcher,source,now,[e["url"] for e in existing.values()])
            report["discovered"]=len(candidates)
            discovery=bool(candidates)
        except Exception as e:
            print(f"{source}: listado no disponible: {e}",file=sys.stderr)
            errors+=1
            if isinstance(e,AccessDenied): fetcher.blocked.add(source)
        urls=refresh_urls(existing,candidates,now)
        updates={}; map_render_budget=8
        for u in urls:
            if source in fetcher.blocked: break
            key=event_key({"source":source,"url":u})
            if not key: continue
            try:
                doc=passline_read(fetcher,u) if source=="Passline" else parse_doc(fetcher.get(u,source))
                e=PARSERS[source](doc,u,now,existing.get(key))
                # Rendering is optional enrichment, not a prerequisite for
                # publishing metadata that was already verified statically.
                try:
                    if source=="RedTickets" and e is None and map_render_budget and event_coordinates(doc) is None:
                        # Map widgets can populate only after the normal event page loads.
                        # Limit additional browser reads to plausible local addresses.
                        address=norm(xtext(doc,'//*[contains(@id,"TXTADDRESS")]/text()'))
                        if re.search(r"\b(maldonado|san vicente|santa monica|eden rock|ruta 10|ruta 104|chacra|carpa|campo|punta ballena|punta colorada)\b",address):
                            map_render_budget-=1
                            rendered=fetcher.render_red(u,location_only=True)
                            if rendered is not None:e=parse_red(rendered,u,now,existing.get(key),rendered=True)
                    if source=="CobraTicket" and isinstance(e,dict) and e.get("priceCheckedAt")!=data["lastAttemptAt"]:
                        rendered=fetcher.render_cobra(u)
                        if rendered is not None:
                            fresh=parse_cobra(rendered,u,now,e)
                            if isinstance(fresh,dict):e=fresh
                            elif fresh=="removed":e=fresh
                    if source=="RedTickets" and isinstance(e,dict) and e.get("priceCheckedAt")!=data["lastAttemptAt"]:
                        rendered=fetcher.render_red(u)
                        if rendered is not None:
                            fresh=parse_red(rendered,u,now,existing.get(key),rendered=True)
                            if isinstance(fresh,dict):
                                if e.get("coordinates") and not fresh.get("coordinates"):
                                    for field in ("area","venue","coordinates","locationApproximate"):
                                        if field in e:fresh[field]=e[field]
                                e=fresh
                            elif fresh is not None:e=fresh
                except AccessDenied as exc:
                    print(f"{source}: {exc}",file=sys.stderr)
                    errors+=1; fetcher.blocked.add(source)
                except Exception as exc:
                    print(f"{source}: {u}: lectura adicional no disponible: {exc}",file=sys.stderr)
                    errors+=1
                report["checked"]+=1
                if e=="removed" or isinstance(e,dict): updates[key]=e
                if isinstance(e,dict) and e.get("priceCheckedAt")==data["lastAttemptAt"]: report["priceChecked"]+=1
            except AccessDenied as exc:
                print(f"{source}: {exc}",file=sys.stderr); errors+=1; break
            except Exception as exc:
                print(f"{source}: {u}: {exc}",file=sys.stderr); errors+=1
        if report["checked"]:
            report["lastSuccessAt"]=data["lastAttemptAt"]; successful+=1
        local_count=sum(isinstance(e,dict) for e in updates.values())
        complete_prices=(report["priceChecked"]>=local_count and local_count>0) if source=="CobraTicket" else bool(report["priceChecked"])
        report["status"]="ok" if discovery and not errors and report["checked"]>=len(urls) and complete_prices else "partial" if report["checked"] else "unavailable"
        status[source]=report
        merge(data,source,updates,now)
        print(source, report)
    if successful: data["updatedAt"]=now.date().isoformat()
    return data

def main():
    arg=argparse.ArgumentParser()
    arg.add_argument("--catalog",type=Path,default=ROOT/"events.json")
    arg.add_argument("--dry-run",action="store_true")
    a=arg.parse_args()
    data=json.loads(a.catalog.read_text())
    initial_count=len(data["events"])
    fetcher=Fetcher()
    try: result=refresh(data,fetcher,dt.datetime.now(ZONE))
    finally: fetcher.close()
    print(f"{initial_count} eventos anteriores; {len(result['events'])} vigentes")
    if not a.dry_run:
        temp=a.catalog.with_suffix(".tmp")
        temp.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
        temp.replace(a.catalog)

if __name__=="__main__": main()
