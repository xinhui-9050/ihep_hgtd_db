"""CSV-backed module workspace with guarded, coordinated metadata writes.

Measurements belong to data.csv and relationships to parttree.csv.  The JSON
store retains import provenance and deletion archives, rather than overriding
values that a user has edited in either CSV.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import tempfile
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from metrology import import_store as legacy
from metrology.data_loader import normalize_data
from metrology.txt_import import template_fields


def _bytes(path: Path) -> bytes | None:
    return path.read_bytes() if path.exists() else None


def _digest(content: bytes | None) -> str | None:
    return None if content is None else hashlib.sha256(content).hexdigest()


def _read_csv(content: bytes, label: str) -> tuple[list[str], list[dict]]:
    try:
        reader = csv.reader(io.StringIO(content.decode("utf-8-sig"), newline=""), strict=True)
        fields = next(reader, None)
        if not fields or any(not field for field in fields) or len(fields) != len(set(fields)):
            raise ValueError(f"{label}: a unique, nonempty CSV header is required")
        rows = []
        for values in reader:
            if not values:
                continue
            if len(values) != len(fields):
                raise ValueError(f"{label}: line {reader.line_num} has {len(values)} fields; expected {len(fields)}")
            rows.append(dict(zip(fields, values)))
        return fields, rows
    except (UnicodeError, csv.Error) as error:
        raise ValueError(f"Cannot read {label}: {error}") from error


def _parsed_frame(rows, columns) -> pd.DataFrame:
    """Use the CSV loader's NA vocabulary without losing stored lexical values."""
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=columns)
    writer.writeheader()
    writer.writerows(rows)
    # dtype preserves SNs, zero-padded batches and extra textual columns. Numeric
    # conversion still belongs to normalize_data, just as in the legacy loader.
    return pd.read_csv(io.StringIO(output.getvalue()), dtype="string")


def _normalized_rows(rows, columns) -> pd.DataFrame:
    return normalize_data(_parsed_frame(rows, columns))


def _partition_parttree(rows: list[dict], module_ids) -> dict[str, list[dict]]:
    """Resolve every relationship to one module; retain incomplete draft rows."""
    fields = template_fields("parttree.csv")
    roots = set(module_ids)
    result = {sn: [] for sn in module_ids}
    parents, unique_rows = {}, set()
    for number, row in enumerate(rows, 1):
        if set(row) != set(fields):
            raise ValueError("parttree.csv requires the five template columns")
        key = tuple(row.get(field) or "" for field in fields)
        if key in unique_rows:
            raise ValueError(f"Duplicate parttree relationship at row {number}")
        unique_rows.add(key)
        parent, child = row.get("parent_serial_number"), row.get("child_serial_number")
        if not parent:
            raise ValueError(f"Orphan parttree row {number}: parent serial number is required")
        if child:
            if child == parent:
                raise ValueError(f"Parttree cycle: {child} cannot be its own parent")
            if child in parents:
                raise ValueError(f"Duplicate parttree child: {child}")
            parents[child] = parent

    def root_for(serial):
        visited = set()
        while serial not in roots:
            if serial in visited:
                raise ValueError(f"Parttree cycle involving {serial}")
            visited.add(serial)
            if serial not in parents:
                raise ValueError(f"Orphan parttree relationship: {serial} is not connected to a module in data.csv")
            serial = parents[serial]
        return serial

    if roots.intersection(parents):
        raise ValueError("A module root cannot also be a parttree child (cycle or multiple roots)")
    for row in rows:
        result[root_for(row["parent_serial_number"])].append(deepcopy(row))
    return result


def _paths(store_path, data_path=None, parttree_path=None):
    store = Path(store_path).resolve()
    data = Path(data_path).resolve() if data_path is not None else store.parent.parent / "data.csv"
    tree = Path(parttree_path).resolve() if parttree_path is not None else data.parent / "parttree.csv"
    paths = {"store": store, "data": data, "parttree": tree}
    if len(set(paths.values())) != 3:
        raise ValueError("Workspace CSV, parttree and JSON paths must be different")
    return paths


def _load_workspace(paths: dict[str, Path]) -> dict:
    contents = {key: _bytes(path) for key, path in paths.items()}
    store = legacy.load_store(paths["store"])
    if contents["data"] is None:
        fields, rows = list(legacy.empty_module_data().columns), []
    else:
        fields, rows = _read_csv(contents["data"], "data.csv")
    frame = _normalized_rows(rows, fields)
    if "SERIAL_NUMBER" not in fields:
        raise ValueError("data.csv requires SERIAL_NUMBER")
    serials = [row["SERIAL_NUMBER"] for row in rows]
    if (frame["SERIAL_NUMBER"].isna().any() or any(not sn.strip() for sn in serials)
            or len(set(serials)) != len(serials)):
        raise ValueError("data.csv requires unique, nonempty SERIAL_NUMBER values")

    modules = {}
    for row in rows:
        sn = row["SERIAL_NUMBER"]
        record = deepcopy(store["modules"].get(sn, {"source": None, "parttree": []}))
        record["measurements"] = row
        modules[sn] = record
    tree_fields = template_fields("parttree.csv")
    if contents["parttree"] is not None:
        columns, tree_rows = _read_csv(contents["parttree"], "parttree.csv")
        if set(columns) != set(tree_fields):
            raise ValueError("parttree.csv requires the five template columns")
        tree_fields = columns
    else:
        tree_rows = [row for record in modules.values() for row in record["parttree"]]
    trees = _partition_parttree(tree_rows, modules)
    for sn, record in modules.items():
        record["parttree"] = trees[sn]
    store["modules"] = modules
    # A reload must not pair content from different concurrent saves.
    if any(_bytes(paths[key]) != content for key, content in contents.items()):
        raise ValueError("Workspace data changed while loading; refresh and retry")
    store["_workspace"] = {
        "paths": {key: str(path) for key, path in paths.items()},
        "sha256": {key: _digest(content) for key, content in contents.items()},
        "data_columns": fields, "parttree_columns": tree_fields,
        "revision": store["revision"],
        "formats": {key: {
            "bom": bool(content and content.startswith(b"\xef\xbb\xbf")),
            "newline": "\r\n" if content and b"\r\n" in content else "\n",
        } for key, content in contents.items() if key != "store"},
    }
    return store


def load_workspace(store_path, data_path=None, parttree_path=None) -> dict:
    paths = _paths(store_path, data_path, parttree_path)
    lock = paths["store"].with_suffix(paths["store"].suffix + ".lock")
    if lock.exists():
        raise ValueError("Workspace is busy; retry after the other save finishes")
    store = _load_workspace(paths)
    if lock.exists():
        raise ValueError("Workspace is busy; retry after the other save finishes")
    return store


def workspace_data(store: dict) -> pd.DataFrame:
    columns = store.get("_workspace", {}).get("data_columns", list(legacy.empty_module_data().columns))
    rows = [record["measurements"] for record in store["modules"].values()]
    columns = list(dict.fromkeys(columns + [key for row in rows for key in row]))
    parsed = _parsed_frame(rows, columns)
    display_rows = [legacy.apply_inspection_defaults(row) for row in parsed.to_dict("records")]
    return normalize_data(pd.DataFrame(display_rows, columns=columns))


def _context(workspace: dict) -> dict:
    context = workspace.get("_workspace", workspace)
    if not all(key in context for key in ("paths", "sha256", "revision")):
        raise ValueError("A workspace snapshot from load_workspace is required")
    return context


def _guard(paths, snapshot, expected_revision):
    if any(_digest(_bytes(path)) != snapshot["sha256"].get(key) for key, path in paths.items()):
        raise ValueError("Workspace data changed in another session or CSV editor; refresh before saving")
    if legacy.load_store(paths["store"])["revision"] != expected_revision:
        raise ValueError("Data changed in another session; refresh before saving")


def _csv_bytes(fields, rows, formatting):
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator=formatting["newline"])
    writer.writeheader()
    for row in rows:
        # Values read from CSV remain strings: no float roundtrip or missing-value fill.
        writer.writerow({key: "" if row.get(key) is None else row.get(key) for key in fields})
    return output.getvalue().encode("utf-8-sig" if formatting["bom"] else "utf-8")


def _staged_file(path: Path, content: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".workspace-", delete=False) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    return temporary


def _commit(paths, store, snapshot, expected_revision):
    fields = list(snapshot["data_columns"])
    for record in store["modules"].values():
        fields.extend(key for key in record["measurements"] if key not in fields)
    rows = [record["measurements"] for record in store["modules"].values()]
    _normalized_rows(rows, fields)
    tree_rows = [row for record in store["modules"].values() for row in record["parttree"]]
    trees = _partition_parttree(tree_rows, store["modules"])
    for sn, record in store["modules"].items():
        if trees[sn] != record["parttree"]:
            raise ValueError(f"Parttree relationships for {sn} belong to a different module")
    store.pop("_workspace", None)
    store["revision"] = expected_revision + 1
    payloads = {
        "data": _csv_bytes(fields, rows, snapshot["formats"]["data"]),
        "parttree": _csv_bytes(snapshot["parttree_columns"], tree_rows, snapshot["formats"]["parttree"]),
        "store": (json.dumps(store, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8"),
    }
    originals = {key: _bytes(path) for key, path in paths.items()}
    staged, backups, replaced, recovery_files = {}, {}, [], set()
    try:
        for key, content in payloads.items():
            staged[key] = _staged_file(paths[key], content)
        # Prepare restoration bytes before replacing anything, so a later disk
        # allocation failure does not prevent rollback of an earlier replacement.
        for key, content in originals.items():
            if content is not None:
                backups[key] = _staged_file(paths[key], content)
        _guard(paths, snapshot, expected_revision)
        for key in ("data", "parttree", "store"):
            os.replace(staged[key], paths[key])
            replaced.append(key)
    except BaseException as error:
        rollback_errors = []
        for key in reversed(replaced):
            try:
                if originals[key] is None:
                    paths[key].unlink(missing_ok=True)
                else:
                    os.replace(backups[key], paths[key])
            except OSError as restore_error:
                recovery = backups.get(key)
                if recovery is not None:
                    recovery_files.add(key)
                rollback_errors.append(f"{paths[key]}: {restore_error}; original bytes: {recovery}")
        if rollback_errors:
            raise OSError("Workspace save failed and rollback requires recovery: " + "; ".join(rollback_errors)) from error
        raise
    finally:
        for temporary in staged.values():
            temporary.unlink(missing_ok=True)
        for key, backup in backups.items():
            if key not in recovery_files:
                backup.unlink(missing_ok=True)


def _transaction(store_path, workspace, expected_revision, update):
    snapshot = _context(workspace)
    paths = {key: Path(value) for key, value in snapshot["paths"].items()}
    if paths["store"].resolve() != Path(store_path).resolve():
        raise ValueError("Workspace snapshot belongs to a different store")
    paths["store"].parent.mkdir(parents=True, exist_ok=True)
    lock = paths["store"].with_suffix(paths["store"].suffix + ".lock")
    try:
        lock.mkdir()
    except FileExistsError as error:
        raise ValueError("Workspace is busy; retry after the other save finishes") from error
    try:
        _guard(paths, snapshot, expected_revision)
        store = _load_workspace(paths)
        result = update(store)
        _commit(paths, store, store["_workspace"], expected_revision)
        return result
    finally:
        lock.rmdir()


def _legacy_update(store, operation):
    """Reuse existing validation against an isolated snapshot, never live files."""
    with tempfile.TemporaryDirectory(prefix="metrology-workspace-") as directory:
        path = Path(directory) / "modules.json"
        saved = deepcopy({key: value for key, value in store.items() if key != "_workspace"})
        rows = [record["measurements"] for record in saved["modules"].values()]
        columns = list(dict.fromkeys(store["_workspace"]["data_columns"] + [key for row in rows for key in row]))
        parsed = _parsed_frame(rows, columns).set_index("SERIAL_NUMBER", drop=False)
        missing_tokens = {}
        for sn, record in saved["modules"].items():
            for field, value in record["measurements"].items():
                if pd.isna(parsed.loc[sn, field]):
                    missing_tokens[(sn, field)] = value
                    record["measurements"][field] = None
        path.write_text(json.dumps(saved, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        operation(path)
        result = legacy.load_store(path)
        for (sn, field), token in missing_tokens.items():
            measurements = result["modules"].get(sn, {}).get("measurements", {})
            if field in measurements and measurements[field] is None:
                measurements[field] = token
        context = store["_workspace"]
        store.clear()
        store.update(result)
        store["_workspace"] = context


def import_records(path, records, base, *, overwrite=False, expected_revision, workspace=None):
    if workspace is None:
        return legacy.import_records(path, records, base, overwrite=overwrite, expected_revision=expected_revision)

    def update(store):
        _legacy_update(store, lambda temporary: legacy.import_records(
            temporary, records, legacy.empty_module_data(), overwrite=overwrite,
            expected_revision=expected_revision))
    return _transaction(path, workspace, expected_revision, update)


def save_module_details(path, sn, base, manual_values, parttree, *, expected_revision, workspace=None):
    if workspace is None:
        return legacy.save_module_details(path, sn, base, manual_values, parttree, expected_revision=expected_revision)

    def update(store):
        _legacy_update(store, lambda temporary: legacy.save_module_details(
            temporary, sn, legacy.empty_module_data(), manual_values, parttree,
            expected_revision=expected_revision))
    return _transaction(path, workspace, expected_revision, update)


def delete_imported_module(path, sn, *, confirmed_sn, expected_revision, workspace=None):
    if workspace is None:
        return legacy.delete_imported_module(path, sn, confirmed_sn=confirmed_sn, expected_revision=expected_revision)
    if not isinstance(sn, str) or not sn or confirmed_sn != sn:
        raise ValueError("Type the exact module SN to confirm deletion")
    return delete_imported_modules(path, [sn], confirmed_sns=[confirmed_sn],
                                   expected_revision=expected_revision, workspace=workspace)


def delete_imported_modules(path, sns, *, confirmed_sns, expected_revision, workspace=None):
    if workspace is None:
        return legacy.delete_imported_modules(path, sns, confirmed_sns=confirmed_sns, expected_revision=expected_revision)
    if (not isinstance(sns, list) or not sns or any(not isinstance(sn, str) or not sn.strip() for sn in sns)
            or len(set(sns)) != len(sns)):
        raise ValueError("Select a non-empty list of unique module SNs")
    if confirmed_sns != sns:
        raise ValueError("Confirmed module SNs do not match the deletion selection")

    def update(store):
        for sn in sns:
            if sn not in store["modules"]:
                raise ValueError(f"Unknown module: {sn}")
        archive = store.setdefault("deleted_modules", [])
        if not isinstance(archive, list):
            raise ValueError("Invalid deleted-module archive; deletion cancelled")
        timestamp = datetime.now(timezone.utc).isoformat()
        for sn in sns:
            archive.append({"serial_number": sn, "source_revision": expected_revision,
                            "deleted_at": timestamp, "record": store["modules"].pop(sn)})
    return _transaction(path, workspace, expected_revision, update)


def import_parttree(path, content, *, expected_revision, workspace, overwrite=False):
    if isinstance(content, str):
        content = content.encode("utf-8")
    fields, rows = _read_csv(content, "parttree.csv")
    if set(fields) != set(template_fields("parttree.csv")):
        raise ValueError("parttree.csv requires the five template columns")
    if not rows:
        raise ValueError("No parttree relationships to import")

    def update(store):
        trees = _partition_parttree(rows, store["modules"])
        selected = [sn for sn, tree in trees.items() if tree]
        for sn in selected:
            if store["modules"][sn]["parttree"] and not overwrite:
                raise ValueError(f"Parttree for {sn} already exists; confirm replacement")
            store["modules"][sn]["parttree"] = trees[sn]
        return selected
    return _transaction(path, workspace, expected_revision, update)


def sync_workspace(path, *, expected_revision, workspace):
    """Persist the current authoritative CSV snapshot without changing its values."""
    return _transaction(path, workspace, expected_revision, lambda store: None)
