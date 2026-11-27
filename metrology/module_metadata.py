"""Pure editable-field and component-relation rules, shared by UI and storage."""
from metrology.txt_import import TXT_FIELDS, template_fields


def editable_module_fields() -> list[str]:
    return ["BATCH", "ASSEMBLY_DATE"] + [
        field for field in template_fields("module_qf_measurement_template.csv")
        if field not in TXT_FIELDS and field != "SERIAL_NUMBER"
    ] + ["GLUE_WEIGHT"]


def component_bindings(tree: list[dict], sn: str) -> list[dict]:
    """Map the compact editor to existing rows without hiding custom relations."""
    bindings = []
    for kind, position, label in [
        ("Hybrid", "HV", "HV Hybrid SN"),
        ("Hybrid", "LV", "LV Hybrid SN"),
        ("Module_flex", "", "Flex SN"),
    ]:
        indices = [
            index for index, row in enumerate(tree)
            if row.get("parent_kind_of_part") == "Module"
            and row.get("parent_serial_number") == sn
            and row.get("child_kind_of_part") == kind
            and (row.get("position") or "") == position
        ]
        bindings.append({"label": label, "indices": indices,
                         "kind": kind, "position": position})
    return bindings


def update_component_inputs(tree, sn, bindings, values):
    """Apply displayed SN inputs only; preserve every other parttree row."""
    updated = [dict(row) for row in tree]
    for binding in bindings:
        indices = binding["indices"]
        if len(indices) > 1:
            continue  # Ambiguous relations require the advanced editor.
        value = values[binding["label"]].strip()
        if indices:
            previous = tree[indices[0]].get("child_serial_number")
            if previous and value != previous and any(
                row.get("parent_serial_number") == previous for row in tree
            ):
                raise ValueError(
                    f"{previous} has child relations. Update its SN and parent links "
                    "together in the advanced parttree editor."
                )
            updated[indices[0]]["child_serial_number"] = value
        elif value:
            updated.append({
                "parent_kind_of_part": "Module", "parent_serial_number": sn,
                "child_kind_of_part": binding["kind"], "child_serial_number": value,
                "position": binding["position"],
            })
    return updated
