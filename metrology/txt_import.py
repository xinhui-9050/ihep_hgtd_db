"""Deterministic conversion of the confirmed 21-item metrology TXT layout."""
from __future__ import annotations

import csv
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path


TEMPLATE_DIRECTORY = Path(__file__).resolve().parents[1] / "templates"
EXPECTED_TAGS = ["WID"] * 9 + ["DST"] * 2 + ["WID"] * 2 + ["Z"] * 4 + ["DST"] * 4
DIRECT_FIELDS = {
    "MODULE_WIDTH": 0, "MODULE_LENGTH": 1,
    "ASIC_MF_EDGE_OUTER_LV": 2, "ASIC_MF_EDGE_CENTER_LV": 3,
    "ASIC_MF_EDGE_CENTER_HV": 4, "ASIC_MF_EDGE_OUTER_HV": 5,
    "THICKNESS_LV_WB": 13, "THICKNESS_LV_C": 14,
    "THICKNESS_HV_C": 15, "THICKNESS_HV_WB": 16,
}
DERIVED_FIELDS = (
    "ASIC_GAP", "GAP_SENSORS_WB_SIDE", "GAP_SENSORS_CONNECTOR_SIDE",
    "ROTATION_ANGLE_SENSORS", "DISTANCE_CENTER_MF_HYBRIDS",
    "ROTATION_ANGLE_ASIC_MF_LV", "ROTATION_ANGLE_ASIC_MF_HV",
)
TXT_FIELDS = tuple(DIRECT_FIELDS) + DERIVED_FIELDS


def template_fields(name: str) -> list[str]:
    if name not in {"module_qf_measurement_template.csv", "parttree.csv"}:
        raise ValueError(f"Unsupported template: {name}")
    with (TEMPLATE_DIRECTORY / name).open(encoding="utf-8-sig", newline="") as handle:
        fields = next(csv.reader(handle))
    if not fields or len(set(fields)) != len(fields):
        raise ValueError(f"Invalid template header: {name}")
    return fields


def prefill_module_sn(filename: str) -> str:
    name = Path(filename).name
    match = re.fullmatch(
        r"(?P<sn>(?:20WMOH)?[TP]\d{7})(?:_v\d+(?:_\d+)?|_\d+)?\.txt",
        name, re.IGNORECASE,
    )
    if not match:
        return ""
    serial = match.group("sn").upper()
    return serial if serial.startswith("20WMOH") else "20WMOH" + serial


def read_measurements(text: str) -> list[Decimal | None]:
    """Reject malformed counts, tags and numbers rather than shifting fields."""
    measurements = []
    ended = False
    for line_number, line in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        columns = line.split()
        if not columns:
            continue
        if ended:
            raise ValueError(f"Line {line_number}: unexpected content after EOT")
        if columns == ["EOT"]:
            ended = True
            continue
        if columns == ["EOM"]:
            continue
        if columns[0] not in {"WID", "DST", "Z"}:
            if columns[0].upper().endswith(".RTN") and not measurements:
                continue
            raise ValueError(f"Line {line_number}: unexpected record {columns[0]!r}")
        if len(columns) != 2:
            raise ValueError(f"Line {line_number}: expected a tag and one value")
        index = len(measurements)
        if index >= 21:
            raise ValueError("Expected 21 measurements; found extra measurement")
        if columns[0] != EXPECTED_TAGS[index]:
            raise ValueError(f"Line {line_number}: expected {EXPECTED_TAGS[index]}, got {columns[0]}")
        try:
            value = Decimal(columns[1])
        except InvalidOperation as error:
            raise ValueError(f"Line {line_number}: invalid number {columns[1]!r}") from error
        if not value.is_finite():
            raise ValueError(f"Line {line_number}: non-finite measurement")
        measurements.append(None if abs(value) == Decimal("999.99999") else value)
    if len(measurements) != 21:
        raise ValueError(f"Expected 21 measurements; found {len(measurements)}")
    if not ended:
        raise ValueError("Missing EOT: TXT acquisition may be incomplete")
    return measurements


def calculate_center_gap(first: Decimal | None, second: Decimal | None) -> Decimal | None:
    if first is None or second is None:
        return None
    # TXT distances use the fixed convention: left positive, right negative.
    left = abs(first)
    right = -abs(second)
    return (left - right) / 2


def convert_txt(text: str, filename: str) -> dict:
    if Path(filename).suffix.lower() != ".txt":
        raise ValueError("Only TXT input is supported")
    values = read_measurements(text)
    numbers = {field: values[index] for field, index in DIRECT_FIELDS.items()}
    for field, index in [("ASIC_GAP", 6), ("GAP_SENSORS_WB_SIDE", 7),
                         ("GAP_SENSORS_CONNECTOR_SIDE", 8)]:
        numbers[field] = None if values[index] is None else values[index] * 1000
    for field, first, second in [("ROTATION_ANGLE_SENSORS", 9, 10),
                                 ("ROTATION_ANGLE_ASIC_MF_LV", 17, 18),
                                 ("ROTATION_ANGLE_ASIC_MF_HV", 19, 20)]:
        numbers[field] = (None if values[first] is None or values[second] is None
                          else (values[first] + values[second]) / 2)
    numbers["DISTANCE_CENTER_MF_HYBRIDS"] = calculate_center_gap(values[11], values[12])
    row = dict.fromkeys(template_fields("module_qf_measurement_template.csv"))
    row["SERIAL_NUMBER"] = prefill_module_sn(filename)
    row.update({field: None if value is None else format(value, "f")
                for field, value in numbers.items()})
    return row


def preview_txt_files(files: list[tuple[str, bytes]]) -> tuple[list[dict], list[dict]]:
    """One invalid file does not prevent previewing other valid files."""
    import hashlib

    records, errors = [], []
    for filename, content in files:
        try:
            row = convert_txt(content.decode("utf-8-sig"), filename)
            records.append({"measurements": row, "source": {
                "filename": Path(filename).name,
                "sha256": hashlib.sha256(content).hexdigest(),
            }})
        except (ValueError, UnicodeError) as error:
            errors.append({"filename": filename, "error": str(error)})
    return records, errors


def preview_input_directory(directory: str | Path) -> tuple[list[dict], list[dict]]:
    """Recursively preview input TXT files; no watcher or implicit version selection."""
    directory = Path(directory)
    if not directory.is_dir():
        raise ValueError(f"Input directory not found: {directory}")
    records, errors = [], []
    for path in sorted(directory.rglob("*")):
        if not path.is_file() or path.suffix.lower() != ".txt":
            continue
        try:
            relative_path = path.relative_to(directory).as_posix()
            valid, invalid = preview_txt_files([(relative_path, path.read_bytes())])
            for record in valid:
                record["source"]["relative_path"] = relative_path
            records.extend(valid)
            errors.extend(invalid)
        except OSError as error:
            errors.append({"filename": path.relative_to(directory).as_posix(), "error": str(error)})
    return records, errors
