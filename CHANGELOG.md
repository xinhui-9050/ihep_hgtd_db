# Changelog

## v0.2.0 — 2026-09-08

- Add deterministic backend conversion of the confirmed 21-item metrology TXT
  layout, including signed center distance, sensor/ASIC gap unit conversion,
  missing-value propagation, and per-file validation errors.
- Use fixed left-positive/right-negative center-distance conversion followed by
  `(left - right) / 2`; remove the old 0.1-dependent sign switch. Existing saved
  measurements are not rewritten automatically.
- Add on-demand Streamlit import controls: upload TXT files or manually read
  `input/` recursively, preview converted values with relative paths, edit the filename-prefilled Module SN and
  batch, then explicitly confirm import/replacement.
- Persist imported measurements and manually entered metadata in a local JSON
  store. The frontend displays confirmed TXT records only, without a legacy CSV
  fallback. Preserve manual values and component relationships on TXT reimport;
  do not overwrite the original `data/data.csv` or auto-select duplicate versions.
- Supplement detail rows with configured raw ASIC edge and sensor-gap range
  checks; keep aggregate classification unchanged and place ASIC_GAP beside
  module dimensions without enabling its disabled criterion.
- Move manual editing into expanded module rows with save/cancel, read-only TXT
  measurements, and edit-start revision checks. Remove the sidebar edit action.
- Support editable multi-level parttree relationships (Hybrid, Sensor, Flex,
  ASIC), manual inspection/weight/pull-test fields, and template-ordered
  `module_qf.csv` / `parttree.csv` downloads for selected modules.
- Keep incomplete parttree rows as drafts and report omitted rows on export.
  Reject cycles and duplicate child assignments. Protect saves with revision
  checks, an exclusive writer lock, and atomic file replacement.
- Preserve missing Batch as null in analysis results so imported records without
  a Batch still join correctly to their derived ASIC metrics.
- Use a persistent desktop sidebar and a single **Module Info** page, ordered
  as module list summary, statistics and plots. Add green/yellow/red/gray statuses,
  larger controls and clickable status filters. Use aligned table-style module
  rows with colored STATUS badges; clicking anywhere on a row expands its combined
  Details & Checks directly below it, without duplicated measurement rows. Preserve
  the existing Overview charts and use Overview as the new-session home page.
  Move SN selection beneath the main title and use a horizontal plot menu.
  Keep maintenance panels on demand and advanced
  editors folded; render module details only while expanded.
- Show enabled criterion names in black and disabled names in gray directly in
  the detail table's FIELD column, without a separate criteria panel. Keep
  classification and user specification values unchanged.
- Hide the LLM entry point; retain its previous panel in `llm_ui.py` and leave
  backend routing and loading specifications unchanged. No new LLM feature,
  automatic folder watcher, or connection to the remote HGTD DB.
