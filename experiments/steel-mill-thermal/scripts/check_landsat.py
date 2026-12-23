"""Check Landsat coverage and read one sample pixel at Indiana Harbor."""

import json
from datetime import datetime
from urllib.parse import urlencode
from urllib.request import urlopen


HOST = "https://planetarycomputer.microsoft.com"
COLLECTION = "landsat-c2-l2"
SAMPLE_BBOX = "-87.445,41.66,-87.43,41.68"
SAMPLE_INTERVAL = "2023-06-01T00:00:00Z/2023-06-30T23:59:59Z"
# Global Energy Monitor's facility reference point is used only to check raster access.
SAMPLE_POINT = "-87.438429,41.669553"


def read_json(path, params):
    with urlopen(f"{HOST}{path}?{urlencode(params, doseq=True)}", timeout=30) as response:
        return json.load(response)


def main():
    result = read_json("/api/stac/v1/search", {
        "collections": COLLECTION,
        "bbox": SAMPLE_BBOX,
        "datetime": SAMPLE_INTERVAL,
        "limit": 100,
    })
    if any(link["rel"] == "next" for link in result["links"]):
        raise RuntimeError("The sample search exceeded one page.")

    scenes = []
    for feature in result["features"]:
        props = feature["properties"]
        if props["platform"] not in {"landsat-8", "landsat-9"}:
            continue
        if not {"lwir11", "qa_pixel"} <= feature["assets"].keys():
            continue
        acquired = props["datetime"]
        created = props.get("created")
        lag_days = None
        if created:
            delta = datetime.fromisoformat(created) - datetime.fromisoformat(acquired)
            lag_days = round(delta.total_seconds() / 86_400, 2)
        scenes.append({
            "id": feature["id"],
            "platform": props["platform"],
            "acquired_utc": acquired,
            "stac_created_utc": created,
            "stac_creation_lag_days": lag_days,
            "scene_cloud_pct": props.get("eo:cloud_cover"),
        })

    # Use the scene with the lowest reported scene-wide cloud cover for the access check.
    candidates = [scene for scene in scenes if scene["scene_cloud_pct"] is not None]
    if not candidates:
        raise RuntimeError("The sample search returned no thermal scenes with cloud metadata.")
    sample = min(candidates, key=lambda scene: (scene["scene_cloud_pct"], scene["id"]))
    pixel = read_json(f"/api/data/v1/item/point/{SAMPLE_POINT}", {
        "collection": COLLECTION,
        "item": sample["id"],
        "assets": ["lwir11", "qa_pixel"],
    })
    bands = dict(zip(pixel["band_names"], pixel["values"], strict=True))
    qa = bands["qa_pixel_b1"]
    report = {
        "search_bbox_wgs84": SAMPLE_BBOX,
        "search_interval_utc": SAMPLE_INTERVAL,
        "scenes": sorted(scenes, key=lambda scene: scene["acquired_utc"]),
        "sample_id": sample["id"],
        "sample_pixel": pixel,
        "sample_qa_water_flag": None if qa is None else bool(int(qa) & (1 << 7)),
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
