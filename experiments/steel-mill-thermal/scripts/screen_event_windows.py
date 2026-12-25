"""Screen Landsat coverage for configured event windows on existing footprints."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import json
from time import sleep
from urllib.error import URLError

from rasterio.features import bounds

from measure_cleveland import HERE, measure, read_scenes, screen_qa
from site_paths import site_directory


def screen_scene(scene, footprints, cache):
    # The existing dual-band crops use the same footprint grid.
    if (cache / f"{scene['id']}.tif").exists():
        measured = measure(scene, footprints, data=cache)
    else:
        qa = screen_qa(scene, footprints, data=cache)
        if not qa["all_footprints_pass"]:
            return False
        measured = measure(scene, footprints, data=cache)
    return all(measured[f"{region}_median_k"] is not None for region in REGIONS)


def screen_window(site, post_day, horizon=90):
    """Return rows for local calendar days 1 through horizon following post_day."""
    site_dir = site_directory(site)
    path, = site_dir.glob("*footprints.geojson")
    features = json.loads(path.read_text(encoding="utf-8"))["features"]
    footprints = {f["properties"]["name"]: f["geometry"] for f in features}
    cache = HERE / "data" / site
    west, south, east, north = zip(*(bounds(g) for g in footprints.values()))
    bbox = ",".join(str(b) for b in (min(west), min(south), max(east), max(north)))

    start = date.fromisoformat(post_day) + timedelta(days=1)
    end = start + timedelta(days=horizon - 1)
    catalog = f"event-timing-{start}-{end}.json"
    interval = f"{start}T00:00:00Z/{end}T23:59:59.999999Z"
    scenes = read_scenes(interval, catalog, data=cache, bbox=bbox)
    result_path = cache / f"event-timing-{start}-{end}-screen.json"
    saved = json.loads(result_path.read_text(encoding="utf-8")) if result_path.exists() else {}

    def check(scene):
        scene_id = scene["id"]
        if scene_id in saved:
            return saved[scene_id]
        for attempt in range(3):
            try:
                return screen_scene(scene, footprints, cache)
            except (URLError, TimeoutError) as exc:
                if attempt == 2:
                    print(f"{site}: {scene_id}: {exc}", flush=True)
                    return None
                sleep(2 ** attempt)

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(check, scenes))
    screened = {scene["id"]: outcome for scene, outcome in zip(scenes, results, strict=True)}
    result_path.write_text(json.dumps({k: v for k, v in screened.items() if v is not None}),
                           encoding="utf-8")
    return [
        dict(id=s["id"], sensor=s["properties"]["platform"],
             acquired=s["properties"]["datetime"], created=s["properties"].get("created"),
             usable=screened[s["id"]])
        for s in scenes
    ]
