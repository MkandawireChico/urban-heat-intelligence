"""STAC scene discovery with explicit spatial and temporal constraints."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
import re
from typing import Any

from pystac_client import Client

DEFAULT_STAC_ENDPOINT = "https://planetarycomputer.microsoft.com/api/stac/v1"


def infer_landsat_processing_level(item_id: str) -> str | None:
    """Read the L2SP/L2SR token from a USGS Landsat product identifier.

    This fallback is used only when the STAC item omits its processing-level
    property. The product identifier is a metadata clue; downloaded MTL
    metadata remains the authoritative local verification step.
    """
    match = re.search(r"_(L2SP|L2SR)_", item_id)
    return match.group(1) if match else None


@dataclass(frozen=True, slots=True)
class SceneRecord:
    """Compact, auditable metadata for one discovered STAC scene."""

    item_id: str
    collection_id: str | None
    acquired_at: str | None
    cloud_cover_percent: float | None
    platform: str | None
    instruments: tuple[str, ...]
    assets: dict[str, str]
    geometry: dict[str, Any] | None
    processing_level: str | None = None
    epsg: int | None = None
    ground_sample_distance_meters: float | None = None
    bbox: tuple[float, ...] | None = None
    asset_metadata: dict[str, dict[str, Any]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable representation."""
        return asdict(self)


def search_stac_scenes(
    *,
    collection_ids: Sequence[str],
    intersects: Mapping[str, Any],
    datetime_range: str,
    max_cloud_cover: float | None = 30.0,
    limit: int = 100,
    endpoint: str = DEFAULT_STAC_ENDPOINT,
) -> list[SceneRecord]:
    """Search a STAC API and return scene metadata without downloading assets.

    The intersects argument must be a GeoJSON geometry in WGS84
    longitude/latitude. The STAC client follows pagination up to limit items.
    Cloud-cover filtering uses the common eo:cloud_cover property.
    """
    if not collection_ids or any(not value.strip() for value in collection_ids):
        raise ValueError("At least one non-empty STAC collection ID is required")
    if not datetime_range.strip():
        raise ValueError("datetime_range must not be empty")
    if limit < 1 or limit > 1000:
        raise ValueError("limit must be between 1 and 1000")
    if max_cloud_cover is not None and not 0 <= max_cloud_cover <= 100:
        raise ValueError("max_cloud_cover must be between 0 and 100")
    if intersects.get("type") not in {"Polygon", "MultiPolygon"}:
        raise ValueError("intersects must be a GeoJSON Polygon or MultiPolygon")
    if not isinstance(intersects.get("coordinates"), list):
        raise ValueError("intersects must contain GeoJSON coordinates")

    query: dict[str, dict[str, float]] | None = None
    if max_cloud_cover is not None:
        query = {"eo:cloud_cover": {"lte": max_cloud_cover}}

    catalog = Client.open(endpoint)
    search = catalog.search(
        collections=list(collection_ids),
        intersects=dict(intersects),
        datetime=datetime_range,
        query=query,
        max_items=limit,
    )

    records: list[SceneRecord] = []
    for item in search.items_as_dicts():
        properties = item.get("properties") or {}
        assets = item.get("assets") or {}
        asset_hrefs = {
            key: value["href"]
            for key, value in assets.items()
            if isinstance(value, dict)
            and isinstance(value.get("href"), str)
            and value["href"].startswith("https://")
        }
        asset_metadata = {
            key: {
                field: value[field]
                for field in ("type", "title", "roles", "eo:bands", "raster:bands")
                if field in value
            }
            for key, value in assets.items()
            if isinstance(value, dict) and key in asset_hrefs
        }
        epsg_value = properties.get("proj:epsg")
        gsd_value = properties.get("gsd")
        cloud_cover = properties.get("eo:cloud_cover")
        records.append(
            SceneRecord(
                item_id=str(item.get("id", "")),
                collection_id=item.get("collection"),
                acquired_at=properties.get("datetime") or properties.get("start_datetime"),
                cloud_cover_percent=(
                    float(cloud_cover) if cloud_cover is not None else None
                ),
                platform=properties.get("platform"),
                instruments=tuple(properties.get("instruments") or ()),
                processing_level=(
                    properties.get("landsat:processing_level")
                    or properties.get("processing:level")
                    or infer_landsat_processing_level(str(item.get("id", "")))
                ),
                epsg=int(epsg_value) if epsg_value is not None else None,
                ground_sample_distance_meters=(
                    float(gsd_value) if gsd_value is not None else None
                ),
                bbox=tuple(item["bbox"]) if isinstance(item.get("bbox"), list) else None,
                assets=asset_hrefs,
                asset_metadata=asset_metadata,
                geometry=item.get("geometry"),
            )
        )
    return records


@dataclass(frozen=True, slots=True)
class SceneSelection:
    """Auditable outcome of deterministic scene filtering."""

    selected: tuple[SceneRecord, ...]
    rejected: tuple[dict[str, str], ...]
    criteria: dict[str, Any]


def select_comparable_scenes(
    scenes: Sequence[SceneRecord],
    *,
    start_date: str,
    end_date: str,
    max_cloud_cover: float,
    allowed_platforms: Sequence[str],
    required_processing_level: str,
    target_months: Sequence[int] | None = None,
    minimum_scenes: int = 2,
) -> SceneSelection:
    """Filter candidate scenes using explicit temporal and comparability rules.

    Date bounds are inclusive UTC calendar dates. Scenes without acquisition
    timestamps, cloud metadata, platform or processing level are rejected.
    The function does not infer missing metadata or claim atmospheric/
    radiometric harmonisation between scenes.
    """
    try:
        start = datetime.fromisoformat(start_date).date()
        end = datetime.fromisoformat(end_date).date()
    except ValueError as exc:
        raise ValueError("start_date and end_date must be ISO calendar dates") from exc
    if end < start:
        raise ValueError("end_date must not precede start_date")
    if not 0 <= max_cloud_cover <= 100:
        raise ValueError("max_cloud_cover must be between 0 and 100")
    if not allowed_platforms or any(not value.strip() for value in allowed_platforms):
        raise ValueError("At least one allowed platform is required")
    if not required_processing_level.strip():
        raise ValueError("required_processing_level must not be empty")
    if minimum_scenes < 0:
        raise ValueError("minimum_scenes must be non-negative")
    months = set(target_months) if target_months is not None else None
    if months is not None and (not months or any(month < 1 or month > 12 for month in months)):
        raise ValueError("target_months must contain calendar months from 1 to 12")

    selected: list[SceneRecord] = []
    rejected: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    for scene in scenes:
        reason: str | None = None
        if not scene.item_id or scene.item_id in seen_ids:
            reason = "missing_or_duplicate_scene_id"
        else:
            seen_ids.add(scene.item_id)
        acquired = None
        if reason is None and scene.acquired_at:
            try:
                acquired = datetime.fromisoformat(
                    scene.acquired_at.replace("Z", "+00:00")
                )
                if acquired.tzinfo is None:
                    acquired = acquired.replace(tzinfo=UTC)
                acquired = acquired.astimezone(UTC)
            except ValueError:
                reason = "invalid_acquisition_timestamp"
        elif reason is None:
            reason = "missing_acquisition_timestamp"

        if reason is None and acquired is None:
            reason = "missing_acquisition_timestamp"
        if reason is None and acquired is not None and not (start <= acquired.date() <= end):
            reason = "outside_date_window"
        if reason is None and acquired is not None and months is not None and acquired.month not in months:
            reason = "outside_target_months"
        cloud_cover = scene.cloud_cover_percent
        if reason is None and cloud_cover is None:
            reason = "missing_cloud_cover"
        if reason is None and cloud_cover is not None and not 0 <= cloud_cover <= max_cloud_cover:
            reason = "cloud_cover_above_limit"
        if reason is None and scene.platform not in allowed_platforms:
            reason = "platform_not_allowed"
        if reason is None and scene.processing_level != required_processing_level:
            reason = "processing_level_mismatch"

        if reason is None:
            selected.append(scene)
        else:
            rejected.append({"scene_id": scene.item_id or "unknown", "reason": reason})

    selected.sort(key=lambda scene: (scene.acquired_at or "", scene.item_id))
    if len(selected) < minimum_scenes:
        raise ValueError(
            f"Only {len(selected)} scenes satisfy the criteria; "
            f"at least {minimum_scenes} are required"
        )
    return SceneSelection(
        selected=tuple(selected),
        rejected=tuple(rejected),
        criteria={
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "max_cloud_cover_percent": max_cloud_cover,
            "allowed_platforms": sorted(set(allowed_platforms)),
            "required_processing_level": required_processing_level,
            "target_months": sorted(months) if months is not None else None,
            "minimum_scenes": minimum_scenes,
            "ordering": "acquisition_timestamp_ascending_then_scene_id",
            "timezone": "UTC",
        },
    )
