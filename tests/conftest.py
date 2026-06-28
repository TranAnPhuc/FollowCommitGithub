import pytest

from bot.config import Config
from bot.state import State


@pytest.fixture
def cfg():
    return Config(
        tg_token="t",
        tg_chat_id="100",  # owner
        gh_pat="ghp_owner",
        state_backend="local",
        gist_id="",
        gist_token="",
        gh_username="owner",
        allowed_chat_ids=("200",),  # 200 được phép /setup; 300 thì không
        allow_public_signup=False,
        max_users=20,
    )


@pytest.fixture
def state():
    return State()
