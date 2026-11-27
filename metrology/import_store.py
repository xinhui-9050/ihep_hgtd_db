"""Local DB maintenance, independent of Streamlit and LLM tools."""
from __future__ import annotations

import csv
import io
import json
import math
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from metrology.data_loader import normalize_data
from metrology.module_metadata import editable_module_fields
from metrology.txt_import import TXT_FIELDS, template_fields


DEFAULT_FALSE_FIELDS = {
    "GLUE_WB", "GLUE_SIDE", "GLUE_HV", "MODULE_FLEX_OVERHANGS_SENSOR",
}


def apply_inspection_defaults(measurements: dict) -> dict:
    """Apply the owner's four inspection defaults without replacing known values."""
    result = dict(measurements)
    for field in DEFAULT_FALSE_FIELDS:
        value = result.get(field)
        if pd.isna(value) or (isinstance(value, str) and not value.strip()):
            result[field] = "False"
    return result


def load_store(path: str | Path) -> dict:
    path = Path(path)
    if not path.exists():
        return {"schema_version": 1, "revision": 0, "modules": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError) as error:
        raise ValueError(f"Cannot read import store {path}: {error}") from error
    if (not isinstance(data, dict) or data.get("schema_version") != 1
            or not isinstance(data.get("modules"), dict)
            or not isinstance(data.get("revision"), int)):
        raise ValueError("Invalid import store schema")
    for sn, record in data["modules"].items():
        if (not isinstance(record, dict) or not isinstance(record.get("measurements"), dict)
                or record["measurements"].get("SERIAL_NUMBER") != sn
                or not isinstance(record.get("parttree"), list)):
            raise ValueError(f"Invalid stored module: {sn}")
    return data


def _write_store(path: str | Path, data: dict, expected_revision: int) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = path.with_suffix(path.suffix + ".lock")
    try:
        lock.mkdir()
    except FileExistsError as error:
        raise ValueError("Import store is busy; retry after the other save finishes") from error
    temporary = None
    try:
        if load_store(path)["revision"] != expected_revision:
            raise ValueError("Data changed in another session; refresh before saving")
        data["revision"] = expected_revision + 1
        payload = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         prefix=".modules-", delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()
        lock.rmdir()


def _cell(value):
    if value is None or pd.isna(value):
        return None
    if isinstance(value, bool):
        return "T" if value else "F"
    return str(value).strip() or None


def default_parttree(sn: str) -> list[dict]:
    return [{"parent_kind_of_part": "Module", "parent_serial_number": sn,
             "child_kind_of_part": kind, "child_serial_number": "", "position": position}
            for kind, position in [("Hybrid", "HV"), ("Hybrid", "LV"), ("Module_flex", "")]]


def _initial_record(sn: str, base: pd.DataFrame) -> dict:
    matches = base.loc[base["SERIAL_NUMBER"] == sn]
    if len(matches) > 1:
        raise ValueError(f"Non-unique module: {sn}")
    row = dict.fromkeys(template_fields("module_qf_measurement_template.csv"))
    row.update({"SERIAL_NUMBER": sn, "BATCH": None, "ASSEMBLY_DATE": None,
                "ASIC_GAP": None, "GLUE_WEIGHT": None})
    if not matches.empty:
        row.update({key: _cell(value) for key, value in matches.iloc[0].items()})
    return {"measurements": row, "parttree": default_parttree(sn), "source": None}


def empty_module_data() -> pd.DataFrame:
    """Template schema only; never load legacy CSV measurements for the UI."""
    columns = list(dict.fromkeys(template_fields("module_qf_measurement_template.csv")
                                + ["BATCH", "ASSEMBLY_DATE", "ASIC_GAP", "GLUE_WEIGHT"]))
    return normalize_data(pd.DataFrame(columns=columns))


def confirmed_module_data(store: dict) -> pd.DataFrame:
    """Show confirmed TXT snapshots and their saved manual metadata only."""
    modules = {
        sn: record for sn, record in store["modules"].items()
        if isinstance(record.get("source"), dict) and record["source"].get("imported_at")
    }
    return merged_data(empty_module_data(), {**store, "modules": modules})


def merged_data(base: pd.DataFrame, store: dict) -> pd.DataFrame:
    """Imported records override the same SN, without modifying the base CSV."""
    if not store["modules"]:
        return base.copy()
    rows = [apply_inspection_defaults(record["measurements"]) for record in store["modules"].values()]
    unchanged = base.loc[~base["SERIAL_NUMBER"].isin(store["modules"])]
    return normalize_data(pd.concat([unchanged, pd.DataFrame(rows)], ignore_index=True))


def import_records(path: str | Path, records: list[dict], base: pd.DataFrame,
                   *, overwrite: bool = False, expected_revision: int) -> None:
    if not records:
        raise ValueError("No valid TXT records to import")
    store = load_store(path)
    seen = set()
    for incoming in records:
        measurements = incoming["measurements"]
        sn = _cell(measurements.get("SERIAL_NUMBER")) or ""
        if not sn:
            raise ValueError("Module SN is required; fill it manually for unknown filenames")
        if sn in seen:
            raise ValueError(f"Multiple TXT files target {sn}; choose one measurement version")
        seen.add(sn)
        if not overwrite and (sn in store["modules"] or sn in base["SERIAL_NUMBER"].values):
            raise ValueError(f"Module {sn} already exists; confirm replacement of TXT measurements")
        record = store["modules"].get(sn) or _initial_record(sn, base)
        record["measurements"].update({field: measurements.get(field) for field in TXT_FIELDS})
        record["measurements"]["SERIAL_NUMBER"] = sn
        # A blank batch on reimport must not erase a manually supplied batch.
        batch = _cell(incoming.get("batch"))
        if batch:
            record["measurements"]["BATCH"] = batch
        record["measurements"] = apply_inspection_defaults(record["measurements"])
        record["source"] = dict(incoming["source"])
        record["source"]["imported_at"] = datetime.now(timezone.utc).isoformat()
        store["modules"][sn] = record
    merged_data(base, store)  # Validate the entire transaction before any write.
    _write_store(path, store, expected_revision)


def save_module_details(path: str | Path, sn: str, base: pd.DataFrame,
                        manual_values: dict, parttree: list[dict], *, expected_revision: int) -> None:
    store = load_store(path)
    if sn not in store["modules"] and sn not in base["SERIAL_NUMBER"].values:
        raise ValueError(f"Unknown module: {sn}")
    allowed = set(editable_module_fields())
    if set(manual_values) - allowed:
        raise ValueError("Only non-TXT fields can be edited here")
    for field in {"MODULE_WEIGHT", "GLUE_WEIGHT", "PULL_TEST_ASIC_0", "PULL_TEST_ASIC_1"}:
        value = _cell(manual_values.get(field))
        if value is not None:
            try:
                finite = math.isfinite(float(value))
            except ValueError:
                finite = False
            if not finite:
                raise ValueError(f"{field} must be a finite number or blank")
    record = store["modules"].get(sn) or _initial_record(sn, base)
    record["measurements"].update({key: _cell(value) for key, value in manual_values.items()})
    record["measurements"] = apply_inspection_defaults(record["measurements"])
    fields = template_fields("parttree.csv")
    record["parttree"] = [{key: _cell(row.get(key)) for key in fields} for row in parttree]
    store["modules"][sn] = record
    merged_data(base, store)
    export_parttree(store, list(store["modules"]))
    _write_store(path, store, expected_revision)


def delete_imported_module(path: str | Path, sn: str, *, confirmed_sn: str,
                           expected_revision: int) -> None:
    """Atomically archive and remove one confirmed import, never its source TXT."""
    if not isinstance(sn, str) or not sn or confirmed_sn != sn:
        raise ValueError("Type the exact module SN to confirm deletion")
    delete_imported_modules(path, [sn], confirmed_sns=[confirmed_sn], expected_revision=expected_revision)


def delete_imported_modules(path: str | Path, sns: list[str], *, confirmed_sns: list[str],
                            expected_revision: int) -> None:
    """Validate every target before archiving the entire batch in one atomic write."""
    if (not isinstance(sns, list) or not sns
            or any(not isinstance(sn, str) or not sn.strip() for sn in sns)
            or len(set(sns)) != len(sns)):
        raise ValueError("Select a non-empty list of unique module SNs")
    if confirmed_sns != sns:
        raise ValueError("Confirmed module SNs do not match the deletion selection")
    store = load_store(path)
    if store["revision"] != expected_revision:
        raise ValueError("Data changed in another session; reopen deletion before confirming")
    for sn in sns:
        record = store["modules"].get(sn)
        if (record is None or not isinstance(record.get("source"), dict)
                or not record["source"].get("imported_at")):
            raise ValueError(f"Unknown confirmed imported module: {sn}")
    archive = store.setdefault("deleted_modules", [])
    if not isinstance(archive, list):
        raise ValueError("Invalid deleted-module archive; deletion cancelled")
    deleted_at = datetime.now(timezone.utc).isoformat()
    for sn in sns:
        archive.append({"serial_number": sn, "source_revision": store["revision"],
                        "deleted_at": deleted_at, "record": store["modules"].pop(sn)})
    _write_store(path, store, expected_revision)


def _csv_bytes(fields: list[str], rows: list[dict]) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode("utf-8-sig")


def export_module_qf(df: pd.DataFrame) -> bytes:
    fields = template_fields("module_qf_measurement_template.csv")
    missing = set(fields) - set(df.columns)
    if missing:
        raise ValueError(f"Missing template fields: {sorted(missing)}")
    if df["SERIAL_NUMBER"].isna().any() or df["SERIAL_NUMBER"].duplicated().any():
        raise ValueError("Export requires unique, nonempty module SNs")
    rows = [{field: _cell(value) for field, value in row.items()}
            for row in df[fields].to_dict("records")]
    if any(not row["SERIAL_NUMBER"] for row in rows):
        raise ValueError("Export requires nonempty module SNs")
    return _csv_bytes(fields, rows)


def export_parttree(store: dict, module_ids: list[str]) -> tuple[bytes, list[str]]:
    """Allow arbitrary manually entered child kinds and multi-level trees.

    Incomplete rows remain saved as drafts, but are excluded with warnings.
    Disconnected relations are excluded rather than exported under a wrong module.
    """
    fields = template_fields("parttree.csv")
    rows, warnings, seen = [], [], set()
    for sn in module_ids:
        candidates = []
        record = store["modules"].get(sn)
        for index, raw in enumerate(record["parttree"] if record else default_parttree(sn), 1):
            row = {key: _cell(raw.get(key)) for key in fields}
            if not all(row[key] for key in fields if key != "position"):
                warnings.append(f"{sn}: parttree row {index} incomplete; not exported")
                continue
            if row["parent_serial_number"] == row["child_serial_number"]:
                raise ValueError(f"{sn}: a part cannot be its own parent")
            candidates.append(row)
        reached = {sn}
        while candidates:
            ready = [row for row in candidates if row["parent_serial_number"] in reached]
            if not ready:
                warnings.append(f"{sn}: {len(candidates)} disconnected parttree rows not exported")
                break
            for row in ready:
                child = row["child_serial_number"]
                key = tuple(row[field] for field in fields)
                if key in seen:
                    candidates.remove(row)
                    continue
                if child in reached:
                    raise ValueError(f"{sn}: duplicate child or cycle in parttree: {child}")
                if any(existing["child_serial_number"] == child for existing in rows):
                    raise ValueError(f"Child {child} is assigned more than once")
                reached.add(child)
                rows.append(row)
                seen.add(key)
                candidates.remove(row)
    return _csv_bytes(fields, rows), warnings
