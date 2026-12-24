"""Extract the Cleveland pilot's three regional medians and paired contrasts."""

import argparse
import csv
import json
import math
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

import numpy as np
import rasterio
from rasterio.features import bounds, geometry_mask
from rasterio.transform import Affine
from rasterio.warp import transform_geom
from rasterio.windows import Window, from_bounds, transform

from check_landsat import COLLECTION, HOST, read_json
from site_paths import site_directory


HERE = Path(__file__).resolve().parents[1]
SITE = site_directory("cleveland")
DATA = HERE / "data" / "cleveland"
REGIONS = ("furnace_area", "yard_a", "yard_b")
MIN_COVERAGE = 0.70
PILOT_INTERVAL = "2024-08-15T00:00:00Z/2024-11-15T23:59:59Z"
EXTENSION_INTERVAL = "2024-11-16T00:00:00Z/2025-02-24T23:59:59Z"
IDLE_CONTROL_INTERVAL = "2025-02-25T00:00:00Z/2025-05-07T23:59:59Z"
CLEVELAND_BBOX = "-81.681,41.457,-81.669,41.470"
# QA_PIXEL bits for fill, dilated cloud, cirrus, cloud, shadow, snow and water.
BAD_QA = 0b10111111


def read_scenes(interval, catalog_name, *, data=DATA, bbox=CLEVELAND_BBOX):
    catalog = data / catalog_name
    if catalog.exists():
        result = json.loads(catalog.read_text(encoding="utf-8"))
    else:
        result = read_json("/api/stac/v1/search", {
            "collections": COLLECTION,
            "bbox": bbox,
            "datetime": interval,
            "limit": 100,
        })
        catalog.write_text(json.dumps(result), encoding="utf-8")
    if any(link["rel"] == "next" for link in result["links"]):
        raise RuntimeError("The Landsat catalog query exceeded one page.")
    scenes = [scene for scene in result["features"]
              if scene["properties"]["platform"] in ("landsat-8", "landsat-9")
              and {"lwir11", "qa_pixel"} <= scene["assets"].keys()]
    return sorted(scenes, key=lambda scene: (scene["properties"]["datetime"], scene["id"]))


def read_crop(scene_id, crs, grid, width, height, assets, *, data=DATA):
    suffix = "-qa" if assets == ("qa_pixel",) else ""
    crop = data / f"{scene_id}{suffix}.tif"
    if not crop.exists():
        west, north = grid * (0, 0)
        east, south = grid * (width, height)
        query = urlencode({
            "collection": COLLECTION,
            "item": scene_id,
            "assets": assets,
            "coord_crs": crs,
            "dst_crs": crs,
            "resampling": "nearest",
            "return_mask": "false",
        }, doseq=True)
        url = f"{HOST}/api/data/v1/item/bbox/{west},{south},{east},{north}/{width}x{height}.tif?{query}"
        with urlopen(url, timeout=35) as response:
            payload = response.read()
        with rasterio.io.MemoryFile(payload) as infile, infile.open() as dataset:
            validate_crop(dataset, crs, grid, width, height, assets)
        crop.write_bytes(payload)
    with rasterio.open(crop) as dataset:
        validate_crop(dataset, crs, grid, width, height, assets)
        return dataset.read(masked=True)


def validate_crop(dataset, crs, grid, width, height, assets):
    if (dataset.crs != rasterio.crs.CRS.from_string(crs)
            or not dataset.transform.almost_equals(grid)
            or dataset.shape != (height, width)
            or dataset.dtypes != ("uint16",) * len(assets)):
        raise ValueError(f"Unexpected crop grid or bands: {dataset.name}")
    expected = tuple(f"{asset}_b1" for asset in assets)
    if dataset.descriptions not in ((None,) * len(assets), expected):
        raise ValueError(f"Unexpected band order: {dataset.descriptions}")


def crop_grid(scene, footprints):
    props = scene["properties"]
    crs = props.get("proj:code") or f"EPSG:{props['proj:epsg']}"
    native = Affine(*props["proj:transform"][:6])
    shapes = {name: transform_geom("EPSG:4326", crs, footprints[name]) for name in REGIONS}
    west, south, east, north = zip(*(bounds(shape) for shape in shapes.values()))
    span = from_bounds(min(west), min(south), max(east), max(north), native)
    col, row = math.floor(span.col_off), math.floor(span.row_off)
    width = math.ceil(span.col_off + span.width) - col
    height = math.ceil(span.row_off + span.height) - row
    grid = transform(Window(col, row, width, height), native)
    areas = {name: geometry_mask([shape], out_shape=(height, width), transform=grid, invert=True)
             for name, shape in shapes.items()}
    return (crs, grid, width, height), areas


def scene_details(scene):
    props = scene["properties"]
    return {
        "scene_id": scene["id"],
        "acquired_utc": props["datetime"],
        "platform": props["platform"],
        "path_row": f"{props['landsat:wrs_path']}/{props['landsat:wrs_row']}",
    }


def qa_valid(qa):
    return ~np.ma.getmaskarray(qa) & ((qa.data & BAD_QA) == 0)


def coverage(scene, areas, valid, row_data):
    for name, area in areas.items():
        total = int(area.sum())
        if not total:
            raise ValueError(f"No grid cells are inside {name} for {scene['id']}")
        kept = area & valid
        count = int(kept.sum())
        row_data[f"{name}_valid_cells"] = count
        row_data[f"{name}_total_cells"] = total
        yield name, kept, count / total


def measure(scene, footprints, *, data=DATA):
    grid, areas = crop_grid(scene, footprints)
    temp, qa = read_crop(scene["id"], *grid, ("lwir11", "qa_pixel"), data=data)
    valid = qa_valid(qa) & ~np.ma.getmaskarray(temp) & (temp.data != 0)
    row_data = scene_details(scene)
    band = scene["assets"]["lwir11"]["raster:bands"][0]
    medians = {}
    for name, kept, fraction in coverage(scene, areas, valid, row_data):
        median = None
        if fraction >= MIN_COVERAGE:
            median = float(np.median(temp.data[kept]) * band["scale"] + band["offset"])
        medians[name] = median
        row_data[f"{name}_median_k"] = None if median is None else round(median, 3)
    for first, second in (("furnace_area", "yard_a"), ("furnace_area", "yard_b"), ("yard_a", "yard_b")):
        left, right = medians[first], medians[second]
        row_data[f"{first}_minus_{second}_k"] = None if None in (left, right) else round(left - right, 3)
    return row_data


def screen_qa(scene, footprints, *, data=DATA):
    grid, areas = crop_grid(scene, footprints)
    (qa,) = read_crop(scene["id"], *grid, ("qa_pixel",), data=data)
    row_data = scene_details(scene)
    fractions = [fraction for _, _, fraction in coverage(scene, areas, qa_valid(qa), row_data)]
    row_data["all_footprints_pass"] = min(fractions) >= MIN_COVERAGE
    return row_data


def write_csv(filename, rows, *, empty_fields=(), site=SITE):
    fields = list(rows[0]) if rows else empty_fields
    with (site / filename).open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def run_idle_control(footprints):
    scenes = read_scenes(IDLE_CONTROL_INTERVAL, "idle-control-scenes.json")
    if not scenes:
        raise RuntimeError("The Cleveland idle query returned no thermal scenes.")
    quality = []
    temperatures = []
    for scene in scenes:
        row = screen_qa(scene, footprints)
        quality.append(row)
        if row["all_footprints_pass"]:
            temperatures.append(measure(scene, footprints))
        print(scene["id"], flush=True)
    write_csv("cleveland-idle-qa.csv", quality)
    write_csv("cleveland-idle-scenes.csv", temperatures, empty_fields=(
        *scene_details(scenes[0]),
        *(f"{name}_median_k" for name in REGIONS),
    ))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--extended-qa", action="store_true", help="Screen only QA_PIXEL in the extended window.")
    modes.add_argument("--idle-control", action="store_true", help="Screen spring idle scenes and measure those with sufficient QA coverage.")
    options = parser.parse_args()
    interval, catalog_name, filename, evaluate = (
        (EXTENSION_INTERVAL, "extended-scenes.json", "cleveland-extended-qa.csv", screen_qa)
        if options.extended_qa else (PILOT_INTERVAL, "scenes.json", "cleveland-scenes.csv", measure)
    )
    DATA.mkdir(parents=True, exist_ok=True)
    features = json.loads((SITE / "cleveland-footprints.geojson").read_text(encoding="utf-8"))["features"]
    footprints = {feature["properties"]["name"]: feature["geometry"] for feature in features}
    if options.idle_control:
        run_idle_control(footprints)
        return
    rows = []
    for scene in read_scenes(interval, catalog_name):
        rows.append(evaluate(scene, footprints))
        print(scene["id"], flush=True)
    if not rows:
        raise RuntimeError("The Cleveland catalog query returned no thermal scenes.")
    write_csv(filename, rows)


if __name__ == "__main__":
    main()
