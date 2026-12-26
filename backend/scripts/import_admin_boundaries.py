"""Safe GeoJSON -> PostGIS (SRID 4326) administrative boundary importer.

Supports:
- Stable external source identifiers (``source_record_id``) so duplicate district
  names across states (e.g., Aurangabad in Maharashtra vs Bihar, Bilaspur in
  Chhattisgarh vs Himachal Pradesh) NEVER collide or silently merge.
- Automatic parent-state spatial linking (``--resolve-parent-state``) via PostGIS
  ``ST_Intersects(state.boundary_geometry, ST_PointOnSurface(district.geom))``.
- Non-destructive upsert preserving existing user-referenced ``locations`` rows.
- Geometry repair & validation via ``ST_MakeValid``, ``ST_Multi``, SRID 4326.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_engine
from app.models.constants import LOCATION_TYPES
from app.models.location import Location
from app.services.classification_service import normalize_keyword


def import_geojson_boundaries(
    *,
    geojson_path: Path,
    location_type: str,
    name_prop: str,
    data_source: str,
    id_prop: str | None = None,
    source_prefix: str = "",
    resolve_parent_state: bool = False,
    dry_run: bool = False,
) -> dict[str, int]:
    if location_type not in LOCATION_TYPES:
        raise ValueError(
            f"Unsupported location_type '{location_type}'. Allowed: {LOCATION_TYPES}"
        )

    raw = json.loads(geojson_path.read_text(encoding="utf-8"))
    features: list[dict[str, Any]] = raw.get("features") or []
    if not isinstance(features, list) or not features:
        raise ValueError(
            "Input GeoJSON must be a FeatureCollection with at least one feature."
        )

    settings = get_settings()
    engine = get_engine(settings)
    if engine is None:
        raise RuntimeError("DATABASE_URL is not configured.")

    stats = {
        "processed": 0,
        "inserted": 0,
        "updated": 0,
        "parent_linked": 0,
        "parent_unmatched": 0,
        "skipped_invalid": 0,
    }
    with Session(engine) as db:
        for feature in features:
            props = feature.get("properties") or {}
            geom = feature.get("geometry")
            raw_name = props.get(name_prop)
            if not raw_name or not isinstance(geom, dict):
                stats["skipped_invalid"] += 1
                continue
            if geom.get("type") not in ("Polygon", "MultiPolygon"):
                stats["skipped_invalid"] += 1
                continue

            name = " ".join(str(raw_name).strip().split())
            norm = normalize_keyword(name)
            source_id: str | None = None
            if id_prop and props.get(id_prop) is not None:
                raw_id = str(props[id_prop]).strip()
                if raw_id:
                    source_id = f"{source_prefix}{raw_id}"[:160]

            geom_json = json.dumps(geom, separators=(",", ":"))

            validated = db.execute(
                text(
                    "WITH g AS ("
                    "  SELECT ST_Multi(ST_CollectionExtract("
                    "    ST_MakeValid(ST_SetSRID(ST_GeomFromGeoJSON(:geojson), 4326)), 3"
                    "  )) AS geom"
                    ") "
                    "SELECT ST_IsValid(geom), ST_IsEmpty(geom), "
                    "       ST_Y(ST_PointOnSurface(geom)), ST_X(ST_PointOnSurface(geom)), "
                    "       ST_AsText(geom) "
                    "FROM g"
                ),
                {"geojson": geom_json},
            ).first()
            if not validated or not validated[0] or validated[1]:
                stats["skipped_invalid"] += 1
                continue

            lat, lon, wkt_geom = float(validated[2]), float(validated[3]), str(validated[4])
            stats["processed"] += 1

            # Resolve parent state polygon via true spatial containment (never guessed)
            parent_id: UUID | None = None
            if resolve_parent_state and location_type == "district":
                parent_row = db.execute(
                    text(
                        "SELECT id FROM locations "
                        "WHERE location_type = 'state' "
                        "  AND boundary_geometry IS NOT NULL "
                        "  AND ST_Intersects(boundary_geometry, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)) "
                        "LIMIT 1"
                    ),
                    {"lon": lon, "lat": lat},
                ).first()
                if parent_row is not None:
                    parent_id = parent_row[0]
                    stats["parent_linked"] += 1
                else:
                    stats["parent_unmatched"] += 1

            # Lookup order:
            # 1) Exact stable external source_record_id (preferred — never merges cross-state dupes)
            # 2) Exact (normalized_name, location_type, parent_location_id)
            # 3) Legacy unparented row with same (normalized_name, location_type) ONLY if
            #    source_record_id is NULL (adopts existing user-referenced rows like Jaipur safely).
            existing: Location | None = None
            if source_id is not None:
                existing = db.scalar(
                    select(Location).where(Location.source_record_id == source_id)
                )
            if existing is None and parent_id is not None:
                existing = db.scalar(
                    select(Location).where(
                        Location.normalized_name == norm,
                        Location.location_type == location_type,
                        Location.parent_location_id == parent_id,
                    )
                )
            if existing is None and parent_id is None:
                existing = db.scalar(
                    select(Location).where(
                        Location.normalized_name == norm,
                        Location.location_type == location_type,
                        Location.parent_location_id.is_(None),
                    )
                )
            if existing is None and parent_id is not None:
                legacy_match = db.scalar(
                    select(Location).where(
                        Location.normalized_name == norm,
                        Location.location_type == location_type,
                        Location.parent_location_id.is_(None),
                        Location.source_record_id.is_(None),
                    )
                )
                if legacy_match is not None:
                    # Adopt legacy unparented row ONLY if its stored point sits in this parent state
                    if legacy_match.latitude is not None and legacy_match.longitude is not None:
                        in_same_state = db.execute(
                            text(
                                "SELECT ST_Intersects(boundary_geometry, "
                                "  ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)) "
                                "FROM locations WHERE id = :pid"
                            ),
                            {
                                "lon": legacy_match.longitude,
                                "lat": legacy_match.latitude,
                                "pid": parent_id,
                            },
                        ).scalar_one_or_none()
                        if in_same_state:
                            existing = legacy_match

            if existing is not None:
                if not dry_run:
                    existing.name = name
                    existing.latitude = lat
                    existing.longitude = lon
                    existing.data_source = data_source[:100]
                    if source_id is not None:
                        existing.source_record_id = source_id
                    if parent_id is not None:
                        existing.parent_location_id = parent_id
                    db.execute(
                        text(
                            "UPDATE locations "
                            "SET boundary_geometry = ST_GeomFromText(:wkt, 4326) "
                            "WHERE id = :id"
                        ),
                        {"wkt": wkt_geom, "id": existing.id},
                    )
                stats["updated"] += 1
            else:
                if not dry_run:
                    loc = Location(
                        name=name,
                        normalized_name=norm,
                        location_type=location_type,
                        parent_location_id=parent_id,
                        latitude=lat,
                        longitude=lon,
                        data_source=data_source[:100],
                        source_record_id=source_id,
                    )
                    db.add(loc)
                    db.flush()
                    db.execute(
                        text(
                            "UPDATE locations "
                            "SET boundary_geometry = ST_GeomFromText(:wkt, 4326) "
                            "WHERE id = :id"
                        ),
                        {"wkt": wkt_geom, "id": loc.id},
                    )
                stats["inserted"] += 1

        if dry_run:
            db.rollback()
        else:
            db.commit()
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Import validated GeoJSON boundaries into PostGIS."
    )
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--level", required=True, choices=list(LOCATION_TYPES))
    parser.add_argument("--name-prop", required=True)
    parser.add_argument("--data-source", required=True)
    parser.add_argument("--id-prop", default=None)
    parser.add_argument("--source-prefix", default="")
    parser.add_argument("--resolve-parent-state", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    result = import_geojson_boundaries(
        geojson_path=args.input,
        location_type=args.level,
        name_prop=args.name_prop,
        data_source=args.data_source,
        id_prop=args.id_prop,
        source_prefix=args.source_prefix,
        resolve_parent_state=args.resolve_parent_state,
        dry_run=args.dry_run,
    )
    print(json.dumps({"dry_run": args.dry_run, **result}, indent=2))


if __name__ == "__main__":
    main()
