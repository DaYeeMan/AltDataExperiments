"""Screen Granite City quality and optionally measure qualifying yard pairs."""

import argparse
import csv
import json

from measure_cleveland import HERE, MIN_COVERAGE, measure, read_scenes, screen_qa


INTERVAL = "2023-06-20T00:00:00Z/2023-12-17T23:59:59Z"
SITE = HERE / "sites" / "granite-city"
BBOX = "-90.148,38.681,-90.113,38.702"
IDLE_INTERVAL = "2024-01-01T00:00:00Z/2024-12-31T23:59:59Z"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--measure", action="store_true", help="Use saved QA coverage to select yard pairs.")
    options = parser.parse_args()
    data = HERE / "data" / "granite-city"
    data.mkdir(parents=True, exist_ok=True)
    features = json.loads((SITE / "granite-city-draft-footprints.geojson").read_text(encoding="utf-8"))["features"]
    footprints = {feature["properties"]["name"]: feature["geometry"] for feature in features}
    scenes = read_scenes(
        INTERVAL,
        "scenes-90d.json",
        bbox=BBOX,
        data=data,
    )
    idle_scenes = read_scenes(IDLE_INTERVAL, "scenes-idle-2024.json", bbox=BBOX, data=data)
    scenes.extend(scene for scene in idle_scenes
                  if scene["properties"]["platform"] == "landsat-9"
                  and scene["properties"]["landsat:wrs_path"] == "024"
                  and scene["properties"]["landsat:wrs_row"] == "033")
    if options.measure:
        with (SITE / "granite-city-qa.csv").open(newline="", encoding="utf-8") as stream:
            eligible = {
                row["scene_id"] for row in csv.DictReader(stream)
                if all(int(row[f"{yard}_valid_cells"]) / int(row[f"{yard}_total_cells"]) >= MIN_COVERAGE
                       for yard in ("yard_a", "yard_b"))
            }
        scenes = [scene for scene in scenes if scene["id"] in eligible]
    evaluate = measure if options.measure else screen_qa
    rows = []
    for scene in scenes:
        rows.append(evaluate(scene, footprints, data=data))
        print(scene["id"], flush=True)
    if not rows:
        raise RuntimeError("No Granite City scenes matched the requested screen.")
    filename = "granite-city-scenes.csv" if options.measure else "granite-city-qa.csv"
    with (SITE / filename).open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
