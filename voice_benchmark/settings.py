"""Server-owned settings; secrets are read only and never written to the database."""
import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


def _streamlit_setting(name):
    """Root-level Streamlit secrets also work when no environment export exists."""
    try:
        import streamlit as st
        return st.secrets.get(name)
    except FileNotFoundError:
        return None


def setting(name, default=""):
    # Explicit environment settings, including .env, take priority for ordinary settings.
    value = os.environ.get(name)
    if value is None:
        value = _streamlit_setting(name)
    return default if value is None else value


def _boolean(value):
    if isinstance(value, bool):
        return value
    normalized = str(value).strip().lower()
    if normalized in {"true", "1", "yes", "on"}:
        return True
    if normalized in {"false", "0", "no", "off"}:
        return False
    raise ValueError("VOICE_BENCHMARK_PUBLIC_DEMO 必须是 true 或 false。")


def is_public_demo():
    # If either server-controlled source requires public mode, do not permit the
    # other source to disable it. Reject invalid values rather than failing open.
    env_value = os.environ.get("VOICE_BENCHMARK_PUBLIC_DEMO")
    secret_value = _streamlit_setting("VOICE_BENCHMARK_PUBLIC_DEMO")
    if env_value is None and secret_value is None:
        return True
    return any(_boolean(v) for v in (env_value, secret_value) if v is not None)


def database_path():
    path = Path(str(setting("VOICE_BENCHMARK_DB", "data/voice_benchmark.db"))).expanduser()
    return path if path.is_absolute() else PROJECT_ROOT / path
