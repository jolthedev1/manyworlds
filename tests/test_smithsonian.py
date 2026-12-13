import pytest

from studio.sourcing.models import LicenseStatus, MediaKind
from studio.sourcing.sources.base import SourceUnavailable
from studio.sourcing.sources.smithsonian import SmithsonianSource

ROW = {"id": "ld1-1", "title": "U.S. Mail carton from United Airlines Flight 93",
       "content": {"descriptiveNonRepeating": {
           "record_link": "https://postalmuseum.si.edu/object/npm_2004.2022.1", "unit_code": "NPM",
           "data_source": "National Postal Museum",
           "online_media": {"media": [
               {"type": "Images", "idsId": "NPM-1", "usage": {"access": "CC0"}, "width": 5195, "height": 3606,
                "thumbnail": "https://ids.si.edu/ids/deliveryService?id=NPM-1",
                "resources": [{"label": "High-resolution JPEG", "width": 3000, "height": 2083,
                               "url": "https://ids.si.edu/ids/download?id=NPM-1.jpg"},
                              {"label": "Screen Image", "url": "https://ids.si.edu/ids/download?id=NPM-1_screen"}]}]}},
           "indexedStructured": {"date": ["2000s"]},
           "freetext": {"notes": [{"content": "Carton recovered from the crash site"}]}}}
NOT_CC0 = {"id": "ld1-2", "title": "x", "content": {"descriptiveNonRepeating": {"online_media": {"media": [
    {"type": "Images", "usage": {"access": "Usage conditions apply"}, "resources": []}]}}}}


class Http:
    def __init__(self):
        self.calls = []

    def get_json(self, url, params=None, headers=None):
        self.calls.append((url, params, headers))
        return {"response": {"rows": [NOT_CC0, ROW]}}


def test_smithsonian_returns_only_cc0_with_key_in_header_and_flags(monkeypatch):
    monkeypatch.delenv("SMITHSONIAN_API_KEY", raising=False)
    with pytest.raises(SourceUnavailable):
        SmithsonianSource()
    http = Http()
    cs = SmithsonianSource(api_key="placeholder").search(http, "United Airlines", MediaKind.photo, limit=4)
    url, params, headers = http.calls[0]
    assert headers == {"X-Api-Key": "placeholder"} and "placeholder" not in str(params)
    assert params["q"].startswith("(United AND Airlines)") and 'media_usage:"CC0"' in params["q"]
    assert len(cs) == 1 and cs[0].license_type.value == "cc0" and cs[0].license_status == LicenseStatus.confirmed
    assert cs[0].download_url.endswith("NPM-1.jpg") and cs[0].width == 3000 and "trademark" in cs[0].restrictions
    assert SmithsonianSource(api_key="p").search(http, "x", MediaKind.video) == []
