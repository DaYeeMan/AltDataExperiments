from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

DATA = Path(__file__).resolve().parents[1] / "data"
USDA = "https://agtransport.usda.gov/resource/"
CWMS = "https://cwms-data.usace.army.mil/cwms-data/timeseries"
HML = "https://mesonet2.agron.iastate.edu/cgi-bin/request/hml.py"


def download(url, parameters):
    url = f"{url}?{urlencode(parameters)}"
    request = Request(url, headers={"User-Agent": "Mozilla/5.0",
                                    "Accept": "application/json;version=2"})
    with urlopen(request, timeout=45) as response:
        return response.read()


def fetch_usda(dataset, where, fields):
    body = download(USDA + dataset + ".json", {
        "$select": fields,
        "$where": where + " AND year between 2017 and 2024",
        "$order": "date asc, :id asc",
        "$limit": 10000,
    })
    rows = json.loads(body)
    if not 0 < len(rows) < 10000:
        raise ValueError(f"Unexpected result count for {dataset}: {len(rows)}")
    return rows


def fetch_stage():
    return json.loads(download(CWMS, {
        "office": "MVM", "name": "MS126.Stage.Inst.1Day.0.MVM-PUB", "unit": "ft",
        "begin": "2022-05-01T00:00:00Z", "end": "2024-12-01T00:00:00Z",
        "page-size": 2000,
    }))


def fetch_forecasts(year):
    body = download(HML, {"station": "MEMT1", "sts": f"{year}-05-01T00:00Z",
                          "ets": f"{year}-12-01T00:00Z", "fmt": "csv",
                          "kind": "forecasts", "tz": "UTC"})
    if not body.startswith(b"station,issued[UTC],") or len(body.splitlines()) < 2:
        raise ValueError(f"Unexpected NWS forecast response for {year}")
    (DATA / f"hml-{year}-forecasts.csv").write_bytes(body)
    return len(body.splitlines()) - 1


def main():
    DATA.mkdir(exist_ok=True)
    (DATA / "retrieved_utc.txt").write_text(datetime.now(timezone.utc).isoformat() + "\n")
    with ThreadPoolExecutor() as pool:
        jobs = {
            "freight": pool.submit(fetch_usda, "deqi-uken",
                                   "location='Cairo-Memphis'", "date,week,year,location,rate"),
            "basis": pool.submit(fetch_usda, "v85y-3hep",
                                 "commodity in ('Corn','Soybeans') AND market_name in ('Illinois','Gulf - Louisiana')",
                                 "date,week,year,market_name,market_type,commodity,bid,contract_month,futures_price,basis,source"),
            "stage": pool.submit(fetch_stage),
        }
        for name, job in jobs.items():
            rows = job.result()
            (DATA / f"{name}.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
            print(name, len(rows.get("values", [])) if name == "stage" else len(rows))
        for year, count in zip(range(2022, 2025), pool.map(fetch_forecasts, range(2022, 2025))):
            print(f"NWS forecasts {year}: {count} rows")


if __name__ == "__main__":
    main()
