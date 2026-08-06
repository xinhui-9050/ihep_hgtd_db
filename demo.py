import argparse
from pathlib import Path
from pprint import pprint

ACTIONS = (
    "data",
    "statistics",
    "dimensions",
    "histograms",
    "asic-mf-edge",
    "loading-status",
)


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--sn",
        nargs="+",
        required=True,
    )
    parser.add_argument(
        "--actions",
        nargs="+",
        choices=ACTIONS,
        required=True,
    )
    parser.add_argument(
        "--bins",
        type=int,
        default=20,
    )

    return parser.parse_args()


def main() -> None:
    args = parse_arguments()

    from metrology.data_loader import load_data
    from metrology.module_query import get_module_data, search_modules

    if len(args.sn) != len(set(args.sn)):
        raise ValueError("SN不能重复")

    csv_path = Path(__file__).parent / "data" / "data.csv"
    df = load_data(csv_path)
    modules = search_modules(df, module_ids=args.sn)

    found_modules = set(modules["SERIAL_NUMBER"])
    missing_modules = [
        serial_number
        for serial_number in args.sn
        if serial_number not in found_modules
    ]

    if missing_modules:
        raise ValueError(f"未找到模块: {missing_modules}")

    if "data" in args.actions:
        for serial_number in args.sn:
            pprint(
                get_module_data(df, serial_number),
                sort_dicts=False,
            )

    if "statistics" in args.actions:
        from metrology.statistics import calculate_dimension_statistics

        pprint(
            calculate_dimension_statistics(modules),
            sort_dicts=False,
        )

    if "dimensions" in args.actions:
        from metrology.plotting import plot_module_dimensions

        plot_module_dimensions(modules)

    if "histograms" in args.actions:
        from metrology.plotting import plot_dimension_histograms

        plot_dimension_histograms(
            modules,
            bins=args.bins,
        )

    if "asic-mf-edge" in args.actions:
        from metrology.plotting import plot_asic_mf_edge_metrics

        plot_asic_mf_edge_metrics(modules)

    if "loading-status" in args.actions:
        from metrology.loading import classify_module_loading_status

        pprint(
            classify_module_loading_status(modules),
            sort_dicts=False,
        )

    if {
        "dimensions",
        "histograms",
        "asic-mf-edge",
    } & set(args.actions):
        import matplotlib.pyplot as plt

        plt.show()


if __name__ == "__main__":
    main()
