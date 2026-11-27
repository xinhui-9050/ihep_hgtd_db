"""Build an allowlisted, self-contained demo bundle; no Git or network writes."""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil

from metrology.import_store import apply_inspection_defaults, confirmed_module_data, load_store
from metrology.specifications import load_loading_specs, load_spec_column_bindings
from metrology.workspace import load_workspace, workspace_data


ROOT = Path(__file__).resolve().parents[1]
RUNTIME_FILES = (
    "app.py", "db_ui.py", "ui_tables.py", "ui.css",
    "frontend/__init__.py", "frontend/pages.py", "frontend/editor.py", "frontend/state.py", "frontend/transfers.py",
    "metrology/__init__.py", "metrology/asic_metrics.py", "metrology/data_loader.py",
    "metrology/import_store.py", "metrology/workspace.py", "metrology/module_metadata.py", "metrology/loading.py", "metrology/module_query.py",
    "metrology/plotting.py", "metrology/histograms.py", "metrology/specifications.py", "metrology/statistics.py",
    "metrology/txt_import.py", "tooling/__init__.py", "tooling/presentation.py",
    "tooling/registry.py", "tooling/schemas.py",
    "config/loading_specs.json", "config/spec_column_bindings.json",
    "templates/module_qf_measurement_template.csv", "templates/parttree.csv",
)
DEPLOY_FILES = {
    "sharing/streamlit_app.py": "streamlit_app.py",
    "sharing/requirements.txt": "requirements.txt",
    "sharing/config.toml": ".streamlit/config.toml",
    "sharing/README.md": "README.md",
}


def build_share_demo(destination: Path, *, store_path: Path | None = None,
                     data_path: Path | None = None, parttree_path: Path | None = None) -> Path:
    destination = Path(destination).resolve()
    if destination.exists() or destination.with_suffix(".zip").exists():
        raise ValueError("Destination or archive already exists; choose a new output name")
    if store_path is None or data_path is not None or parttree_path is not None:
        store = load_workspace(store_path or ROOT / "data" / "imported" / "modules.json",
                               data_path=data_path, parttree_path=parttree_path)
        df = workspace_data(store)
    else:
        # Existing callers may explicitly share a standalone JSON snapshot.
        store = load_store(store_path)
        df = confirmed_module_data(store)
    if df.empty:
        raise ValueError("No confirmed modules to share")
    specs = load_loading_specs()
    load_spec_column_bindings(spec_names=specs["loading"], csv_columns=df.columns)
    exported_at = datetime.now(timezone.utc).isoformat()
    # Keep displayed measurements; exclude internal paths and unused component trees.
    modules = {}
    for sn in df["SERIAL_NUMBER"]:
        record = store["modules"][sn]
        source = record.get("source") or {}
        snapshot_source = {key: source[key] for key in ("kind", "filename", "sha256", "imported_at")
                           if key in source}
        if not snapshot_source.get("imported_at"):
            snapshot_source.update({"kind": "csv_snapshot",
                                    "filename": Path(data_path or "data.csv").name,
                                    "imported_at": exported_at})
        modules[sn] = {
            "measurements": apply_inspection_defaults(deepcopy(record["measurements"])),
            "parttree": [],
            "source": snapshot_source,
        }
    snapshot = {"schema_version": 1, "revision": store["revision"], "modules": modules}
    assert confirmed_module_data(snapshot).reindex(columns=df.columns).equals(df)
    destination.mkdir(parents=True)
    for source, target in [(name, name) for name in RUNTIME_FILES] + list(DEPLOY_FILES.items()):
        target_path = destination / target
        target_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / source, target_path)
    snapshot_dir = destination / "sharing"
    snapshot_dir.mkdir()
    info = {"exported_at": exported_at,
            "source_revision": store["revision"], "module_count": len(modules),
            "spec_version": specs["spec_version"], "read_only": True}
    for name, payload in [("modules.json", snapshot), ("snapshot_info.json", info)]:
        (snapshot_dir / name).write_text(json.dumps(payload, ensure_ascii=False, indent=2,
                                                   allow_nan=False) + "\n", encoding="utf-8")
    return Path(shutil.make_archive(str(destination), "zip", root_dir=destination))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="New directory for the deployment bundle")
    args = parser.parse_args()
    print(build_share_demo(args.output))


if __name__ == "__main__":
    main()
