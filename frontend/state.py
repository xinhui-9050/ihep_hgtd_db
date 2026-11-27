"""Editor snapshots and navigation callbacks; no DB writes."""
from copy import deepcopy

import streamlit as st


def cancel_module_edit():
    for key in ("module_edit", "module_delete", "module_batch_edit", "module_batch_delete"):
        st.session_state.pop(key, None)


def reload_data():
    cancel_module_edit()
    for key in ("txt_preview", "txt_preview_workspace", "parttree_preview", "db_action"):
        st.session_state.pop(key, None)


def _next_generation():
    cancel_module_edit()
    generation = st.session_state.get("module_edit_generation", 0) + 1
    st.session_state["module_edit_generation"] = generation
    return generation


def begin_module_edit(sn, store):
    generation = _next_generation()
    st.session_state["module_edit"] = {
        "sn": sn, "revision": store["revision"],
        "record": deepcopy(store["modules"][sn]),
        "workspace": deepcopy(store.get("_workspace")),
        "key": f"{sn}_{store['revision']}_{generation}",
    }


def begin_module_delete(sn, store):
    generation = _next_generation()
    st.session_state["module_delete"] = {
        "sn": sn, "revision": store["revision"], "key": f"{sn}_{generation}",
        "workspace": deepcopy(store.get("_workspace")),
    }


def begin_batch_edit(sns, store):
    generation = _next_generation()
    st.session_state["module_batch_edit"] = {
        "sns": list(sns), "revision": store["revision"], "key": f"batch_{generation}",
        "workspace": deepcopy(store.get("_workspace")),
    }


def begin_batch_delete():
    st.session_state["module_batch_delete"] = deepcopy(st.session_state["module_batch_edit"])


def toggle_status_filter(status: str) -> None:
    cancel_module_edit()
    current = st.session_state.get("module_status_filter")
    st.session_state["module_status_filter"] = None if current == status else status


def navigate(page):
    cancel_module_edit()
    st.session_state["navigation_page"] = page
