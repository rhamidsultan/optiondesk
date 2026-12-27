"""S0-04 (#18): only the live environment can log in to the broker or send an order."""
import logging
import os
import stat

import pytest

from optiondesk import env
from optiondesk.broker import gateway
from optiondesk.broker.gateway import GUARDED, BrokerGateway, NotLiveEnvironment

pytestmark = pytest.mark.req("SEC-09")

ORDER_CALLS = [
    ("place_order", {"tag": "t1"}),
    ("modify_order", {"order_id": "1"}),
    ("cancel_order", {"order_id": "1"}),
    ("place_gtt", {"tag": "g1"}),
    ("modify_gtt", {"gtt_id": "1"}),
    ("delete_gtt", {"gtt_id": "1"}),
]


class RecordingTransport:
    """Fake transport: records every call that reaches it."""

    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        def call(**kwargs):
            self.calls.append((name, kwargs))
            return {"ok": True}
        return call


@pytest.fixture(autouse=True)
def _fresh_cache():
    env.current.cache_clear()
    yield
    env.current.cache_clear()


def run_as(monkeypatch, name):
    """Make the process's own environment `name` (the only way a test can change it)."""
    monkeypatch.setattr(env, "current", lambda: env.Environment(name))


def write_env(folder, text, mode=0o644):
    folder.mkdir(exist_ok=True)
    path = folder / "env"
    path.write_text(text)
    path.chmod(mode)
    return path


def resolve(tmp_path, file_value=None, process=None, mode=0o644, owner_uid=None, text=None):
    folder = tmp_path / "etc-optiondesk"
    if text is None and file_value is not None:
        text = f"# managed by provision.sh\nOD_ENV={file_value}\n"
    path = write_env(folder, text, mode) if text is not None else tmp_path / "missing"
    proc = {} if process is None else {"OD_ENV": process}
    return env.resolve(env_file=path, environ=proc, root_uid=owner_uid if owner_uid is not None else os.getuid())


# --- AC1 / AC2: refusals outside live, zero transport calls -------------------------------------------------

@pytest.mark.tc("TC-S0-04-1")
@pytest.mark.parametrize("name", ["dev", "test", "staging"])
@pytest.mark.parametrize("method,kwargs", ORDER_CALLS)
def test_order_and_gtt_calls_refused_outside_live(monkeypatch, name, method, kwargs):
    run_as(monkeypatch, name)
    transport = RecordingTransport()
    with pytest.raises(NotLiveEnvironment):
        getattr(BrokerGateway(transport), method)(**kwargs)
    assert transport.calls == []


@pytest.mark.tc("TC-S0-04-2")
@pytest.mark.parametrize("name", ["dev", "test", "staging"])
@pytest.mark.parametrize("method", ["login_url", "generate_session", "renew_access_token"])
def test_login_and_token_exchange_refused_outside_live(monkeypatch, name, method):
    run_as(monkeypatch, name)
    transport = RecordingTransport()
    with pytest.raises(NotLiveEnvironment):
        getattr(BrokerGateway(transport), method)(request_token="x")
    assert transport.calls == []


@pytest.mark.tc("TC-S0-04-1")
@pytest.mark.parametrize("process", ["prod", "staging", "dev", "test", None])
def test_default_path_through_current_refuses_everything(tmp_path, monkeypatch, process):
    """No patching of current(): the real file lookup and cache decide, and nothing reaches the transport."""
    monkeypatch.setattr(env, "ENV_FILE", tmp_path / "missing")
    if process is None:
        monkeypatch.delenv("OD_ENV", raising=False)
    else:
        monkeypatch.setenv("OD_ENV", process)
    env.current.cache_clear()
    transport = RecordingTransport()
    gw = BrokerGateway(transport)
    for method in GUARDED:
        with pytest.raises(NotLiveEnvironment):
            getattr(gw, method)()
    assert transport.calls == []
    with pytest.raises(NotLiveEnvironment):
        gateway.kite_transport(api_key="k")


@pytest.mark.tc("TC-S0-04-7")
def test_default_path_process_live_without_file_stops(tmp_path, monkeypatch):
    monkeypatch.setattr(env, "ENV_FILE", tmp_path / "missing")
    monkeypatch.setenv("OD_ENV", "live")
    env.current.cache_clear()
    with pytest.raises(env.EnvironmentError_, match="environment mismatch"):
        BrokerGateway(RecordingTransport()).place_order(tag="t1")


def test_caller_cannot_hand_in_an_environment(monkeypatch):
    run_as(monkeypatch, "staging")
    transport = RecordingTransport()
    with pytest.raises(TypeError):
        BrokerGateway(transport, environment=env.Environment("live"))  # type: ignore[call-arg]
    with pytest.raises(NotLiveEnvironment):
        gateway.kite_transport(environment=env.Environment("live"), api_key="k")
    assert transport.calls == []


def test_environment_is_checked_on_every_call(monkeypatch):
    run_as(monkeypatch, "live")
    transport = RecordingTransport()
    gw = BrokerGateway(transport)
    gw.place_order(tag="t1")
    run_as(monkeypatch, "staging")
    with pytest.raises(NotLiveEnvironment):
        gw.place_order(tag="t2")
    assert [c[1] for c in transport.calls] == [{"tag": "t1"}]


def test_live_passes_calls_through(monkeypatch):
    run_as(monkeypatch, "live")
    transport = RecordingTransport()
    gw = BrokerGateway(transport)
    gw.place_order(tag="t1")
    gw.generate_session(request_token="x")
    assert [c[0] for c in transport.calls] == ["place_order", "generate_session"]


def test_unknown_broker_call_is_refused_even_in_live(monkeypatch):
    run_as(monkeypatch, "live")
    with pytest.raises(AttributeError):
        BrokerGateway(RecordingTransport()).margins_raw()  # only the declared methods exist


# --- AC3: missing or unknown → dev, with a log line ------------------------------------------------------------

@pytest.mark.tc("TC-S0-04-3")
@pytest.mark.parametrize("process", [None, "prod", ""])
def test_unset_or_unknown_runs_as_dev(tmp_path, process, caplog):
    with caplog.at_level(logging.WARNING, logger="optiondesk.env"):
        got = resolve(tmp_path, file_value=None, process=process)
    assert got.name == "dev"
    assert "environment not set: running as dev" in caplog.text


@pytest.mark.tc("TC-S0-04-7")
def test_live_with_odd_case_and_spaces_without_file_refuses(tmp_path):
    with pytest.raises(env.EnvironmentError_, match="environment mismatch"):
        resolve(tmp_path, file_value=None, process="Live ")


def test_file_value_used_when_process_unset(tmp_path):
    assert resolve(tmp_path, file_value="staging").name == "staging"


# --- AC4: live only from a root-owned, not group/world-writable regular file in root-owned folders ----------------

@pytest.mark.tc("TC-S0-04-4")
@pytest.mark.parametrize("value", ["live", "staging"])
def test_file_not_owned_by_root_refuses(tmp_path, value):
    with pytest.raises(env.EnvironmentError_, match="env file must be owned by root"):
        resolve(tmp_path, file_value=value, owner_uid=os.getuid() + 1)


@pytest.mark.tc("TC-S0-04-4")
@pytest.mark.parametrize("mode", [0o664, 0o646, 0o666])
def test_file_group_or_world_writable_refuses(tmp_path, mode):
    with pytest.raises(env.EnvironmentError_, match="env file must be owned by root"):
        resolve(tmp_path, file_value="live", mode=mode)


@pytest.mark.tc("TC-S0-04-4")
def test_symlink_to_a_live_file_refuses(tmp_path):
    real = write_env(tmp_path / "elsewhere", "OD_ENV=live\n")
    folder = tmp_path / "etc-optiondesk"
    folder.mkdir()
    (folder / "env").symlink_to(real)
    with pytest.raises(env.EnvironmentError_, match="symlink"):
        env.resolve(env_file=folder / "env", environ={}, root_uid=os.getuid())


@pytest.mark.tc("TC-S0-04-4")
@pytest.mark.parametrize("mode", [0o777, 0o775])
def test_file_in_writable_folder_refuses(tmp_path, mode):
    path = write_env(tmp_path / "etc-optiondesk", "OD_ENV=live\n")
    path.parent.chmod(mode)
    try:
        with pytest.raises(env.EnvironmentError_, match="env folder"):
            env.resolve(env_file=path, environ={}, root_uid=os.getuid())
    finally:
        path.parent.chmod(0o755)


@pytest.mark.tc("TC-S0-04-4")
def test_non_regular_file_refuses(tmp_path):
    folder = tmp_path / "etc-optiondesk"
    folder.mkdir()
    os.mkfifo(folder / "env", 0o644)
    with pytest.raises(env.EnvironmentError_, match="regular file"):
        env.resolve(env_file=folder / "env", environ={}, root_uid=os.getuid())


@pytest.mark.tc("TC-S0-04-4")
@pytest.mark.parametrize("text,match", [
    ("OD_ENV=staging\nOD_ENV=live\n", "more than once"),
    ("OD_ENV=live\nOD_ENV=live\n", "more than once"),
    ("export OD_ENV=live\n", "not KEY=VALUE"),
    ("OD_ENV = live\n", "not KEY=VALUE"),
])
def test_malformed_or_duplicate_lines_refuse(tmp_path, text, match):
    with pytest.raises(env.EnvironmentError_, match=match):
        resolve(tmp_path, text=text)


def test_comments_and_other_keys_are_fine(tmp_path):
    assert resolve(tmp_path, text="# x\n\nOD_COMMIT=abc\nOD_ENV=live\n").is_live


def test_live_file_owned_and_safe_is_live(tmp_path):
    got = resolve(tmp_path, file_value="live", mode=0o644)
    assert got.name == "live" and got.is_live


# --- AC5: process env can never make or change live ---------------------------------------------------------------

@pytest.mark.tc("TC-S0-04-7")
def test_process_live_without_file_refuses(tmp_path):
    with pytest.raises(env.EnvironmentError_, match="environment mismatch"):
        resolve(tmp_path, file_value=None, process="live")


@pytest.mark.tc("TC-S0-04-7")
def test_file_staging_process_live_refuses(tmp_path):
    with pytest.raises(env.EnvironmentError_, match="environment mismatch"):
        resolve(tmp_path, file_value="staging", process="live")


@pytest.mark.tc("TC-S0-04-10")
def test_file_live_process_staging_refuses(tmp_path):
    with pytest.raises(env.EnvironmentError_, match="environment mismatch"):
        resolve(tmp_path, file_value="live", process="staging")


@pytest.mark.tc("TC-S0-04-10")
def test_file_live_process_unset_is_live(tmp_path):
    assert resolve(tmp_path, file_value="live").is_live


def test_mode_bits_helper_matches_stat():
    assert env._unsafe_mode(stat.S_IFREG | 0o664) and not env._unsafe_mode(stat.S_IFREG | 0o644)


def test_cache_keeps_the_first_answer(tmp_path, monkeypatch):
    monkeypatch.setattr(env, "ENV_FILE", tmp_path / "missing")
    monkeypatch.setenv("OD_ENV", "staging")
    env.current.cache_clear()
    assert env.current().name == "staging"
    monkeypatch.setenv("OD_ENV", "test")
    assert env.current().name == "staging"


@pytest.mark.tc("TC-S0-04-4")
def test_non_utf8_env_file_refuses_cleanly(tmp_path):
    path = write_env(tmp_path / "etc-optiondesk", "")
    path.write_bytes(b"OD_ENV=live\n# \xff\n")
    with pytest.raises(env.EnvironmentError_, match="not UTF-8"):
        env.resolve(env_file=path, environ={}, root_uid=os.getuid())


def test_mismatch_message_does_not_echo_unknown_values(tmp_path):
    with pytest.raises(env.EnvironmentError_) as e:
        resolve(tmp_path, file_value="staging", process="sk-SECRET")
    assert "sk-SECRET" not in str(e.value)


def test_gateway_has_no_instance_dict():
    assert not hasattr(BrokerGateway(RecordingTransport()), "__dict__")
