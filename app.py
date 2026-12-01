"""원본 HTML/CSS/JavaScript UI를 사용하는 Streamlit 진입점."""
import os
from pathlib import Path
from urllib.parse import urlsplit

import streamlit as st
import streamlit.components.v1 as components

from game import Game
from server import local_addresses
from ui_backend import dispatch

st.set_page_config(page_title="놀자GO! | 오늘의 레크리에이션", page_icon="💌", layout="wide")
# Streamlit 외곽만 제거한다. iframe 내부의 스타일은 원본 style.css 그대로다.
st.html("""
<style>
header[data-testid="stHeader"], footer {display:none}
.stApp {background:#f8f7f1}
[data-testid="stMainBlockContainer"] {padding:0!important;max-width:none!important}
[data-testid="stVerticalBlock"] {gap:0}
iframe {display:block;border:0;width:100%}
</style>
""")


# Increment this when Game's API changes so Streamlit does not keep a
# resource instance created from an older Game class after a code update.
GAME_SERVICE_VERSION = 3


@st.cache_resource
def service(version):
    return Game()


def public_url():
    configured = os.environ.get("PUBLIC_URL", "").rstrip("/")
    if configured:
        return configured
    address = urlsplit(getattr(st.context, "url", "") or "http://localhost:8501")
    if address.hostname in ("localhost", "127.0.0.1"):
        addresses = local_addresses()
        host = addresses[0] if addresses else address.hostname
        return f"{address.scheme}://{host}:{address.port or 8501}"
    return f"{address.scheme}://{address.netloc}"


original_ui = components.declare_component("noljago_original", path=str(Path(__file__).parent / "ui"))
request = original_ui(
    response=st.session_state.get("ui_response"),
    code=st.query_params.get("code", ""),
    key="original_ui",
    default=None,
)
if isinstance(request, dict) and isinstance(request.get("id"), str):
    # Streamlit 재실행 때 같은 클릭을 두 번 처리하지 않는다.
    if request["id"] != st.session_state.get("handled_request"):
        st.session_state.ui_response = dispatch(service(GAME_SERVICE_VERSION), request, public_url())
        st.session_state.handled_request = request["id"]
        st.rerun()
