"""Render the Landsat hotspot panels and the shared per-footprint coverage screen."""


import json

import matplotlib.pyplot as plt
import numpy as np
from IPython.display import Markdown, display
from matplotlib import patheffects
from matplotlib.colors import ListedColormap
from rasterio.features import geometry_mask
from rasterio.transform import Affine
from rasterio.warp import transform_geom


from measure_cleveland import BAD_QA, MIN_COVERAGE, crop_grid, measure, qa_valid, read_crop, read_scenes


COLLAR_M = 300
WATER_BIT = 1 << 7
REGIONS = {"furnace_area": "#ffd263", "yard_a": "#72d9ff", "yard_b": "#9fe58d"}


def review_grid(scene, footprints):
    (crs, grid, width, height), _ = crop_grid(scene, footprints)
    pad = int(np.ceil(COLLAR_M / abs(grid.a)))
    grid = grid * Affine.translation(-pad, -pad)
    width, height = width + 2 * pad, height + 2 * pad
    projected = {name: transform_geom("EPSG:4326", crs, geometry) for name, geometry in footprints.items()}
    furnace = projected["furnace_area"]
    inside = geometry_mask([furnace], (height, width), grid, invert=True)
    row, column = np.indices(inside.shape)
    x, y = grid * (column + .5, row + .5)
    ring = np.asarray(furnace["coordinates"][0])
    start = ring[:-1]
    delta = np.diff(ring, axis=0)
    dx, dy = x[..., None] - start[:, 0], y[..., None] - start[:, 1]
    fraction = np.clip((dx * delta[:, 0] + dy * delta[:, 1]) / (delta ** 2).sum(axis=1), 0, 1)
    distance = np.min(np.hypot(dx - fraction * delta[:, 0], dy - fraction * delta[:, 1]), axis=-1)
    outside = ~inside & (distance <= COLLAR_M)
    return (crs, grid, width, height), projected, inside, outside, distance


def coverage(mask, region):
    return float(mask[region].mean())


def clear_of_weather(qa):
    return ~np.ma.getmaskarray(qa) & ((qa.data & (BAD_QA & ~WATER_BIT)) == 0)


def region_masks(grid_args, projected, inside):
    _, grid, width, height = grid_args
    masks = {"furnace_area": inside}
    for name in ("yard_a", "yard_b"):
        masks[name] = geometry_mask([projected[name]], (height, width), grid, invert=True)
    return masks


def passes(row):
    return row["thermal_min"] >= MIN_COVERAGE


def group_score(group, candidates):
    phases = [[row for row in rows if row["group"] == group]
              for rows in candidates.values()]
    pass_counts = [sum(map(passes, phase)) for phase in phases]
    review_counts = [sum(row["review_score"] >= MIN_COVERAGE for row in phase) for phase in phases]
    best_review = [max(row["review_score"] for row in phase) for phase in phases]
    return min(pass_counts), min(review_counts), min(best_review), sum(pass_counts)


def highest_temperature(kelvin, mask):
    if not mask.any():
        return None
    return np.unravel_index(np.argmax(np.where(mask, kelvin, -np.inf)), kelvin.shape)


def select_scenes(windows, data, cache, bbox, footprints):
    candidates = {}
    for state, filename, interval in windows:
        rows = []
        for scene in read_scenes(interval, filename, bbox=bbox, data=data):
            grid_args, projected, inside, outside, _ = review_grid(scene, footprints)
            masks = region_masks(grid_args, projected, inside)
            (qa,) = read_crop(scene["id"], *grid_args, ("qa_pixel",), data=cache)
            usable = qa_valid(qa)
            qa_min = min(coverage(usable, mask) for mask in masks.values())
            thermal_min = 0.0
            if qa_min >= MIN_COVERAGE:
                measured = measure(scene, footprints, data=data)
                thermal_min = min(measured[f"{name}_valid_cells"] / measured[f"{name}_total_cells"]
                                  for name in REGIONS)
            visible = clear_of_weather(qa)
            props = scene["properties"]
            group = (props["platform"], props["landsat:wrs_path"], props["landsat:wrs_row"])
            rows.append({"scene": scene, "group": group, "qa_min": qa_min, "thermal_min": thermal_min,
                         "review_score": min(coverage(visible, inside), coverage(visible, outside))})
        candidates[state] = rows

    groups = set.intersection(*({row["group"] for row in rows} for rows in candidates.values()))
    selected_group = None
    if groups:
        selected_group = max(sorted(groups), key=lambda group: group_score(group, candidates))
    samples = []
    for state, rows in candidates.items():
        ranked = sorted((row for row in rows if selected_group is None or row["group"] == selected_group),
                        key=lambda row: (-row["review_score"], -row["thermal_min"],
                                         row["scene"]["properties"]["eo:cloud_cover"], row["scene"]["id"]))
        full_qa = [row for row in ranked if passes(row)]
        reviewable = [row for row in ranked if row["review_score"] >= MIN_COVERAGE]
        samples.extend((state, row["scene"]) for row in (full_qa[:2] or reviewable[:2] or ranked[:1]))
    return candidates, selected_group, samples


def draw_scenes(samples, cache, footprints):
    review = []
    for state, scene in samples:
        grid_args, projected, inside, outside, distance = review_grid(scene, footprints)
        _, grid, width, height = grid_args
        assets = ("red", "green", "blue", "lwir11", "qa_pixel")
        bands = read_crop(scene["id"], *grid_args, assets, data=cache)
        reflectance = []
        for asset, band in zip(assets[:3], bands[:3], strict=True):
            info = scene["assets"][asset]["raster:bands"][0]
            reflectance.append(band.filled(0) * info["scale"] + info["offset"])
        rgb = np.clip(np.stack(reflectance, axis=-1) / .32, 0, 1) ** .75

        raw, qa = bands[3:]
        info = scene["assets"]["lwir11"]["raster:bands"][0]
        kelvin = raw.data * info["scale"] + info["offset"]
        retrieved = ~np.ma.getmaskarray(raw) & (raw.data != 0)
        usable = retrieved & qa_valid(qa)
        water_only = clear_of_weather(qa) & ((qa.data & WATER_BIT) != 0)
        peak = highest_temperature(kelvin, usable & (inside | outside))
        inside_peak = highest_temperature(kelvin, usable & inside)
        outside_peak = highest_temperature(kelvin, usable & outside)

        west, north = grid * (0, 0)
        east, south = grid * (width, height)
        extent = (west, east, south, north)
        vals = kelvin[retrieved]
        low, high = (float(np.percentile(vals, 2)), float(vals.max())) if vals.size else (280, 330)
        thermal_style = dict(cmap=plt.get_cmap("inferno").with_extremes(bad="#cdd5dc"),
                             vmin=low, vmax=max(low + 1, high))

        fig, axes = plt.subplots(1, 4, figsize=(13.3, 4.0), layout="constrained")
        axes[0].imshow(rgb, extent=extent, interpolation="nearest")
        axes[2].imshow(rgb, extent=extent, interpolation="nearest")
        axes[2].imshow(np.ma.masked_where(~water_only, water_only), extent=extent, interpolation="nearest",
                       cmap=ListedColormap(["#559df4"]), alpha=.72)
        for ax, mask in zip((axes[1], axes[3]), (retrieved, usable), strict=True):
            thermal = ax.imshow(np.ma.masked_where(~mask, kelvin), extent=extent,
                                interpolation="nearest", **thermal_style)
        for ax, title in zip(axes, ("Visible bands", "Surface temperature", "Water-only QA flags", "After full QA"),
                             strict=True):
            ax.contour(inside | outside, levels=[.5], extent=extent, origin="upper",
                       colors=["#dce3e9"], linestyles="--", linewidths=.7, alpha=.8)
            for name, color in REGIONS.items():
                x, y = zip(*projected[name]["coordinates"][0], strict=True)
                ax.plot(x, y, color=color, linewidth=1.35,
                        path_effects=[patheffects.withStroke(linewidth=2.5, foreground="#202831")])
            if peak is not None and ax is axes[3]:
                row, column = peak
                x, y = grid * (column + .5, row + .5)
                ax.plot(x, y, "x", color="white", markersize=8, markeredgewidth=1.7,
                        path_effects=[patheffects.withStroke(linewidth=3.3, foreground="black")])
            ax.set(xlim=(west, east), ylim=(south, north), title=title)
            ax.set_axis_off()
        props = scene["properties"]
        fig.colorbar(thermal, ax=axes[3], label="Surface temperature (K)", shrink=.72)
        fig.suptitle(f"{props['datetime'][:10]} · {state} · Landsat {props['platform'].split('-')[-1]} path/row "
                     f"{props['landsat:wrs_path']}/{props['landsat:wrs_row']}", weight="bold")
        plt.show()
        plt.close(fig)

        if peak is None:
            location = "No usable cell"
        else:
            location = "Inside" if inside[peak] else f"{distance[peak]:.0f} m outside"
        masks = region_masks(grid_args, projected, inside)
        footprint_coverages = [coverage(usable, mask) for mask in masks.values()]
        review.append((state, props["datetime"][:10], *footprint_coverages, coverage(usable, outside),
                       coverage(water_only, inside),
                       location, kelvin[inside_peak] if inside_peak is not None else None,
                       kelvin[outside_peak] if outside_peak is not None else None))
    return review


def show_coverage(candidates, selected_group, review):
    inventory = [
        "| State | Catalog scenes | QA pass | Thermal pass | Thermal pass on selected path |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for state, rows in candidates.items():
        qa = sum(row["qa_min"] >= MIN_COVERAGE for row in rows)
        passed = sum(map(passes, rows))
        matched = sum(passes(row) and row["group"] == selected_group for row in rows)
        inventory.append(f"| {state} | {len(rows)} | {qa} | {passed} | {matched} |")
    display(Markdown("\n".join(inventory)))

    scenes = [
        "| State | Acquisition | Furnace | Yard A | Yard B | Collar | Furnace water-only | Peak location | Furnace max | Collar max | Result |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: | --- |",
    ]
    for state, day, furnace, yard_a, yard_b, outside, water, location, peak_in, peak_out in review:
        maxima = [f"{peak:.2f} K" if peak is not None else "—" for peak in (peak_in, peak_out)]
        result = "Pass" if min(furnace, yard_a, yard_b) >= MIN_COVERAGE else "Visual only"
        percentages = [f"{fraction:.0%}" for fraction in (furnace, yard_a, yard_b, outside, water)]
        scenes.append("| " + " | ".join([state, day, *percentages, location, *maxima, result]) + " |")
    display(Markdown("\n".join(scenes)))

    ready = min(sum(passes(row) and row["group"] == selected_group for row in rows)
                for rows in candidates.values()) > 0
    print("Coverage for both states on one satellite and path/row:", "Pass" if ready else "Insufficient")


def show_hotspot_review(footprint_file, data, bbox, windows):
    """Screen candidate dates and save the selected panels and coverage as notebook outputs."""
    cache = data / "hotspot-review"
    cache.mkdir(parents=True, exist_ok=True)
    features = json.loads(footprint_file.read_text(encoding="utf-8"))["features"]
    footprints = {feature["properties"]["name"]: feature["geometry"] for feature in features}
    candidates, selected_group, samples = select_scenes(windows, data, cache, bbox, footprints)
    review = draw_scenes(samples, cache, footprints)
    show_coverage(candidates, selected_group, review)
