"""Normalize persisted settings before passing them to Tk or Pillow."""
from typing import Any


def title_offsets(raw: object) -> dict[str, tuple[float, float]]:
    if not isinstance(raw, dict):
        return {}
    result = {}
    for key in ("main", "sub"):
        pair = raw.get(key)
        if isinstance(pair, (list, tuple)) and len(pair) == 2 and all(
            type(x) in (float, int) and -1 <= x <= 1 for x in pair
        ):
            result[key] = (pair[0], pair[1])
    return result


_LIMITS = {
    **dict.fromkeys(("left_px", "right_px", "top_px", "bottom_px"), (0, 4500)),
    **dict.fromkeys(("font_scale", "font_sub_px"), (1, 1500)),
    **dict.fromkeys(("v_offset", "h_offset"), (-100, 100)),
    "font_v_offset": (-4500, 4500),
    "font_spacing": (-4500, 4500),
}
_FLAGS = {"auto_detect", "sync_lr", "branding", "exif_global", "camera_logo"}


def normalize(data: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in data.items():
        if key == "title_offsets":
            result[key] = title_offsets(value)
        elif key == "exif":
            if isinstance(value, dict):
                result[key] = {
                    k: v for k, v in value.items()
                    if (v in (0, 1, "0", "1") if k.startswith("show_")
                        else isinstance(v, (str, float, int)))
                }
        elif key in _LIMITS:
            low, high = _LIMITS[key]
            try:
                number = float(value)
            except (ValueError, TypeError, OverflowError):
                continue
            if low <= number <= high and not isinstance(value, bool):
                result[key] = number if key.endswith("_px") and key != "font_sub_px" else int(number)
        elif key in _FLAGS:
            if value in (0, 1, "0", "1"):
                result[key] = bool(int(value))
        elif isinstance(value, str):
            result[key] = value
    return result
