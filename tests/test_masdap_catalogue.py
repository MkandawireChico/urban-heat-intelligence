from __future__ import annotations

from pathlib import Path

import pytest

from heatadapt import masdap_catalogue


def test_masdap_discovery_follows_pages_and_preserves_candidate_status(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    calls: list[str] = []

    def fake_request(url: str, timeout: float) -> dict[str, object]:
        calls.append(url)
        if len(calls) == 1:
            return {
                "count": 2,
                "results": [
                    {
                        "uuid": "layer-1",
                        "title": "Blantyre land cover",
                        "abstract": "Land cover classification",
                        "category": {"name": "Land cover"},
                        "keywords": ["Blantyre", "land cover"],
                        "license": {"name": "Open Data"},
                        "links": [{"name": "WMS", "url": "https://www.masdap.mw/geoserver/wms"}],
                    }
                ],
                "links": {"next": "https://www.masdap.mw/api/datasets/?page=2"},
            }
        return {
            "count": 2,
            "results": [
                {
                    "id": 2,
                    "name": "Blantyre roads",
                    "owner": {"username": "catalogue-admin"},
                    "date_updated": "2025-01-01",
                }
            ],
            "links": {"next": None},
        }

    monkeypatch.setattr(masdap_catalogue, "_request_page", fake_request)
    output = tmp_path / "catalogue.json"
    result = masdap_catalogue.discover_masdap_datasets(
        query="Blantyre",
        output=output,
    )

    assert len(calls) == 2
    assert "q=Blantyre" in calls[0]
    assert result["source"]["results_returned"] == 2
    assert result["source"]["pagination_truncated"] is False
    assert result["datasets"][0]["metadata_status"] == (
        "catalogue_record_only_not_independently_verified"
    )
    assert result["datasets"][1]["owner"] == "catalogue-admin"
    assert output.is_file()


def test_masdap_discovery_rejects_pagination_outside_masdap(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(
        masdap_catalogue,
        "_request_page",
        lambda url, timeout: {
            "results": [],
            "links": {"next": "https://example.org/steal"},
        },
    )
    with pytest.raises(ValueError, match="HTTPS MASDAP host"):
        masdap_catalogue.discover_masdap_datasets(output=tmp_path / "catalogue.json")


def test_masdap_discovery_protects_existing_output(tmp_path: Path) -> None:
    output = tmp_path / "catalogue.json"
    output.write_text("keep", encoding="utf-8")
    with pytest.raises(FileExistsError):
        masdap_catalogue.discover_masdap_datasets(output=output)
    assert output.read_text(encoding="utf-8") == "keep"


def test_masdap_normalises_geonode_object_links() -> None:
    record = masdap_catalogue._normalise_record(
        {
            "uuid": "geonode-layer",
            "title": "Blantyre elevation",
            "links": {
                "alternate": {
                    "href": "https://www.masdap.mw/api/datasets/1",
                    "type": "application/json",
                },
                "download": {"url": "https://www.masdap.mw/download/1", "link_type": "download"},
                "wms": "https://www.masdap.mw/geoserver/wms",
                "unsafe": {"href": "http://example.org/not-secure"},
            },
        },
        0,
    )
    assert [item["name"] for item in record["resource_links"]] == [
        "alternate",
        "download",
        "wms",
    ]
    assert record["resource_links"][2]["url"].startswith("https://")
