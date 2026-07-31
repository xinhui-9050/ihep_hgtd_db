# DB_demo

## Getting started

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q
```

## Command-line demo

```bash
python demo.py \
  --sn 20WMOHP1000020 20WMOHP1000021 \
  --actions data statistics loading-status
```

## Streamlit frontend

```bash
streamlit run app.py
```
