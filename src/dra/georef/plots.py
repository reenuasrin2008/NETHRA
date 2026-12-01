"""Matplotlib diagnostic plots for georeferencing Monte Carlo evaluation."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from dra.common.config import MonteCarloScenarioConfig
from dra.common.schemas import GeorefMetrics
from dra.georef.montecarlo import DEFAULT_SCENARIOS, simulate_scenario


def generate_georef_plots(
    metrics: GeorefMetrics,
    raw_samples: dict[str, dict[str, np.ndarray]],
    output_dir: str | Path = "artifacts/plots",
    consumer_cfg: MonteCarloScenarioConfig | None = None,
) -> list[Path]:
    """Generate the 5 required diagnostic plots into output_dir."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []

    plt.rcParams.update(
        {
            "figure.facecolor": "#0B0E12",
            "axes.facecolor": "#11161C",
            "axes.edgecolor": "#232B36",
            "axes.labelcolor": "#C9D1D9",
            "text.color": "#C9D1D9",
            "xtick.color": "#7D8794",
            "ytick.color": "#7D8794",
            "grid.color": "#232B36",
        }
    )

    cg = raw_samples["consumer_gnss"]
    cg_meta = metrics.scenarios["consumer_gnss"]

    # 1. Error histogram
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.hist(cg["radial_err"], bins=50, color="#2F7F8F", edgecolor="#0B0E12", alpha=0.9)
    ax.axvline(cg_meta.mean_error_m, color="#E3A008", linestyle="--", label=f"Mean = {cg_meta.mean_error_m:.2f} m")
    ax.axvline(cg_meta.cep90_m, color="#F5A524", linestyle=":", label=f"CEP90 = {cg_meta.cep90_m:.2f} m")
    ax.axvline(10.0, color="#E5484D", linestyle="-", label="Target = 10.0 m")
    ax.set_title("Georeferencing Radial Error Distribution (consumer_gnss)")
    ax.set_xlabel("Horizontal Position Error (m)")
    ax.set_ylabel("Samples")
    ax.grid(True, alpha=0.4)
    ax.legend(facecolor="#11161C", edgecolor="#232B36")
    p1 = out / "error_histogram.png"
    fig.tight_layout()
    fig.savefig(p1, dpi=140)
    plt.close(fig)
    saved.append(p1)

    # 2. CEP scatter
    fig, ax = plt.subplots(figsize=(5.5, 5.5))
    sub = min(2500, len(cg["dn"]))
    ax.scatter(cg["de"][:sub], cg["dn"][:sub], s=4, alpha=0.35, color="#2F7F8F")
    theta = np.linspace(0, 2 * np.pi, 200)
    ax.plot(cg_meta.cep50_m * np.cos(theta), cg_meta.cep50_m * np.sin(theta), color="#3FB950", label=f"CEP50 ({cg_meta.cep50_m:.2f} m)")
    ax.plot(cg_meta.cep90_m * np.cos(theta), cg_meta.cep90_m * np.sin(theta), color="#E3A008", label=f"CEP90 ({cg_meta.cep90_m:.2f} m)")
    ax.set_aspect("equal", "box")
    ax.set_title("CEP50 / CEP90 Horizontal Error Scatter")
    ax.set_xlabel("East Error (m)")
    ax.set_ylabel("North Error (m)")
    ax.grid(True, alpha=0.4)
    ax.legend(facecolor="#11161C", edgecolor="#232B36")
    p2 = out / "cep_scatter.png"
    fig.tight_layout()
    fig.savefig(p2, dpi=140)
    plt.close(fig)
    saved.append(p2)

    cfg = consumer_cfg or DEFAULT_SCENARIOS["consumer_gnss"]

    # 3. Error vs altitude
    alts = [50.0, 80.0, 100.0, 120.0, 150.0, 200.0]
    alt_means, alt_cep90 = [], []
    for i, alt in enumerate(alts):
        m, _, _, _ = simulate_scenario("alt_sweep", cfg, n_samples=2000, seed=300 + i, alt_agl_m=alt)
        alt_means.append(m.mean_error_m)
        alt_cep90.append(m.cep90_m)
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.plot(alts, alt_means, marker="o", color="#E3A008", label="Mean Error (m)")
    ax.plot(alts, alt_cep90, marker="s", color="#2F7F8F", label="CEP90 (m)")
    ax.axhline(10.0, color="#E5484D", linestyle="--", label="10 m Target")
    ax.set_title("Georeferencing Error vs UAV Altitude AGL")
    ax.set_xlabel("Altitude AGL (m)")
    ax.set_ylabel("Position Error (m)")
    ax.grid(True, alpha=0.4)
    ax.legend(facecolor="#11161C", edgecolor="#232B36")
    p3 = out / "error_vs_altitude.png"
    fig.tight_layout()
    fig.savefig(p3, dpi=140)
    plt.close(fig)
    saved.append(p3)

    # 4. Error vs off-nadir angle
    off_nadirs = [0.0, 10.0, 20.0, 30.0, 40.0, 50.0]
    on_means, on_cep90 = [], []
    for i, ang in enumerate(off_nadirs):
        m, _, _, _ = simulate_scenario(
            "nadir_sweep", cfg, n_samples=2000, seed=400 + i, gimbal_pitch_deg=-90.0 + ang
        )
        on_means.append(m.mean_error_m)
        on_cep90.append(m.cep90_m)
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.plot(off_nadirs, on_means, marker="o", color="#E3A008", label="Mean Error (m)")
    ax.plot(off_nadirs, on_cep90, marker="s", color="#2F7F8F", label="CEP90 (m)")
    ax.axhline(10.0, color="#E5484D", linestyle="--", label="10 m Target")
    ax.set_title("Georeferencing Error vs Off-Nadir Angle")
    ax.set_xlabel("Off-Nadir Angle (deg)")
    ax.set_ylabel("Position Error (m)")
    ax.grid(True, alpha=0.4)
    ax.legend(facecolor="#11161C", edgecolor="#232B36")
    p4 = out / "error_vs_off_nadir.png"
    fig.tight_layout()
    fig.savefig(p4, dpi=140)
    plt.close(fig)
    saved.append(p4)

    # 5. Sensitivity tornado
    tornado = metrics.sensitivity_tornado
    labels = [item["source"] for item in reversed(tornado)]
    vals = [item["mean_error_m"] for item in reversed(tornado)]
    fig, ax = plt.subplots(figsize=(7, 4.2))
    ax.barh(labels, vals, color="#E3A008")
    ax.set_title("One-at-a-Time Error Sensitivity Tornado (consumer_gnss)")
    ax.set_xlabel("Standalone Mean Position Error (m)")
    ax.grid(True, axis="x", alpha=0.4)
    p5 = out / "sensitivity_tornado.png"
    fig.tight_layout()
    fig.savefig(p5, dpi=140)
    plt.close(fig)
    saved.append(p5)

    return saved
