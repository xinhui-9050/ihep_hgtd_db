# Changelog

## v0.2.0 — 2026-09-08

- Add deterministic backend conversion of the confirmed 21-item metrology TXT
  layout, including signed center distance, sensor/ASIC gap unit conversion,
  missing-value propagation, and per-file validation errors.
- Add on-demand Streamlit import controls: upload TXT files or manually read
  `input/`, preview converted values, edit the filename-prefilled Module SN and
  batch, then explicitly confirm import/replacement.
- Persist imported measurements and manually entered metadata in a local JSON
  overlay. Preserve manually supplied values and component relationships on
  TXT reimport; do not overwrite the original `data/data.csv`.
- Support editable multi-level parttree relationships (Hybrid, Sensor, Flex,
  ASIC), manual inspection/weight/pull-test fields, and template-ordered
  `module_qf.csv` / `parttree.csv` downloads for selected modules.
- Keep incomplete parttree rows as drafts and report omitted rows on export.
  Reject cycles and duplicate child assignments. Protect saves with revision
  checks, an exclusive writer lock, and atomic file replacement.
- Preserve missing Batch as null in analysis results so imported records without
  a Batch still join correctly to their derived ASIC metrics.
- Simplify the frontend to **Data** and **Analysis** views. Show maintenance
  controls only on request, use compact component SN inputs by default, and
  collapse full parttree/metadata editors and issue details. Render one selected
  plot type at a time, only in the analysis view.
- Hide the LLM entry point; retain its previous panel in `llm_ui.py` and leave
  backend routing and loading specifications unchanged. No new LLM feature,
  automatic folder watcher, or connection to the remote HGTD DB.
