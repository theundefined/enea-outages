"""The site answers with HTTP 200 also when it does not serve the outages page."""

import pytest
from pytest_httpx import HTTPXMock

from enea_outages import EneaOutagesClient, UnexpectedPageError
from enea_outages.cli import main
from enea_outages.models import OutageType

# Minimal excerpt of the notice served in December 2026.
MAINTENANCE_PAGE = """
<!DOCTYPE html>
<html lang="en">
<head><title>Strona zablokowana</title></head>
<body>
    <div class="container"><div class="text">
        <h3>PRACE SERWISOWE</h3>
        <p><br>W chwili obecnej prowadzone są prace administracyjne.<br>Strona niebawem będzie dostępna.</p>
    </div></div>
</body>
</html>
"""

# An outages page without any notices: only the search form is left.
EMPTY_OUTAGES_PAGE = """
<html><body>
    <form>
        <select id="oddzial" name="oddzial"><option value="Poznań">Oddział Poznań</option></select>
        <select id="rejon" name="rejon"><option value="12">Opalenica</option></select>
        <input name="unpl_city"><input name="unpl_street">
    </form>
</body></html>
"""

FETCHING_CALLS = {
    "planned": lambda c: c.get_outages_for_department("Poznań", OutageType.PLANNED),
    "unplanned": lambda c: c.get_outages_for_department("Poznań", OutageType.UNPLANNED),
    "planned_city": lambda c: c.get_outages_for_department("Poznań", OutageType.PLANNED, city="Poznań"),
    "unplanned_street": lambda c: c.get_outages_for_department("Poznań", OutageType.UNPLANNED, street="Kwiatowa"),
    "address": lambda c: c.get_outages_for_address("Kwiatowa"),
    "departments": lambda c: c.get_available_departments(),
    "areas": lambda c: c.get_available_areas("Poznań"),
    "deprecated_region": lambda c: c.get_outages_for_region("Poznań"),
    "deprecated_regions": lambda c: c.get_available_regions(),
}


@pytest.fixture
def client():
    with EneaOutagesClient() as client:
        yield client


@pytest.mark.filterwarnings("ignore::DeprecationWarning")
@pytest.mark.parametrize("call", FETCHING_CALLS.values(), ids=FETCHING_CALLS.keys())
def test_maintenance_page_raises(client: EneaOutagesClient, httpx_mock: HTTPXMock, call):
    httpx_mock.add_response(text=MAINTENANCE_PAGE)
    with pytest.raises(UnexpectedPageError, match="Strona zablokowana.*maintenance"):
        call(client)


@pytest.mark.parametrize("body", ["", "<html><body></body></html>", "<title></title><p>Service unavailable</p>"])
def test_page_without_title_raises(client: EneaOutagesClient, httpx_mock: HTTPXMock, body: str):
    httpx_mock.add_response(text=body)
    with pytest.raises(UnexpectedPageError):
        client.get_outages_for_department("Poznań")


@pytest.mark.parametrize("name", ["planned", "unplanned", "planned_city", "unplanned_street", "address"])
def test_outages_page_without_notices_returns_empty_list(client: EneaOutagesClient, httpx_mock: HTTPXMock, name: str):
    httpx_mock.add_response(text=EMPTY_OUTAGES_PAGE)
    assert FETCHING_CALLS[name](client) == []


@pytest.mark.parametrize(
    "field",
    [
        '<select id="oddzial"></select>',
        '<select name="oddzial"></select>',
        '<select id="rejon"></select>',
        '<input name="unpl_city">',
        '<input name="unpl_street">',
    ],
)
def test_single_form_field_is_enough_to_accept_page(client: EneaOutagesClient, httpx_mock: HTTPXMock, field: str):
    httpx_mock.add_response(text=f"<html><body>{field}</body></html>")
    assert client.get_outages_for_department("Poznań") == []


def test_unparseable_notice_is_not_an_unexpected_page(client: EneaOutagesClient, httpx_mock: HTTPXMock):
    httpx_mock.add_response(text='<div class="unpl block info"><p class="bold subtext">not a date</p></div>')
    assert client.get_outages_for_department("Poznań") == []


@pytest.mark.parametrize(
    "args",
    [
        ["--type", "planned"],
        ["--address", "Kwiatowa"],
        ["--list-departments"],
        ["--list-areas"],
        ["--area", "Opalenica"],
    ],
)
def test_cli_maintenance_page_exits_with_error(
    httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], args: list[str]
):
    httpx_mock.add_response(text=MAINTENANCE_PAGE)
    monkeypatch.setattr("sys.argv", ["enea-outages", *args])
    with pytest.raises(SystemExit) as exc_info:
        main()

    assert exc_info.value.code == 1
    captured = capsys.readouterr()
    assert "Error: The Enea website did not return an outages page" in captured.err
    assert "No outages found" not in captured.out
    assert "Could not retrieve" not in captured.out


def test_cli_empty_outages_page_is_not_an_error(
    httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    httpx_mock.add_response(text=EMPTY_OUTAGES_PAGE)
    monkeypatch.setattr("sys.argv", ["enea-outages", "--type", "planned"])
    main()
    captured = capsys.readouterr()
    assert "No outages found" in captured.out
    assert captured.err == ""
