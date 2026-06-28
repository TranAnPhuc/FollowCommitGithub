import json

import pytest

from bot.config import load_config
from bot.errors import ConfigError, StateError
from bot.state import State, StateStore


def _write_env(tmp_path, **kw):
    p = tmp_path / ".env"
    p.write_text("\n".join(f"{k}={v}" for k, v in kw.items()), encoding="utf-8")
    return p


def test_config_requires_telegram(tmp_path, monkeypatch):
    monkeypatch.delenv("TG_TOKEN", raising=False)
    monkeypatch.delenv("TG_CHAT_ID", raising=False)
    env = _write_env(tmp_path, TG_TOKEN="", TG_CHAT_ID="")
    with pytest.raises(ConfigError):
        load_config(env)


def test_config_gist_requires_id(tmp_path, monkeypatch):
    for k in ("TG_TOKEN", "TG_CHAT_ID", "STATE_BACKEND", "GIST_ID", "GIST_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    env = _write_env(tmp_path, TG_TOKEN="t", TG_CHAT_ID="1", STATE_BACKEND="gist")
    with pytest.raises(ConfigError):
        load_config(env)


def test_local_state_roundtrip(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for k in ("TG_TOKEN", "TG_CHAT_ID", "STATE_BACKEND", "GH_PAT", "GIST_ID", "GIST_TOKEN", "GH_USERNAME"):
        monkeypatch.delenv(k, raising=False)
    env = _write_env(tmp_path, TG_TOKEN="t", TG_CHAT_ID="1", STATE_BACKEND="local")
    cfg = load_config(env)
    store = StateStore(cfg)
    st = State(last_seen_id=5, muted_repos=["a/b"])
    store.save(st)
    loaded = store.load()
    assert loaded.last_seen_id == 5
    assert loaded.muted_repos == ["a/b"]


def test_corrupt_local_state_raises(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "state.local.json").write_text("{not json", encoding="utf-8")
    for k in ("TG_TOKEN", "TG_CHAT_ID", "STATE_BACKEND"):
        monkeypatch.delenv(k, raising=False)
    env = _write_env(tmp_path, TG_TOKEN="t", TG_CHAT_ID="1", STATE_BACKEND="local")
    cfg = load_config(env)
    with pytest.raises(StateError):
        StateStore(cfg).load()


def test_state_from_dict_defaults():
    st = State.from_dict({})
    assert st.last_seen_id == 0
    assert st.muted_repos == []
