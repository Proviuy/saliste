"""Refresh the public BCU reference exchange rate via Frankfurter (no API key)."""
import datetime as dt
import json
import math
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[1]
ENDPOINT="https://api.frankfurter.dev/v2/providers/bcu/rate/usd/uyu"
SOURCE="BCU"
ZONE=ZoneInfo("America/Montevideo")

def validate(payload,today):
    if not isinstance(payload,dict) or payload.get("base")!="USD" or payload.get("quote")!="UYU":
        raise ValueError("Par de monedas inesperado")
    rate=payload.get("rate")
    if isinstance(rate,bool) or not isinstance(rate,(float,int)) or not math.isfinite(rate) or not 0<rate<10000:
        raise ValueError("Cotización inválida")
    day=dt.date.fromisoformat(payload["date"])
    if day.isoformat()!=payload["date"] or day>today:
        raise ValueError("Fecha inválida o futura")
    return {"base":"USD","quote":"UYU","rate":rate,"date":day.isoformat(),"source":SOURCE}

def select_quote(old,payload,today):
    fresh=validate(payload,today)
    if old and fresh["date"]<old.get("date",""):
        return old
    return fresh

def fetch_quote():
    req=urllib.request.Request(ENDPOINT,headers={"Accept":"application/json","User-Agent":"Saliste/1.5"})
    with urllib.request.urlopen(req,timeout=15) as response:
        body=response.read(100001)
        if len(body)>100000:raise ValueError("Respuesta demasiado grande")
        return json.loads(body)

def main():
    path=ROOT/"exchange.json"
    old=json.loads(path.read_text())
    try:
        data=select_quote(old,fetch_quote(),dt.datetime.now(ZONE).date())
        if data==old:
            print("Se conserva la cotización del",old["date"])
            return
        temp=path.with_suffix(".tmp")
        temp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n")
        temp.replace(path)
        print("Cotización BCU:",data["rate"],"del",data["date"])
    except Exception as exc:
        # A temporary failure must not erase a verified rate or change its date.
        print("::warning::Cotización no actualizada; se conserva el último dato: "+str(exc))

if __name__=="__main__":main()
