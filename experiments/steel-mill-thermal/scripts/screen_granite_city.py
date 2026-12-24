"""Screen Granite City Landsat quality and measure qualifying regions."""

import argparse
import csv
import json

from compare_yard_controls import TEMPERATURE_FIELDS
from measure_cleveland import HERE, MIN_COVERAGE, measure, read_scenes, screen_qa, write_csv
from site_paths import site_directory


INTERVAL = "2023-06-20T00:00:00Z/2023-12-17T23:59:59Z"
SITE = site_directory("granite-city")
BBOX = "-90.148,38.681,-90.113,38.702"
IDLE_INTERVAL = "2024-01-01T00:00:00Z/2024-12-31T23:59:59Z"


def screen_archive(scenes, footprints, data, filename, *, include_temperatures=False):
    if not scenes:
        raise RuntimeError("The Granite City archive query returned no thermal scenes.")
    rows = []
    for scene in scenes:
        row = screen_qa(scene, footprints, data=data)
        if include_temperatures:
            temperatures = measure(scene, footprints, data=data) if row["all_footprints_pass"] else {}
            row.update({field: temperatures.get(field) for field in TEMPERATURE_FIELDS})
        rows.append(row)
        print(row["scene_id"], flush=True)
    write_csv(filename, rows, site=SITE)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--measure", action="store_true", help="Use saved QA coverage to select yard pairs.")
    modes.add_argument("--idle-archive", action="store_true", help="Screen and measure all 2024 sensor/path groups.")
    modes.add_argument("--restart-qa", action="store_true", help="Screen spring 2025 and 2026 without reading temperatures.")
    modes.add_argument("--restart-temperatures", type=int, choices=(2025, 2026),
                       metavar="YEAR", help="Screen and measure April–September for the specified year.")
    options = parser.parse_args()
    data = HERE / "data" / "granite-city"
    data.mkdir(parents=True, exist_ok=True)
    features = json.loads((SITE / "granite-city-draft-footprints.geojson").read_text(encoding="utf-8"))["features"]
    footprints = {feature["properties"]["name"]: feature["geometry"] for feature in features}
    if options.restart_qa or options.restart_temperatures:
        years = (2025, 2026) if options.restart_qa else (options.restart_temperatures,)
        scenes = []
        for year in years:
            spring = read_scenes(
                f"{year}-04-01T00:00:00Z/{year}-06-30T23:59:59Z",
                f"scenes-spring-{year}.json",
                bbox=BBOX,
                data=data,
            )
            if not spring:
                raise RuntimeError(f"The Granite City spring {year} query returned no thermal scenes.")
            scenes.extend(spring)
        if options.restart_temperatures:
            year = options.restart_temperatures
            summer = read_scenes(
                f"{year}-07-01T00:00:00Z/{year}-09-30T23:59:59Z",
                f"scenes-summer-{year}.json",
                bbox=BBOX,
                data=data,
            )
            if not summer:
                raise RuntimeError(f"The Granite City summer {year} query returned no thermal scenes.")
            screen_archive(scenes + summer, footprints, data,
                           f"granite-city-restart-{year}.csv", include_temperatures=True)
        else:
            screen_archive(scenes, footprints, data, "granite-city-restart-qa.csv")
        return
    idle_scenes = read_scenes(IDLE_INTERVAL, "scenes-idle-2024.json", bbox=BBOX, data=data)
    if options.idle_archive:
        screen_archive(idle_scenes, footprints, data, "granite-city-idle-archive.csv", include_temperatures=True)
        return
    scenes = read_scenes(
        INTERVAL,
        "scenes-90d.json",
        bbox=BBOX,
        data=data,
    )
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
