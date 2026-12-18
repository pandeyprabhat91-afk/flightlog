from __future__ import annotations

_OUTCOME = {
    "landed": "landed normally",
    "fell": "fell and struck the ground",
    "tip_over": "tipped over",
    "cut_off": "was still airborne when the log ended",
}


def what_happened(analysis: dict) -> str:
    fl = [f for f in analysis.get("flights", []) if f.get("kind") == "flight"]
    parts: list[str] = []
    for f in fl:
        seg = f"Flight {f['n']}: {f['duration_s']:.0f} s"
        if f.get("peak_agl_m") is not None:
            seg += f", peak {f['peak_agl_m']:.0f} m AGL"
        seg += f", {_OUTCOME.get(f['outcome'], f['outcome'])}"
        parts.append(seg)
    fall = analysis.get("metrics", {}).get("fall")
    if fall and fall.get("height_m") is not None:
        parts.append(
            f"Fall: {fall['height_m']:.0f} m in {fall['duration_s']:.0f} s "
            f"(mean {fall['mean_vs']:.1f} m/s)"
        )
    b = analysis.get("metrics", {}).get("battery", {})
    if b.get("volt_start") is not None and b.get("volt_min") is not None:
        parts.append(f"Pack voltage {b['volt_start']:.1f} V to {b['volt_min']:.1f} V")
    if not parts:
        return "No armed flight was found in this log."
    return ". ".join(parts) + "."
