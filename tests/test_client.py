from datetime import datetime

import httpx
import pytest
from bs4 import BeautifulSoup
from pytest_httpx import HTTPXMock

from enea_outages.client import EneaOutagesClient
from enea_outages.models import Outage, OutageType

# --- Test Data ---

SAMPLE_UNPLANNED_BLOCK = """
<div class="unpl block info">
    <h4 class="title_">Test Unplanned Area</h4>
    <p class="bold subtext">
        29 listopada 2025 r.  do godziny 14:30
    </p>
    <p class="description">Unplanned outage description.</p>
</div>
"""

SAMPLE_PLANNED_BLOCK = """
<div class="unpl block info">
    <h4 class="title_">Test Planned Area</h4>
    <p class="bold subtext">
        8 grudnia 2025 r. w godz. 08:00 - 16:00
    </p>
    <p class="description">Planned outage description.</p>
</div>
"""

# Multi-day outage: the visible text switches to an ISO end date (issue #12).
SAMPLE_MULTI_DAY_BLOCK = """
<div class="unpl block info">
    <h4 class="title_">Test Multi-day Area</h4>
    <p class="bold subtext">
        20 października 2026 r. w godz. 08:30 - 2026-10-23 17:00
        <!-- 2026-10-20 - 2026-10-23, w godz. 2026-10-20 08:30 - 2026-10-23 17:00 -->
    </p>
    <p class="description">Multi-day outage description.</p>
</div>
"""

# Cancelled outage: the site nests another <p> in the date paragraph (issue #13).
SAMPLE_CANCELLED_BLOCK = """
<div class="unpl block info">
    <h4 class="title_">Test Cancelled Area</h4>
    <p class="bold subtext">
        15 października 2026 r. w godz. 08:00 - 12:00
        <!-- 2026-10-15, w godz. 2026-10-15 08:00 - 2026-10-15 12:00 -->
        <p class="bold red">WYŁĄCZENIE ODWOŁANE</p><br />
    </p>
    <p class="description">Cancelled outage description.</p>
</div>
"""

# The exact position of the "awaria usunięta" span is an assumption (issue #13 does not show it).
SAMPLE_RESOLVED_BLOCK = """
<div class="unpl block info">
    <h4 class="title_">Test Resolved Area</h4>
    <p class="bold subtext">
        15 października 2026 r.  do godziny 14:30
    </p>
    <span class="green">awaria usunięta</span>
    <p class="description">Resolved outage description.</p>
</div>
"""

SAMPLE_UNPARSEABLE_BLOCK = """
<div class="unpl block info">
    <h4 class="title_">Broken Block</h4>
    <p class="bold subtext">not a date at all</p>
    <p class="description">Broken description.</p>
</div>
"""

SAMPLE_HTML_PAGE_WITH_REGIONS = """
<html>
    <body>
        <select id="oddzial" name="oddzial">
            <option value="">wybierz oddział</option>
            <option value="Zielona Góra">Oddział Zielona Góra</option>
            <option value="Poznań" selected="selected">Oddział Poznań</option>
        </select>
    </body>
</html>
"""

# --- Fixtures ---


@pytest.fixture
def sync_client():
    return EneaOutagesClient()


# --- Parsing Tests ---


def test_parse_planned_date_format(sync_client: EneaOutagesClient):
    date_str = "8 grudnia 2025 r. w godz. 08:00 - 16:00"
    start_time, end_time = sync_client._parse_date_formats(date_str)
    assert start_time == datetime(2025, 12, 8, 8, 0)
    assert end_time == datetime(2025, 12, 8, 16, 0)


def test_parse_unplanned_date_format(sync_client: EneaOutagesClient):
    date_str = "29 listopada 2025 r. do godziny 14:30"
    start_time, end_time = sync_client._parse_date_formats(date_str)
    assert start_time is None
    assert end_time == datetime(2025, 11, 29, 14, 30)


def test_parse_invalid_date_format(sync_client: EneaOutagesClient):
    date_str = "Invalid date string"
    with pytest.raises(ValueError, match="Could not parse date information"):
        sync_client._parse_date_formats(date_str)


def test_parse_outage_block_planned(sync_client: EneaOutagesClient):
    soup = BeautifulSoup(SAMPLE_PLANNED_BLOCK, "html.parser")
    outage = sync_client._parse_outage_block(soup.find("div"))
    assert outage.region == "Test Planned Area"
    assert outage.start_time == datetime(2025, 12, 8, 8, 0)
    assert outage.end_time == datetime(2025, 12, 8, 16, 0)


def test_parse_outage_block_unplanned(sync_client: EneaOutagesClient):
    soup = BeautifulSoup(SAMPLE_UNPLANNED_BLOCK, "html.parser")
    outage = sync_client._parse_outage_block(soup.find("div"))
    assert outage.region == "Test Unplanned Area"
    assert outage.start_time is None
    assert outage.end_time == datetime(2025, 11, 29, 14, 30)


# --- Client Method Tests ---


def test_get_available_departments_sync(sync_client: EneaOutagesClient, httpx_mock: HTTPXMock):
    httpx_mock.add_response(text=SAMPLE_HTML_PAGE_WITH_REGIONS)
    departments = sync_client.get_available_departments()
    assert departments == ["Zielona Góra", "Poznań"]


def test_get_outages_for_department_unplanned_sync(sync_client: EneaOutagesClient, httpx_mock: HTTPXMock):
    httpx_mock.add_response(
        url=f"{EneaOutagesClient.BASE_URL}?page={OutageType.UNPLANNED.value}&oddzial=Pozna%C5%84",
        text=f"<html><body>{SAMPLE_UNPLANNED_BLOCK}</body></html>",
    )
    outages = sync_client.get_outages_for_department("Poznań", OutageType.UNPLANNED)
    assert len(outages) == 1
    assert outages[0].region == "Test Unplanned Area"
    assert outages[0].start_time is None
    assert outages[0].end_time == datetime(2025, 11, 29, 14, 30)


def test_get_outages_for_department_planned_sync(sync_client: EneaOutagesClient, httpx_mock: HTTPXMock):
    httpx_mock.add_response(
        url=f"{EneaOutagesClient.BASE_URL}?page={OutageType.PLANNED.value}&oddzial=Pozna%C5%84",
        text=f"<html><body>{SAMPLE_PLANNED_BLOCK}</body></html>",
    )
    outages = sync_client.get_outages_for_department("Poznań", OutageType.PLANNED)
    assert len(outages) == 1
    assert outages[0].region == "Test Planned Area"
    assert outages[0].start_time == datetime(2025, 12, 8, 8, 0)
    assert outages[0].end_time == datetime(2025, 12, 8, 16, 0)


def test_get_outages_for_department_with_area_city_street_sync(sync_client: EneaOutagesClient, httpx_mock: HTTPXMock):
    httpx_mock.add_response(
        method="POST",
        url="https://wylaczenia.operator.enea.pl/awarie/",
        match_content=b"page=awarie&oddzial=Pozna%C5%84&rejon=12&unpl_city=Komorniki&unpl_street=Kwiatowa",
        text=f"<html><body>{SAMPLE_UNPLANNED_BLOCK}</body></html>",
    )
    outages = sync_client.get_outages_for_department(
        "Poznań", OutageType.UNPLANNED, area="12", city="Komorniki", street="Kwiatowa"
    )
    assert len(outages) == 1
    assert outages[0].region == "Test Unplanned Area"


def test_get_outages_for_address_unplanned_sync(sync_client: EneaOutagesClient, httpx_mock: HTTPXMock):
    httpx_mock.add_response(
        url=f"{EneaOutagesClient.BASE_URL}?page={OutageType.UNPLANNED.value}&oddzial=Pozna%C5%84",
        text=f"<html><body>{SAMPLE_UNPLANNED_BLOCK}</body></html>",
        status_code=200,
    )
    httpx_mock.add_response(  # Second call for 'NonExistent'
        url=f"{EneaOutagesClient.BASE_URL}?page={OutageType.UNPLANNED.value}&oddzial=Pozna%C5%84",
        text=f"<html><body>{SAMPLE_UNPLANNED_BLOCK}</body></html>",
        status_code=200,
    )

    outages = sync_client.get_outages_for_address("Unplanned outage", "Poznań", OutageType.UNPLANNED)
    assert len(outages) == 1
    assert "Unplanned outage" in outages[0].description

    outages_no_match = sync_client.get_outages_for_address("NonExistent Street", "Poznań", OutageType.UNPLANNED)
    assert len(outages_no_match) == 0


def test_get_outages_for_address_planned_sync(sync_client: EneaOutagesClient, httpx_mock: HTTPXMock):
    httpx_mock.add_response(
        url=f"{EneaOutagesClient.BASE_URL}?page={OutageType.PLANNED.value}&oddzial=Pozna%C5%84",
        text=f"<html><body>{SAMPLE_PLANNED_BLOCK}</body></html>",
        status_code=200,
    )
    httpx_mock.add_response(  # Second call for 'NonExistent'
        url=f"{EneaOutagesClient.BASE_URL}?page={OutageType.PLANNED.value}&oddzial=Pozna%C5%84",
        text=f"<html><body>{SAMPLE_PLANNED_BLOCK}</body></html>",
        status_code=200,
    )
    outages = sync_client.get_outages_for_address("Planned outage", "Poznań", OutageType.PLANNED)
    assert len(outages) == 1
    assert "Planned outage" in outages[0].description

    outages_no_match = sync_client.get_outages_for_address("NonExistent Street", "Poznań", OutageType.PLANNED)
    assert len(outages_no_match) == 0


def test_http_error_sync(sync_client: EneaOutagesClient, httpx_mock: HTTPXMock):
    httpx_mock.add_response(status_code=500)
    with pytest.raises(httpx.HTTPStatusError):
        sync_client.get_outages_for_department("Poznań")


# --- Edge Case Tests ---


def test_parse_date_format_unknown_month_planned(sync_client: EneaOutagesClient):
    date_str = "8 marsjanina 2025 r. w godz. 08:00 - 16:00"
    with pytest.raises(ValueError, match="Unknown month name"):
        sync_client._parse_date_formats(date_str)


def test_parse_date_format_unknown_month_unplanned(sync_client: EneaOutagesClient):
    date_str = "19 marsjanina 2025 r. do godziny 12:30"
    with pytest.raises(ValueError, match="Unknown month name"):
        sync_client._parse_date_formats(date_str)


def test_get_outages_for_department_skips_unparseable_block(
    sync_client: EneaOutagesClient, httpx_mock: HTTPXMock, caplog: pytest.LogCaptureFixture
):
    unparseable_block = """
    <div class="unpl block info">
        <h4 class="title_">Broken Block</h4>
        <p class="bold subtext">not a date at all</p>
        <p class="description">Broken description.</p>
    </div>
    """
    httpx_mock.add_response(
        text=f"<html><body>{unparseable_block}{SAMPLE_UNPLANNED_BLOCK}</body></html>",
    )
    with caplog.at_level("WARNING"):
        outages = sync_client.get_outages_for_department("Poznań", OutageType.UNPLANNED)

    assert len(outages) == 1
    assert outages[0].region == "Test Unplanned Area"
    assert "Error parsing outage block" in caplog.text


def test_get_outages_for_department_skips_block_raising_attribute_error(
    sync_client: EneaOutagesClient,
    httpx_mock: HTTPXMock,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
):
    httpx_mock.add_response(
        text=f"<html><body>{SAMPLE_UNPLANNED_BLOCK}</body></html>",
    )

    def raise_attribute_error(self, block):
        raise AttributeError("simulated malformed block")

    monkeypatch.setattr(EneaOutagesClient, "_parse_outage_block", raise_attribute_error)

    with caplog.at_level("WARNING"):
        outages = sync_client.get_outages_for_department("Poznań", OutageType.UNPLANNED)

    assert outages == []
    assert "Error parsing outage block" in caplog.text


def test_get_available_areas_sync(sync_client: EneaOutagesClient, httpx_mock: HTTPXMock):
    httpx_mock.add_response(
        text=(
            "<html><body>"
            '<select id="rejon" name="rejon">'
            '<option value="7">Poznań</option>'
            '<option value="12">Opalenica</option>'
            "</select>"
            "</body></html>"
        )
    )
    areas = sync_client.get_available_areas("Poznań")
    assert areas == {"7": "Poznań", "12": "Opalenica"}


def test_get_available_areas_no_select_tag(sync_client: EneaOutagesClient, httpx_mock: HTTPXMock):
    httpx_mock.add_response(
        text="<html><body><select id='oddzial'></select><p>No rejon selector here.</p></body></html>"
    )
    areas = sync_client.get_available_areas("Szczecin")
    assert areas == {}


def test_get_available_departments_no_select_tag(sync_client: EneaOutagesClient, httpx_mock: HTTPXMock):
    httpx_mock.add_response(text="<html><body><input name='unpl_city'><p>No region selector here.</p></body></html>")
    departments = sync_client.get_available_departments()
    assert departments == []


# --- Backward Compatibility Tests ---


def test_get_outages_for_region_is_deprecated_alias(sync_client: EneaOutagesClient, httpx_mock: HTTPXMock):
    httpx_mock.add_response(
        url=f"{EneaOutagesClient.BASE_URL}?page={OutageType.PLANNED.value}&oddzial=Pozna%C5%84",
        text=f"<html><body>{SAMPLE_PLANNED_BLOCK}</body></html>",
    )
    with pytest.warns(DeprecationWarning, match="get_outages_for_department"):
        outages = sync_client.get_outages_for_region(region="Poznań", outage_type=OutageType.PLANNED)
    assert len(outages) == 1
    assert outages[0].region == "Test Planned Area"


def test_get_available_regions_is_deprecated_alias(sync_client: EneaOutagesClient, httpx_mock: HTTPXMock):
    httpx_mock.add_response(text=SAMPLE_HTML_PAGE_WITH_REGIONS)
    with pytest.warns(DeprecationWarning, match="get_available_departments"):
        regions = sync_client.get_available_regions()
    assert regions == ["Zielona Góra", "Poznań"]


def test_get_outages_for_address_accepts_deprecated_region_kwarg(sync_client: EneaOutagesClient, httpx_mock: HTTPXMock):
    httpx_mock.add_response(
        url=f"{EneaOutagesClient.BASE_URL}?page={OutageType.UNPLANNED.value}&oddzial=Szczecin",
        text=f"<html><body>{SAMPLE_UNPLANNED_BLOCK}</body></html>",
    )
    with pytest.warns(DeprecationWarning, match="department"):
        outages = sync_client.get_outages_for_address("unplanned", region="Szczecin")
    assert len(outages) == 1


def test_session_cookies_do_not_leak_between_requests(sync_client: EneaOutagesClient, httpx_mock: HTTPXMock):
    # The site stores the selected area in the session; a later search must not inherit it.
    httpx_mock.add_response(
        headers={"Set-Cookie": "PHPSESSID=abc; Path=/"},
        text=f"<html><body>{SAMPLE_UNPLANNED_BLOCK}</body></html>",
    )
    httpx_mock.add_response(text=f"<html><body>{SAMPLE_UNPLANNED_BLOCK}</body></html>")

    sync_client.get_outages_for_department("Poznań", area="8")
    sync_client.get_outages_for_department("Poznań", city="Poznań")

    second_request = httpx_mock.get_requests()[1]
    assert "cookie" not in second_request.headers


def test_planned_city_search_posts_to_planned_form(sync_client: EneaOutagesClient, httpx_mock: HTTPXMock):
    httpx_mock.add_response(
        method="POST",
        url="https://wylaczenia.operator.enea.pl/",
        match_content=b"page=unpl&oddzial=Pozna%C5%84&unpl_city=Pozna%C5%84",
        text=f"<html><body>{SAMPLE_PLANNED_BLOCK}</body></html>",
    )
    outages = sync_client.get_outages_for_department("Poznań", OutageType.PLANNED, city="Poznań")
    assert len(outages) == 1


# --- Multi-day Outages (issue #12) ---


def parse_block(client: EneaOutagesClient, html: str) -> Outage:
    return client._parse_outage_block(BeautifulSoup(html, "html.parser").find("div"))


def test_parse_multi_day_date_format(sync_client: EneaOutagesClient):
    start_time, end_time = sync_client._parse_date_formats("20 października 2026 r. w godz. 08:30 - 2026-10-23 17:00")
    assert start_time == datetime(2026, 10, 20, 8, 30)
    assert end_time == datetime(2026, 10, 23, 17, 0)


def test_get_outages_includes_multi_day_outage(sync_client: EneaOutagesClient, httpx_mock: HTTPXMock):
    httpx_mock.add_response(text=f"<html><body>{SAMPLE_MULTI_DAY_BLOCK}{SAMPLE_PLANNED_BLOCK}</body></html>")
    outages = sync_client.get_outages_for_department("Poznań", OutageType.PLANNED)
    assert [o.region for o in outages] == ["Test Multi-day Area", "Test Planned Area"]
    assert outages[0].start_time == datetime(2026, 10, 20, 8, 30)
    assert outages[0].end_time == datetime(2026, 10, 23, 17, 0)
    assert sync_client.last_skipped_count == 0


@pytest.mark.parametrize(
    "visible_text",
    [
        "od 20.10.2026 08:30 do 23.10.2026 17:00",  # unknown wording
        "20 pazdziernika 2026 r. w godz. 08:30 - 2026-10-23 17:00",  # unknown month name
        "20 października 2026 r. w godz. 08:30 - 2026-13-99 17:00",  # impossible date
        "",
    ],
)
def test_unreadable_date_text_falls_back_to_iso_comment(sync_client: EneaOutagesClient, visible_text: str):
    html = SAMPLE_MULTI_DAY_BLOCK.replace("20 października 2026 r. w godz. 08:30 - 2026-10-23 17:00", visible_text)
    outage = parse_block(sync_client, html)
    assert outage.start_time == datetime(2026, 10, 20, 8, 30)
    assert outage.end_time == datetime(2026, 10, 23, 17, 0)


@pytest.mark.parametrize("comment", ["", "<!-- 2026-13-99 08:30 - 2026-10-23 17:00 -->", "<!-- unrelated -->"])
def test_unreadable_date_text_and_comment_raise(sync_client: EneaOutagesClient, comment: str):
    html = SAMPLE_UNPARSEABLE_BLOCK.replace("not a date at all", f"not a date at all {comment}")
    with pytest.raises(ValueError, match="Could not parse date information: not a date at all"):
        parse_block(sync_client, html)


# --- Cancelled and Resolved Outages (issue #13) ---


def test_cancelled_outage_is_returned_and_flagged(sync_client: EneaOutagesClient, httpx_mock: HTTPXMock):
    httpx_mock.add_response(text=f"<html><body>{SAMPLE_CANCELLED_BLOCK}{SAMPLE_PLANNED_BLOCK}</body></html>")
    cancelled, active = sync_client.get_outages_for_department("Poznań", OutageType.PLANNED)
    assert cancelled == Outage(
        region="Test Cancelled Area",
        description="Cancelled outage description.",
        start_time=datetime(2026, 10, 15, 8, 0),
        end_time=datetime(2026, 10, 15, 12, 0),
        cancelled=True,
    )
    assert (active.cancelled, active.resolved) == (False, False)


@pytest.mark.parametrize(
    "html",
    [
        SAMPLE_RESOLVED_BLOCK,
        SAMPLE_UNPLANNED_BLOCK.replace("14:30", "14:30 <span>Awaria\n usunięta</span>"),
        SAMPLE_UNPLANNED_BLOCK.replace("description.", "description. <span>AWARIA USUNIĘTA</span>"),
    ],
)
def test_resolved_outage_is_flagged(sync_client: EneaOutagesClient, html: str):
    outage = parse_block(sync_client, html)
    assert outage.resolved is True
    assert outage.cancelled is False
    assert outage.end_time is not None


@pytest.mark.parametrize(
    "html",
    [
        SAMPLE_PLANNED_BLOCK.replace("description.", "description. W razie deszczu wyłączenie odwołane."),
        SAMPLE_PLANNED_BLOCK.replace("</h4>", " wyłączenie odwołane</h4>"),
        SAMPLE_UNPLANNED_BLOCK.replace("description.", "description, do chwili gdy awaria usunięta."),
    ],
)
def test_marker_phrase_in_free_text_does_not_set_flags(sync_client: EneaOutagesClient, html: str):
    assert html not in (SAMPLE_PLANNED_BLOCK, SAMPLE_UNPLANNED_BLOCK)
    outage = parse_block(sync_client, html)
    assert (outage.cancelled, outage.resolved) == (False, False)


def test_outage_flags_default_to_false():
    outage = Outage("Area", "Description", None, None)
    assert outage.cancelled is False
    assert outage.resolved is False


# --- Skipped Blocks (issue #12) ---


def test_last_skipped_count_covers_only_last_call(sync_client: EneaOutagesClient, httpx_mock: HTTPXMock):
    assert sync_client.last_skipped_count == 0
    broken_page = f"<html><body>{SAMPLE_UNPARSEABLE_BLOCK * 2}{SAMPLE_PLANNED_BLOCK}</body></html>"

    httpx_mock.add_response(text=broken_page)
    assert len(sync_client.get_outages_for_department("Poznań", OutageType.PLANNED)) == 1
    assert sync_client.last_skipped_count == 2

    httpx_mock.add_response(text=f"<html><body>{SAMPLE_PLANNED_BLOCK}</body></html>")
    sync_client.get_outages_for_department("Poznań", OutageType.PLANNED)
    assert sync_client.last_skipped_count == 0

    httpx_mock.add_response(text=broken_page)
    assert sync_client.get_outages_for_address("no such street", "Poznań", OutageType.PLANNED) == []
    assert sync_client.last_skipped_count == 2

    httpx_mock.add_response(status_code=500)
    with pytest.raises(httpx.HTTPStatusError):
        sync_client.get_outages_for_department("Poznań", OutageType.PLANNED)
    assert sync_client.last_skipped_count == 0
