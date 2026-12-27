import pytest
from pytest_httpx import HTTPXMock

from enea_outages.cli import main

CANCELLED_BLOCK = """
<div class="unpl block info">
    <h4 class="title_">Cancelled Area</h4>
    <p class="bold subtext">
        15 października 2026 r. w godz. 08:00 - 12:00
        <p class="bold red">WYŁĄCZENIE ODWOŁANE</p><br />
    </p>
    <p class="description">Cancelled description.</p>
</div>
"""

RESOLVED_BLOCK = """
<div class="unpl block info">
    <h4 class="title_">Resolved Area</h4>
    <p class="bold subtext">15 października 2026 r. do godziny 12:00 <span>awaria usunięta</span></p>
    <p class="description">Resolved description.</p>
</div>
"""

ACTIVE_BLOCK = """
<div class="unpl block info">
    <h4 class="title_">Active Area</h4>
    <p class="bold subtext">15 października 2026 r. w godz. 08:00 - 12:00</p>
    <p class="description">Active description.</p>
</div>
"""

UNPARSEABLE_BLOCK = """
<div class="unpl block info">
    <h4 class="title_">Broken Area</h4>
    <p class="bold subtext">not a date at all</p>
    <p class="description">Broken description.</p>
</div>
"""


def run_cli(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], *args: str) -> str:
    monkeypatch.setattr("sys.argv", ["enea-outages", *args])
    main()
    return capsys.readouterr().out


def test_cli_marks_cancelled_outage(
    httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    httpx_mock.add_response(text=f"<html><body>{CANCELLED_BLOCK}{ACTIVE_BLOCK}</body></html>")
    out = run_cli(monkeypatch, capsys, "--type", "planned")

    assert "Found 2 outage notice(s)" in out
    assert out.count("*** WYŁĄCZENIE ODWOŁANE ***") == 1
    assert out.index("ODWOŁANE") < out.index("Cancelled Area") < out.index("Active Area")
    assert "AWARIA USUNIĘTA" not in out
    assert "Warning" not in out


def test_cli_marks_resolved_outage(
    httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    httpx_mock.add_response(text=f"<html><body>{RESOLVED_BLOCK}</body></html>")
    out = run_cli(monkeypatch, capsys, "--type", "unplanned")

    assert "*** AWARIA USUNIĘTA ***" in out
    assert "ODWOŁANE" not in out


def test_cli_warns_about_skipped_blocks_even_without_results(
    httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    httpx_mock.add_response(text=f"<html><body>{UNPARSEABLE_BLOCK}</body></html>")
    out = run_cli(monkeypatch, capsys, "--type", "planned")

    assert "Warning: 1 outage notice(s)" in out
    assert "No outages found" in out
