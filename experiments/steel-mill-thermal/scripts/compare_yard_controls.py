"""Score both yard controls on identical held-out scenes during a documented idle."""

from statistics import median


TEMPERATURE_FIELDS = ("furnace_area_median_k", "yard_a_median_k", "yard_b_median_k")


def idle_control_errors(fit, test):
    """Return actual-minus-predicted errors for a fixed baseline and both yards."""
    target, *yards = TEMPERATURE_FIELDS
    target_fit = [float(scene[target]) for scene in fit]
    target_test = [float(scene[target]) for scene in test]
    predictions = {"No yard": [median(target_fit)] * len(test)}
    for label, field in zip(("Yard A", "Yard B"), yards, strict=True):
        shift = median(value - float(scene[field]) for value, scene in zip(target_fit, fit, strict=True))
        predictions[label] = [float(scene[field]) + shift for scene in test]
    return {
        label: [actual - predicted for actual, predicted in zip(target_test, values, strict=True)]
        for label, values in predictions.items()
    }
