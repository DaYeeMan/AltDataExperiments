"""Audit the existing Cleveland screen and review same-scene visible imagery."""

import argparse
import json

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from rasterio.transform import Affine

from measure_cleveland import (
    BAD_QA, DATA, SITE, PILOT_INTERVAL, EXTENSION_INTERVAL, IDLE_CONTROL_INTERVAL,
    crop_grid, read_crop, read_scenes, scene_details, write_csv,
)
from screen_granite_city import BBOX as GRANITE_BBOX, SITE as GRANITE_SITE


WINDOWS = (
    ("Original", PILOT_INTERVAL, "scenes.json", True),
    ("Winter extension", EXTENSION_INTERVAL, "extended-scenes.json", False),
    ("Spring idle", IDLE_CONTROL_INTERVAL, "idle-control-scenes.json", False),
)
REVIEW_DATES = ("2024-11-02", "2025-02-14", "2025-04-27")
WATER = 1 << 7
FLAGS = {"cloud_edge": 1, "cirrus": 2, "cloud": 3, "shadow": 4, "snow": 5}
ATMOSPHERIC = sum(1 << bit for bit in FLAGS.values())


def classify(qa, temp=None):
    words = qa.data
    fill = np.ma.getmaskarray(qa) | ((words & 1) != 0)
    weather = ~fill & ((words & ATMOSPHERIC) != 0)
    water = ~fill & ~weather & ((words & WATER) != 0)
    passed = (words & BAD_QA) == 0
    passed &= ~fill
    missing = np.zeros(qa.shape, dtype=bool)
    if temp is not None:
        missing = passed & (np.ma.getmaskarray(temp) | (temp.data == 0))
    return {"pass": passed & ~missing, "water_only": water, "weather": weather,
            "fill": fill, "thermal_missing": missing}


def render_review(samples, footprints, filename="cleveland-qa-review.png"):
    cloud_review = filename == "cleveland-cloud-review.png"
    fig, axes = plt.subplots(1, len(samples), figsize=(10.5, 5.0), layout="constrained")
    for ax, scene in zip(axes, samples, strict=True):
        (crs, grid, width, height), areas = crop_grid(scene, footprints)
        assets = ("red", "green", "blue")
        optical = DATA / "optical-review"
        optical.mkdir(exist_ok=True)
        # Pad the same grid for context, then draw only the audited furnace cells.
        pad = 8
        rgb = read_crop(scene["id"], crs, grid * Affine.translation(-pad, -pad),
                        width + 2 * pad, height + 2 * pad, assets, data=optical)
        white_level = 0.65 if cloud_review else 0.35
        rgb = np.clip((rgb.filled(0) * 0.0000275 - 0.2) / white_level, 0, 1) ** 0.7
        ax.imshow(np.moveaxis(rgb, 0, -1), interpolation="nearest")
        thermal = scene_details(scene)["acquired_utc"][:10] <= "2024-11-15"
        bands = ("lwir11", "qa_pixel") if thermal else ("qa_pixel",)
        qa = read_crop(scene["id"], crs, grid, width, height, bands)[-1]
        inside = areas["furnace_area"]
        outline = "#20262d" if cloud_review else "white"
        ax.contour(np.pad(inside, pad), levels=[0.5], colors=[outline], linewidths=1.2)
        categories = classify(qa)
        for key, color, mark in (("water_only", "#2dd7fd", "o"), ("weather", "#ffa659", "x")):
            y, x = np.where(inside & categories[key])
            ax.scatter(x + pad, y + pad, c=color, s=15, marker=mark)
        ax.set_title(scene_details(scene)["acquired_utc"][:10])
        ax.set_axis_off()
    fig.legend(handles=[
        Patch(facecolor="gray", edgecolor=outline, label="Furnace footprint"),
        Line2D([], [], color="#2dd7fd", marker="o", linestyle="none", label="Water flag only"),
        Line2D([], [], color="#ffa659", marker="x", linestyle="none", label="Cloud, cirrus, shadow or snow"),
    ], loc="outside lower center", ncols=3, frameon=False)
    fig.suptitle("Cleveland · Landsat visible imagery and furnace-area QA")
    fig.savefig(SITE / filename, dpi=130)
    plt.close(fig)


def audit_rows(window, scene, footprints, thermal, data):
    grid, areas = crop_grid(scene, footprints)
    bands = ("lwir11", "qa_pixel") if thermal else ("qa_pixel",)
    crop = read_crop(scene["id"], *grid, bands, data=data)
    qa = crop[-1]
    categories = classify(qa, crop[0] if thermal else None)
    flags = {name: categories["weather"] & ((qa.data & (1 << bit)) != 0)
             for name, bit in FLAGS.items()}
    for region, area in areas.items():
        counts = {flag: int((area & mask).sum()) for flag, mask in categories.items()}
        total = int(area.sum())
        assert sum(counts.values()) == total
        detail = {f"flag_{name}": int((area & mask).sum()) for name, mask in flags.items()}
        yield {"window": window, **scene_details(scene), "region": region,
               "total_cells": total, **counts, **detail,
               "scene_cloud_pct": scene["properties"]["eo:cloud_cover"]}


def granite_peer():
    data = DATA.parent / "granite-city"
    data.mkdir(exist_ok=True)
    features = json.loads((GRANITE_SITE / "granite-city-draft-footprints.geojson").read_text(encoding="utf-8"))["features"]
    footprints = {item["properties"]["name"]: item["geometry"] for item in features}
    rows = []
    for window, interval, catalog, _ in WINDOWS:
        scenes = read_scenes(interval, f"cleveland-peer-{catalog}", data=data, bbox=GRANITE_BBOX)
        for scene in scenes:
            details = scene_details(scene)
            if (details["platform"], details["path_row"]) == ("landsat-9", "024/033"):
                rows.extend(audit_rows(window, scene, footprints, False, data))
    write_csv("granite-city-peer-qa.csv", rows, site=GRANITE_SITE)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--optical", action="store_true", help="Fetch RGB crops for the three review dates.")
    parser.add_argument("--peer", action="store_true", help="Compare Granite City on matched calendar windows.")
    parser.add_argument("--cloud-review", action="store_true", help="Render one fully cloud-flagged furnace scene per window.")
    args = parser.parse_args()
    features = json.loads((SITE / "cleveland-footprints.geojson").read_text(encoding="utf-8"))["features"]
    footprints = {item["properties"]["name"]: item["geometry"] for item in features}
    rows, samples, cloud_samples = [], [], []
    for window, interval, catalog, thermal in WINDOWS:
        cloudy = []
        for scene in read_scenes(interval, catalog):
            details = scene_details(scene)
            if details["acquired_utc"][:10] in REVIEW_DATES:
                samples.append(scene)
            result = list(audit_rows(window, scene, footprints, thermal, DATA))
            rows.extend(result)
            furnace = next(r for r in result if r["region"] == "furnace_area")
            if furnace["flag_cloud"] == furnace["total_cells"]:
                cloudy.append((furnace["scene_cloud_pct"], scene["id"], scene))
        if cloudy:
            cloud_samples.append(min(cloudy)[2])
    write_csv("cleveland-qa-audit.csv", rows)
    if args.optical:
        render_review(samples, footprints)
    if args.peer:
        granite_peer()
    if args.cloud_review:
        render_review(cloud_samples, footprints, "cleveland-cloud-review.png")


if __name__ == "__main__":
    main()
