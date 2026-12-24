"""Screen the Gary Works No. 14 footprint and yards on the 2026 Landsat archive."""

import json

from measure_cleveland import HERE, read_scenes, screen_qa, write_csv
from site_paths import site_directory


SITE = site_directory("gary-works")
DATA = HERE / "data" / "gary-works"
BBOX = "-87.338,41.614,-87.318,41.627"
INTERVAL = "2026-04-01T00:00:00Z/2026-09-30T23:59:59Z"


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    path = SITE / "gary-works-draft-footprints.geojson"
    features = json.loads(path.read_text(encoding="utf-8"))["features"]
    footprints = {feature["properties"]["name"]: feature["geometry"] for feature in features}
    scenes = read_scenes(INTERVAL, "scenes-apr-sep-2026.json", bbox=BBOX, data=DATA)
    candidates = [scene for scene in scenes if scene["properties"]["datetime"] >= "2026-06-01"]
    if not candidates:
        raise RuntimeError("The Gary Works catalog has no scenes from June through September 2026.")

    rows = []
    for scene in candidates:
        rows.append(screen_qa(scene, footprints, data=DATA))
        print(scene["id"], flush=True)
    write_csv("gary-works-outage-qa.csv", rows, site=SITE)


if __name__ == "__main__":
    main()
