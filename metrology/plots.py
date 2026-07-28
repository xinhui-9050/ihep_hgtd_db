import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.figure import Figure

from .query import search_modules


def plot_module_dimensions(
    df: pd.DataFrame,
    batch: str | None = None,
) -> Figure:
    result = search_modules(df, batch=batch)

    if result.empty:
        raise ValueError(f"未找到批次: {batch}")

    positions = range(len(result))
    tick_step = max(1, len(result) // 10)
    tick_positions = list(positions)[::tick_step]
    tick_labels = result["SERIAL_NUMBER"].iloc[::tick_step]

    figure, axes = plt.subplots(2, 1, figsize=(12, 8), sharex=True)

    axes[0].scatter(positions, result["MODULE_LENGTH"])
    axes[0].set_title("Module Length")
    axes[0].set_ylabel("MODULE_LENGTH")
    axes[0].grid(True, alpha=0.3)

    axes[1].scatter(positions, result["MODULE_WIDTH"])
    axes[1].set_title("Module Width")
    axes[1].set_xlabel("SERIAL_NUMBER")
    axes[1].set_ylabel("MODULE_WIDTH")
    axes[1].set_xticks(tick_positions, tick_labels, rotation=45, ha="right")
    axes[1].grid(True, alpha=0.3)

    figure.tight_layout()

    return figure


def plot_dimension_histograms(
    df: pd.DataFrame,
    batch: str | None = None,
    bins: int = 20,
) -> Figure:
    result = search_modules(df, batch=batch)

    if result.empty:
        raise ValueError(f"未找到批次: {batch}")

    figure, axes = plt.subplots(1, 2, figsize=(12, 5))

    axes[0].hist(result["MODULE_LENGTH"].dropna(), bins=bins)
    axes[0].set_title("Module Length Distribution")
    axes[0].set_xlabel("MODULE_LENGTH")
    axes[0].set_ylabel("Count")
    axes[0].grid(True, alpha=0.3)

    axes[1].hist(result["MODULE_WIDTH"].dropna(), bins=bins)
    axes[1].set_title("Module Width Distribution")
    axes[1].set_xlabel("MODULE_WIDTH")
    axes[1].set_ylabel("Count")
    axes[1].grid(True, alpha=0.3)

    figure.tight_layout()

    return figure
