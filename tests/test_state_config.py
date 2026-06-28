import pytest

from bot.config import Config, load_config
from bot.errors import ConfigError, StateError
from bot.state import State, StateStore, UserPrefs, state_from_raw


def _write_env(tmp_path, **kw):
    p = tmp_path / ".env"
    p.write_text("\n".join(f"{k}={v}" for k, v in kw.items()), encoding="utf-8")
    return p


def _clear(monkeypatch):
    for k in ("TG_TOKEN", "TG_CHAT_ID", "STATE_BACKEND", "GH_PAT", "GIST_ID",
              "GIST_TOKEN", "GH_USERNAME", "ALLOWED_CHAT_IDS", "ALLOW_PUBLIC_SIGNUP"):
        monkeypatch.delenv(k, raising=False)


def test_config_requires_telegram(tmp_path, monkeypatch):
    _clear(monkeypatch)
    env = _write_env(tmp_path, TG_TOKEN="", TG_CHAT_ID="")
    with pytest.raises(ConfigError):
        load_config(env)


def test_config_parses_allowlist(tmp_path, monkeypatch):
    _clear(monkeypatch)
    env = _write_env(tmp_path, TG_TOKEN="t", TG_CHAT_ID="1", STATE_BACKEND="local",
                     ALLOWED_CHAT_IDS="200, 300")
    cfg = load_config(env)
    assert cfg.allowed_chat_ids == ("200", "300")
    assert cfg.can_register("1") is True   # owner
    assert cfg.can_register("200") is True
    assert cfg.can_register("999") is False


def test_local_state_roundtrip_multiuser(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _clear(monkeypatch)
    env = _write_env(tmp_path, TG_TOKEN="t", TG_CHAT_ID="100", STATE_BACKEND="local",
                     GH_USERNAME="owner")
    cfg = load_config(env)
    store = StateStore(cfg)
    st = State()
    o = st.get_or_create("100", is_owner=True)
    o.muted_repos = ["a/b"]
    o.last_seen_id = 5
    u = st.get_or_create("200")
    u.github_pat = "ghp_x"
    u.muted_types = ["star"]
    store.save(st)

    loaded = store.load()
    assert loaded.users["100"].muted_repos == ["a/b"]
    assert loaded.users["100"].last_seen_id == 5
    assert loaded.users["200"].github_pat == "ghp_x"
    assert loaded.users["200"].muted_types == ["star"]


def test_migration_v1_to_v2():
    cfg = Config(tg_token="t", tg_chat_id="100", gh_pat="ghp", state_backend="local",
                 gist_id="", gist_token="", gh_username="owner")
    v1 = {"last_seen_id": 42, "muted_repos": ["a/b"], "tg_offset": 7,
          "digest_buffer": [{"ts": "t", "text": "x"}]}
    st = state_from_raw(v1, cfg)
    assert st.tg_offset == 7
    owner = st.users["100"]
    assert owner.is_owner is True
    assert owner.last_seen_id == 42
    assert owner.muted_repos == ["a/b"]
    assert owner.digest_buffer == [{"ts": "t", "text": "x"}]


def test_load_creates_owner_when_empty(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _clear(monkeypatch)
    env = _write_env(tmp_path, TG_TOKEN="t", TG_CHAT_ID="100", STATE_BACKEND="local")
    cfg = load_config(env)
    st = StateStore(cfg).load()
    assert "100" in st.users
    assert st.users["100"].is_owner is True


def test_corrupt_local_state_raises(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _clear(monkeypatch)
    (tmp_path / "state.local.json").write_text("{not json", encoding="utf-8")
    env = _write_env(tmp_path, TG_TOKEN="t", TG_CHAT_ID="100", STATE_BACKEND="local")
    cfg = load_config(env)
    with pytest.raises(StateError):
        StateStore(cfg).load()


def test_userprefs_from_dict_defaults():
    p = UserPrefs.from_dict("1", {})
    assert p.last_seen_id == 0
    assert p.muted_repos == []
    assert p.quiet_start is None
