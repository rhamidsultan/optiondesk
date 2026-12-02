"""Tests for the CI checks themselves (PBI S0-02)."""
import json

import pytest

from tools import check_no_secrets, check_pr_title, traceability


@pytest.mark.tc("TC-S0-02-1")
@pytest.mark.parametrize("path", ["secrets.yaml", "deploy/.env", "a/token.json", "key.pem", "x/y.db", "data/x.csv",
                                  "store/bars.parquet", "runtime/kite_session.json"])
def test_secret_and_data_files_are_refused(path):
    assert check_no_secrets.bad_paths([path]) == [path]


@pytest.mark.parametrize("path", ["README.md", "src/optiondesk/env.py", "deploy/.env.example", "docs/data-notes.md"])
def test_ordinary_files_pass(path):
    assert check_no_secrets.bad_paths([path]) == []


def test_real_server_address_is_refused_placeholder_allowed(tmp_path):
    real = tmp_path / "a.md"
    real.write_text("open https://" + "-".join(["198", "51", "100", "7"]) + ".sslip.io")  # built, so this file passes
    fake = tmp_path / "b.md"
    fake.write_text("open https://203-0-113-10.sslip.io and https://<your-ip-with-dashes>.sslip.io")
    assert check_no_secrets.addresses([str(real), str(fake)]) == [str(real)]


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


def test_requirement_ids_file_parses():
    ids = traceability.known_ids()
    assert "MKT-01" in ids and ids["MKT-01"].startswith("MUST/NN")
