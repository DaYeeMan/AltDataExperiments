from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from io import BytesIO
import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen
from xml.etree import ElementTree
from zipfile import ZipFile

DATA = Path(__file__).resolve().parents[1] / "data"
ARCHIVE = "https://single-runs-api.open-meteo.com/v1/forecast"
GFS_BUCKET = "https://noaa-gfs-bdp-pds.s3.amazonaws.com"
PRICE_SAMPLE = "https://x01.frd-data.com/frd_sample_futures_ZC.zip"
SITES = [
    ("Central Iowa", 42.0, -93.6),
    ("Central Illinois", 40.1, -89.0),
    ("Eastern Nebraska", 41.1, -97.5),
    ("Southern Minnesota", 44.0, -94.0),
    ("Central Indiana", 40.2, -86.1),
]


def cache_run(day):
    params = {
        "latitude": ",".join(str(site[1]) for site in SITES),
        "longitude": ",".join(str(site[2]) for site in SITES),
        "models": "ncep_gfs013",
        "run": f"{day}T00:00",
        "daily": "temperature_2m_max,precipitation_sum",
        "forecast_days": 8,
        "timezone": "GMT",
    }
    url = f"{ARCHIVE}?{urlencode(params)}"
    with urlopen(url, timeout=30) as response:
        points = json.load(response)
    if len(points) != len(SITES):
        raise ValueError(f"Wrong point count for {day}")

    prefix = f"gfs.{day:%Y%m%d}/00/atmos/gfs.t00z.pgrb2.0p25.f"
    listing = f"{GFS_BUCKET}?{urlencode({'list-type': 2, 'prefix': prefix})}"
    with urlopen(listing, timeout=20) as response:
        objects = ElementTree.fromstring(response.read())
    if objects.findtext("{*}IsTruncated") != "false":
        raise ValueError(f"Incomplete GFS object list for {day}")
    timestamps = {obj.findtext("{*}Key"): obj.findtext("{*}LastModified")
                  for obj in objects.findall("{*}Contents")}
    hours = [*range(72, 121), *range(123, 193, 3)]
    metadata = {str(hour): timestamps[f"{prefix}{hour:03}"] for hour in hours}

    source = {"run": f"{day}T00:00:00Z", "sites": SITES, "points": points,
              "url": url, "gfs_list_url": listing, "gfs_last_modified_utc": metadata}
    (DATA / f"gfs-{day}.json").write_text(json.dumps(source, indent=2), encoding="utf-8")
    print(day, max(metadata.values()), flush=True)


def cache_prices():
    with urlopen(PRICE_SAMPLE, timeout=45) as response:
        body = response.read()
    with ZipFile(BytesIO(body)) as archive:
        for name in ("ZC_Z26_1min_sample.csv", "_readme_documentation.txt"):
            (DATA / name).write_bytes(archive.read(name))


if __name__ == "__main__":
    DATA.mkdir(exist_ok=True)
    cache_prices()
    start = date(2026, 7, 5)
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(cache_run, [start + timedelta(days=i) for i in range(27)]))
