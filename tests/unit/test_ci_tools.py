"""Tests for the CI checks themselves (PBI S0-02)."""
import json
import subprocess

import pytest

from tools import check_no_secrets, check_pr_title, traceability


@pytest.mark.tc("TC-S0-02-1")
@pytest.mark.parametrize("path", ["secrets.yaml", "deploy/.env", "a/token.json", "key.pem", "x/y.db", "data/x.csv",
                                  "store/bars.parquet", "runtime/kite_session.json",
                                  ".ENV", "KEY.PEM", "Token.json", ".envrc", "prod.env", "secrets.toml",
                                  "credentials.json", ".netrc", ".claude/settings.local.json", "client.p12",
                                  "kite_session.pkl", "bars.duckdb"])
def test_secret_and_data_files_are_refused(path):
    assert check_no_secrets.bad_paths([path]) == [path]


@pytest.mark.parametrize("path", ["README.md", "src/optiondesk/env.py", "deploy/.env.example", "deploy/.ENV.example",
                                  "docs/data-notes.md", "src/optiondesk/environment.py"])
def test_ordinary_files_pass(path):
    assert check_no_secrets.bad_paths([path]) == []


def test_real_server_address_is_refused_placeholder_allowed(tmp_path):
    real = tmp_path / "a.md"
    real.write_text("open https://" + "-".join(["198", "51", "100", "7"]) + ".sslip.io")  # built, so this file passes
    fake = tmp_path / "b.md"
    fake.write_text("open https://203-0-113-10.sslip.io and https://<your-ip-with-dashes>.sslip.io")
    assert check_no_secrets.addresses([str(real), str(fake)]) == [str(real)]


def _fake_value(n: int = 32) -> str:
    return ("Ab3" * n)[:n]  # 32 alphanumerics, built at run time so this file passes the scan


@pytest.mark.tc("TC-S0-02-6")
@pytest.mark.parametrize("line", [
    'access_token = "{v}"', "api_secret: {v}", "KITE_API_SECRET={v}x", '"access_token": "{v}"',
    'kite.set_access_token("{v}")', 'kite.generate_session("{v}", api_secret="{v}")', 'access_token: str = "{v}"',
    'os.getenv("KITE_ACCESS_TOKEN", "{v}")', '"accessToken": "{v}"', '"apiSecret": "{v}"', "api-secret: {v}",
    '{{\\"access_token\\": \\"{v}\\"}}', 'b"access_token={v}"', 'f"access_token={v}"', "accessToken := \"{v}\"",
    "Authorization: token abcdef0123456789:{v}",
])
def test_secret_line_named_by_file_and_line_value_not_printed(tmp_path, capsys, line):
    value = _fake_value()
    src = tmp_path / "x.py"
    src.write_text("import os\n\n" + line.format(v=value) + "\n")
    found = check_no_secrets.content_findings([str(src)])
    assert [(f.path, f.line) for f in found] == [(str(src), 3)]
    assert check_no_secrets.main([str(src)]) == 1
    out = capsys.readouterr().out
    assert f"{src}:3:" in out and value not in out


@pytest.mark.tc("TC-S0-02-6")
def test_enctoken_with_base64_characters_is_flagged(tmp_path):
    f = tmp_path / "cookies.txt"
    f.write_text("enctoken=" + ("aB3+/x" * 10) + "\n")
    assert [x.line for x in check_no_secrets.content_findings([str(f)])] == [1]


@pytest.mark.tc("TC-S0-02-6")
@pytest.mark.parametrize("header", ["PRIVATE KEY", "RSA PRIVATE KEY", "OPENSSH PRIVATE KEY", "PGP PRIVATE KEY BLOCK"])
def test_pem_header_is_flagged(tmp_path, header):
    f = tmp_path / "notes.md"
    f.write_text("intro\n" + "-" * 5 + "BEGIN " + header + "-" * 5 + "\n")
    assert [x.line for x in check_no_secrets.content_findings([str(f)])] == [2]


@pytest.mark.tc("TC-S0-02-1")
@pytest.mark.parametrize("sep,host", [("-", "sslip.io"), (".", "sslip.io"), ("-", "SSLIP.IO"), (".", "nip.io")])
def test_server_address_forms_are_flagged(tmp_path, sep, host):
    f = tmp_path / "a.md"
    f.write_text("https://" + sep.join(["198", "51", "100", "7"]) + "." + host + "\n")
    assert [x.line for x in check_no_secrets.content_findings([str(f)])] == [1]


@pytest.mark.tc("TC-S0-02-1")
def test_server_address_named_by_line(tmp_path, capsys):
    f = tmp_path / "deploy.md"
    f.write_text("a\nb\nhttps://" + "-".join(["198", "51", "100", "7"]) + ".sslip.io\n")
    assert check_no_secrets.main([str(f)]) == 1
    assert f"{f}:3: real server address" in capsys.readouterr().out


@pytest.mark.parametrize("text", [
    "access_token = os.environ['KITE_ACCESS_TOKEN']\n",
    "api_secret: <from secrets.yaml>\n",
    "access_token = 'short'\n",
    "see https://203-0-113-10.sslip.io\n",
    "see https://203.0.113.10.sslip.io\n",
    "def test_secret_line_named_by_file_and_line_value_not_printed_for_access_token():\n",
])
def test_ordinary_lines_pass(tmp_path, text):
    f = tmp_path / "ok.py"
    f.write_text(text)
    assert check_no_secrets.content_findings([str(f)]) == []


@pytest.mark.tc("TC-S0-02-6")
def test_binary_files_are_scanned_byte_for_byte(tmp_path):
    f = tmp_path / "logo.png"
    f.write_bytes(b"\x89PNG\x00\x00\n" + ("access_token=" + _fake_value()).encode())
    assert [x.line for x in check_no_secrets.content_findings([str(f)])] == [2]


@pytest.mark.tc("TC-S0-02-6")
def test_utf16_file_is_decoded_and_scanned(tmp_path):
    f = tmp_path / "out.txt"
    f.write_bytes(("x\r\naccess_token=" + _fake_value() + "\r\n").encode("utf-16"))
    assert [x.line for x in check_no_secrets.content_findings([str(f)])] == [2]


@pytest.mark.tc("TC-S0-02-1")
def test_oversized_or_unreadable_files_fail_closed(tmp_path, monkeypatch):
    big = tmp_path / "huge.log"
    big.write_bytes(b"x" * 20)
    monkeypatch.setattr(check_no_secrets, "MAX_BYTES", 10)
    gone = tmp_path / "gone.txt"
    assert {(f.path, f.line) for f in check_no_secrets.content_findings([str(big), str(gone)])} == {
        (str(big), 0), (str(gone), 0)}


@pytest.mark.tc("TC-S0-02-1")
def test_paths_with_spaces_and_non_ascii_names_are_scanned(tmp_path, monkeypatch):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "token copy.json").write_text("{}\n")
    (tmp_path / "café.md").write_text("access_token=" + _fake_value() + "\n")
    subprocess.run(["git", "-C", str(tmp_path), "add", "."], check=True)
    monkeypatch.chdir(tmp_path)
    assert sorted(check_no_secrets.tracked_files()) == ["café.md", "token copy.json"]
    assert check_no_secrets.main([]) == 1


def test_patterns_file_parses_and_repo_is_clean():
    assert len(check_no_secrets.load_patterns()) >= 2
    assert check_no_secrets.main([]) == 0


@pytest.mark.tc("TC-S0-02-4")
@pytest.mark.parametrize("title,good", [("Add calendar", False), ("Add calendar (#12)", True),
                                        ("feat(rules): dated lot sizes (#3)  ", True), ("fix #12", False)])
def test_pr_title_names_its_pbi(title, good):
    assert check_pr_title.ok(title) is good


JUNIT = """<testsuites><testsuite>
<testcase classname="tests.unit.test_x" name="test_a"/>
<testcase classname="tests.unit.test_x" name="test_b"><failure message="x"/></testcase>
</testsuite></testsuites>"""


@pytest.mark.tc("TC-S0-02-2")
def test_traceability_matrix(tmp_path):
    junit = tmp_path / "junit.xml"
    junit.write_text(JUNIT)
    trace = {"tests.unit.test_x::test_a": {"req": ["MKT-01"], "tc": ["TC-F-01-1"]},
             "tests.unit.test_x::test_b": {"req": ["MKT-01"], "tc": ["TC-F-01-2"]}}
    rows = traceability.matrix(trace, traceability.results(str(junit)))
    assert sorted(rows["MKT-01"]) == [("TC-F-01-1", "tests.unit.test_x::test_a", "pass"),
                                      ("TC-F-01-2", "tests.unit.test_x::test_b", "FAIL")]
    text = traceability.render(rows, {"MKT-01": "MUST/NN  rules", "MKT-02": "MUST  master"})
    assert "| MKT-01 | MUST/NN | TC-F-01-2 |" in text and "no test yet: MKT-02" in text


@pytest.mark.tc("TC-S0-02-3")
def test_traceability_strict_fails_on_unknown_id(tmp_path, capsys):
    junit = tmp_path / "junit.xml"
    junit.write_text(JUNIT)
    trace = tmp_path / "trace.json"
    trace.write_text(json.dumps({"tests.unit.test_x::test_a": {"req": ["XYZ-99"], "tc": []}}))
    assert traceability.main([str(trace), str(junit), "--strict"]) == 1
    assert "XYZ-99" in capsys.readouterr().err


@pytest.mark.tc("TC-S0-02-3")
@pytest.mark.parametrize("tc,good", [("TC-S0-02-3", True), ("TC-F-01-1", True), ("TC-B-10a-2", True),
                                     ("TC-S0-2-3", False), ("tc-F-01-1", False), ("TC-F-01", False)])
def test_traceability_strict_checks_test_case_id_form(tmp_path, capsys, tc, good):
    junit = tmp_path / "junit.xml"
    junit.write_text(JUNIT)
    trace = tmp_path / "trace.json"
    trace.write_text(json.dumps({"tests.unit.test_x::test_a": {"req": ["MKT-01"], "tc": [tc]}}))
    assert traceability.main([str(trace), str(junit), "--strict"]) == (0 if good else 1)
    assert (tc in capsys.readouterr().err) is not good


@pytest.mark.tc("TC-S0-02-2")
@pytest.mark.parametrize("nodeid,name,key", [
    ("tests/unit/test_x.py::test_a", "test_a", "tests.unit.test_x::test_a"),
    ("tests/unit/test_x.py::TestCls::test_b[p-1]", "test_b[p-1]", "tests.unit.test_x.TestCls::test_b[p-1]"),
])
def test_trace_keys_match_junit_names(nodeid, name, key):
    from tools.trace_plugin import junit_key
    assert junit_key(nodeid, name) == key


@pytest.mark.tc("TC-S0-02-3")
def test_traceability_strict_fails_on_a_marked_test_missing_from_junit(tmp_path, capsys):
    junit = tmp_path / "junit.xml"
    junit.write_text(JUNIT)
    trace = tmp_path / "trace.json"
    trace.write_text(json.dumps({"tests.unit.test_x.TestCls::test_c": {"req": ["MKT-01"], "tc": ["TC-F-01-3"]}}))
    assert traceability.main([str(trace), str(junit), "--strict"]) == 1
    assert "tests.unit.test_x.TestCls::test_c" in capsys.readouterr().err


def test_requirement_ids_file_parses():
    ids = traceability.known_ids()
    assert "MKT-01" in ids and ids["MKT-01"].startswith("MUST/NN")
