"""Turn results/results.json into results/results.md and results/results.png."""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

RESULTS = Path(__file__).resolve().parent.parent / "results"
LABELS = {
    "gl": "compas_viewer 3.0 (OpenGL)",
    "gl-fixed": "OpenGL, Python settings loop removed",
    "pygfx-naive": "pygfx, one object per box",
    "pygfx-batched": "pygfx, batched",
}
# The chart compares the two real options. The other two are controls, kept in the tables.
HEADLINE = {"gl": "compas_viewer 3.0 (OpenGL)", "pygfx-batched": "pygfx (wgpu)"}
STYLE = {"gl": ("#1f2937", "o"), "gl-fixed": ("#8a94a6", "s"), "pygfx-naive": ("#e08a1e", "^"), "pygfx-batched": ("#1769d2", "D")}
PANELS = [
    ("orbit", 1.0, "Orbit, opaque"),
    ("orbit", 0.5, "Orbit, translucent"),
    ("move_one", 1.0, "Move one object + redraw"),
    ("move_all", 1.0, "Move all objects + redraw"),
    ("pick", 1.0, "Pick one pixel"),
]


def main() -> None:
    data = json.loads((RESULTS / "results.json").read_text())
    runs = [r for r in data["runs"] if "error" not in r]
    counts = sorted({r["n"] for r in runs})

    def values(backend: str, n: int, opacity: float, metric: str) -> list[float]:
        rows = [r for r in runs if (r["backend"], r["n"], r["opacity"]) == (backend, n, opacity)]
        return [r[metric]["median"] if isinstance(r[metric], dict) else r[metric] for r in rows]

    def table(metric: str, opacity: float, unit: str) -> list[str]:
        lines = [f"| {unit} | " + " | ".join(f"{n:,}" for n in counts) + " |", "|---|" + "---:|" * len(counts)]
        for backend, label in LABELS.items():
            cells = []
            for n in counts:
                v = values(backend, n, opacity, metric)
                cells.append(f"{np.median(v):.2f} ({min(v):.2f}–{max(v):.2f})" if v else "failed")
            lines.append(f"| {label} | " + " | ".join(cells) + " |")
        return lines

    env = data["environment"]
    infos = {r["info"]["api"]: r["info"] for r in runs}
    out = ["# Results", "", f"{env['date']}, {env['platform']}, Python {env['python']}", ""]
    out += [", ".join(f"{k} {v}" for k, v in env["packages"].items()), ""]
    out += [f"- {i['gpu']}, {api}, {i['framebuffer'][0]}×{i['framebuffer'][1]} px, {i['antialiasing']}" for api, i in infos.items()]
    out += ["", "Median of the process medians, with the lowest and highest process in brackets. Columns are object counts.", ""]
    for metric, opacity, title in PANELS:
        out += [f"## {title}", "", *table(metric, opacity, "ms"), ""]
    out += ["## Orbit, opaque: CPU time before waiting for the GPU", "", *table("orbit_cpu", 1.0, "ms"), ""]
    out += ["## Scene setup", "", *table("setup_s", 1.0, "s"), ""]
    out += ["## Peak memory", "", *table("peak_rss_mb", 1.0, "MB"), ""]
    picks = {b: sorted({r["picked_correctly"] for r in runs if r["backend"] == b and r["opacity"] == 1}) for b in LABELS}
    out += ["## Picking returns the right object (opaque)", "", *[f"- {LABELS[b]}: {', '.join(p)}" for b, p in picks.items()], ""]
    failed = [r for r in data["runs"] if "error" in r]
    out += [f"Failed: {r['backend']} n={r['n']} opacity={r['opacity']}: {r['error'][-200:]}" for r in failed]
    (RESULTS / "results.md").write_text("\n".join(out) + "\n")

    # Picking stays out of the chart: the viewer widens edges to 8 px when picking, pygfx here does not.
    panels = [panel for panel in PANELS if panel[0] != "pick"]
    figure, axes = plt.subplots(1, len(panels), figsize=(16, 4.6), sharey=True, constrained_layout=True)
    for axis, (metric, opacity, title) in zip(axes, panels):
        for backend, label in HEADLINE.items():
            points = [(n, np.median(v)) for n in counts if (v := values(backend, n, opacity, metric))]
            color, marker = STYLE[backend]
            axis.plot(*zip(*points), marker=marker, color=color, label=label, linewidth=2, markersize=6)
        axis.axhline(1000 / 60, color="#c0392b", linewidth=1, linestyle=":")
        axis.set(xscale="log", yscale="log", title=title, xlabel="objects")
        axis.set_xticks(counts, [f"{n:,}" for n in counts])
        axis.minorticks_off()
        axis.grid(alpha=0.25)
        axis.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("ms, lower is better")
    axes[0].annotate("60 fps", (counts[0], 1000 / 60), xytext=(0, 4), textcoords="offset points", color="#c0392b", fontsize=9)
    figure.legend(*axes[0].get_legend_handles_labels(), loc="outside lower center", ncols=4, frameon=False)
    figure.savefig(RESULTS / "results.png", dpi=150)


if __name__ == "__main__":
    main()
