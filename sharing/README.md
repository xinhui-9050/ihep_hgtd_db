# HGTD Metrology — read-only demo

View the module overview, filter modules by serial number or loading status,
expand measurements and checks, and inspect statistics and plots.
Import, editing, and DB export controls are unavailable. The demo uses the
included snapshot, never the local production DB. Defaulted inspection flags
are user-assigned values, not evidence of an automated visual inspection.

## Publish

This folder is the complete deployment bundle. Upload its **contents**, preserving
subfolders, to the root of `xinhui-9050/ihep_hgtd_db` on GitHub.
Do not upload the original development repository, raw input, logs, or DB backups.
The supplied snapshot contains real module serial numbers and measurements
approved by the owner for sharing. A public repository also exposes its files.

On [Streamlit Community Cloud](https://share.streamlit.io/), connect your GitHub
account and select **Create app**:

- Repository: `xinhui-9050/ihep_hgtd_db`
- Branch: the branch you uploaded, usually `main`
- Main file path: `streamlit_app.py`
- Advanced settings → Python: `3.14` (matches local validation)
- No secrets or API keys are required.

Choose the intended viewer access in the app's sharing settings. Once deployment
succeeds, share the actual `streamlit.app` URL shown by the platform.
See the [official deployment guide](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy).

## Local preview

```bash
python -m pip install -r requirements.txt
python -m streamlit run streamlit_app.py
```

`sharing/snapshot_info.json` records the snapshot revision and export time.
The snapshot does not automatically track subsequent edits in the local DB.
To refresh it, the owner rebuilds the bundle from the development repository,
reviews the new snapshot, and uploads it. Specs are included unchanged.

Local tests do not prove cloud deployment: GitHub upload, account authorization,
and successful Community Cloud startup must still be completed by the owner.
