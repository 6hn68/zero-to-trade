"""How many tyres fit in a container.

Two loose-loading patterns are modelled: tyres laid flat in stacks, and
tyres standing on the tread in rows. Real loaders lace tyres into each
other and beat both numbers, so the geometric count is multiplied by a
factor learned from past loads (median of actual / modelled for the same
container type). Without history the raw geometry is returned and marked
uncalibrated.
"""
import statistics

from .sizes import dimensions, normalize

# internal length, width, height in mm; max payload kg
CONTAINERS = {
    "20GP": (5898, 2352, 2393, 28200),
    "40GP": (12032, 2352, 2393, 26700),
    "40HQ": (12032, 2352, 2698, 26500),
}


def geometric(size, container):
    width, od = dimensions(size)
    L, W, H, _ = CONTAINERS[container]
    flat = int(L // od) * int(W // od) * int(H // width)
    standing = int(L // width) * int(W // od) * int(H // od)
    return max(flat, standing), ("flat" if flat >= standing else "standing")


def calibration(history, container, size=None):
    """Median actual/model ratio. Same size first, then same container."""
    def ratios(rows):
        out = []
        for r in rows:
            model, _ = geometric(r["size"], r["container"])
            if model:
                out.append(r["actual_pcs"] / model)
        return out

    same_box = [r for r in history if r["container"] == container]
    if size:
        exact = [r for r in same_box if normalize(r["size"]) == normalize(size)]
        if exact:
            return statistics.median(ratios(exact)), len(exact), "same size"
    if same_box:
        return statistics.median(ratios(same_box)), len(same_box), "same container"
    return None, 0, None


def plan(size, container, unit_kg=None, history=None):
    container = container.upper()
    if container not in CONTAINERS:
        raise ValueError(f"container must be one of {', '.join(CONTAINERS)}")
    model, pattern = geometric(size, container)
    result = {
        "size": normalize(size),
        "container": container,
        "pattern": pattern,
        "geometric_pcs": model,
        "pcs": model,
        "calibrated": False,
    }
    if history:
        factor, n, basis = calibration(history, container, size)
        if factor:
            result.update(pcs=int(model * factor), calibrated=True,
                          factor=round(factor, 3), history_n=n, basis=basis)
    if unit_kg is not None and unit_kg <= 0:
        raise ValueError("unit_kg must be positive")
    if unit_kg:
        payload = CONTAINERS[container][3]
        by_weight = int(payload // unit_kg)
        result["weight_kg"] = round(result["pcs"] * unit_kg)
        result["payload_kg"] = payload
        if by_weight < result["pcs"]:
            result["pcs"] = by_weight
            result["weight_kg"] = round(by_weight * unit_kg)
            result["limited_by"] = "weight"
        else:
            result["limited_by"] = "volume"
    return result
