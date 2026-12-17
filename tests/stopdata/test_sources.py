import gzip
import io
import zipfile
from pathlib import Path

import httpx
import pytest
import respx

from routeplanner.stopdata import sources


def gnis_zip() -> bytes:
    text = (
        "feature_id|feature_name|feature_class|state_name\n"
        "1|Lost Hills|Populated Place|California\n"
        "2|Some Creek|Stream|California\n"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("readme.txt", "x")
        zf.writestr("DomesticNames_National.txt", text)
    return buf.getvalue()


@respx.mock
def test_download_all_fetches_each_source_once(tmp_path: Path) -> None:
    for source in (sources.PLACES, sources.COUSUBS, sources.STATE_CENTRES, sources.US_OUTLINE):
        respx.get(source.url).mock(return_value=httpx.Response(200, content=b"file"))
    respx.get(sources.GNIS.url).mock(return_value=httpx.Response(200, content=gnis_zip()))
    overpass = respx.post(sources.OVERPASS_URL).mock(
        return_value=httpx.Response(200, content=b'{"elements": []}')
    )

    sources.download_all(tmp_path, "test-agent")

    assert (tmp_path / sources.PLACES.filename).read_bytes() == b"file"
    with gzip.open(tmp_path / sources.GNIS.filename, "rt") as fh:
        assert fh.read().splitlines()[1:] == ["1|Lost Hills|Populated Place|California"]
    with gzip.open(tmp_path / sources.JUNCTIONS.filename, "rb") as fh:
        assert fh.read() == b'{"elements": []}'
    assert overpass.calls.last.request.headers["User-Agent"] == "test-agent"

    sources.download_all(tmp_path, "test-agent")  # second run: files exist, no new calls
    assert overpass.call_count == 1


@respx.mock
def test_download_errors_are_raised(tmp_path: Path) -> None:
    respx.get(sources.PLACES.url).mock(return_value=httpx.Response(404))
    with pytest.raises(httpx.HTTPStatusError):
        sources.download_all(tmp_path, "test-agent")
