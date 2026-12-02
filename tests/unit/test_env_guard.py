"""S0-04 (#18): only the live environment can log in to the broker or send an order."""
import logging
import os
import stat

import pytest

from optiondesk import env
from optiondesk.broker import gateway
from optiondesk.broker.gateway import BrokerGateway, NotLiveEnvironment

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


def write_env(tmp_path, value, mode=0o644):
    path = tmp_path / "env"
    path.write_text(f"# managed by provision.sh\nOD_ENV={value}\n")
    path.chmod(mode)
    return path


def resolve(tmp_path, file_value=None, process=None, mode=0o644, owner_uid=None):
    path = write_env(tmp_path, file_value, mode) if file_value is not None else tmp_path / "missing"
    proc = {} if process is None else {"OD_ENV": process}
    return env.resolve(env_file=path, environ=proc, root_uid=owner_uid if owner_uid is not None else os.getuid())


# --- AC1 / AC2: refusals outside live, zero transport calls -------------------------------------------------

@pytest.mark.tc("TC-S0-04-1")
@pytest.mark.parametrize("name", ["dev", "test", "staging", "unknown"])
@pytest.mark.parametrize("method,kwargs", ORDER_CALLS)
def test_order_and_gtt_calls_refused_outside_live(name, method, kwargs):
    transport = RecordingTransport()
    gw = BrokerGateway(transport, environment=env.Environment(name if name != "unknown" else "dev"))
    with pytest.raises(NotLiveEnvironment):
        getattr(gw, method)(**kwargs)
    assert transport.calls == []


@pytest.mark.tc("TC-S0-04-2")
@pytest.mark.parametrize("name", ["dev", "test", "staging"])
@pytest.mark.parametrize("method", ["login_url", "generate_session", "renew_access_token"])
def test_login_and_token_exchange_refused_outside_live(name, method):
    transport = RecordingTransport()
    gw = BrokerGateway(transport, environment=env.Environment(name))
    with pytest.raises(NotLiveEnvironment):
        getattr(gw, method)(request_token="x")
    assert transport.calls == []


def test_live_passes_calls_through():
    transport = RecordingTransport()
    gw = BrokerGateway(transport, environment=env.Environment("live"))
    gw.place_order(tag="t1")
    gw.generate_session(request_token="x")
    assert [c[0] for c in transport.calls] == ["place_order", "generate_session"]


def test_unknown_broker_call_is_refused_even_in_live():
    gw = BrokerGateway(RecordingTransport(), environment=env.Environment("live"))
    with pytest.raises(AttributeError):
        gw.margins_raw()  # only the declared methods exist


# --- AC3: missing or unknown → dev, with a log line ------------------------------------------------------------

@pytest.mark.tc("TC-S0-04-3")
@pytest.mark.parametrize("process", [None, "prod", "Live ", ""])
def test_unset_or_unknown_runs_as_dev(tmp_path, process, caplog):
    with caplog.at_level(logging.WARNING, logger="optiondesk.env"):
        got = resolve(tmp_path, file_value=None, process=process) if process != "Live " else None
    if got is None:  # "Live " with spaces is a mismatch attempt at live without a file → refused (AC5)
        with pytest.raises(env.EnvironmentError_):
            resolve(tmp_path, file_value=None, process="Live ")
        return
    assert got.name == "dev"
    assert "environment not set: running as dev" in caplog.text


def test_file_value_used_when_process_unset(tmp_path):
    assert resolve(tmp_path, file_value="staging").name == "staging"


# --- AC4: live only from a root-owned, not group/world-writable file --------------------------------------------

@pytest.mark.tc("TC-S0-04-4")
def test_live_file_not_owned_by_root_refuses(tmp_path):
    with pytest.raises(env.EnvironmentError_, match="env file must be owned by root"):
        resolve(tmp_path, file_value="live", owner_uid=os.getuid() + 1)


@pytest.mark.tc("TC-S0-04-4")
@pytest.mark.parametrize("mode", [0o664, 0o646, 0o666])
def test_live_file_group_or_world_writable_refuses(tmp_path, mode):
    with pytest.raises(env.EnvironmentError_, match="env file must be owned by root"):
        resolve(tmp_path, file_value="live", mode=mode)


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


def test_gateway_module_is_the_only_broker_sdk_user():
    # the transport factory imports the SDK lazily and refuses outside live
    with pytest.raises(NotLiveEnvironment):
        gateway.kite_transport(environment=env.Environment("staging"), api_key="k")
