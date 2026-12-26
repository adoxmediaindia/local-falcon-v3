"""PostGIS spatial query helpers for radius (ST_DWithin) and boundary targeting."""

from __future__ import annotations

import math
from uuid import UUID

from geoalchemy2 import Geography
from sqlalchemy import cast, func, select
from sqlalchemy.orm import Session

from app.db.base import DEFAULT_WGS84_SRID
from app.models.competitor import Competitor
from app.models.location import Location


def compute_circle_area_km2(radius_km: float) -> float:
    """Spherical cap approximation area in km² for radius reporting."""
    earth_radius_km = 6371.0088
    angular = radius_km / earth_radius_km
    return 2.0 * math.pi * (earth_radius_km**2) * (1.0 - math.cos(angular))


def apply_overlap_correction(raw_sum: int, overlap_ratio: float) -> int:
    """Apply conservative overlap deduplication when combining adjacent zones.

    ``overlap_ratio`` in [0.0, 0.9] reduces double-counted demand across overlapping
    search circles (0.0 = no overlap, 0.25 = 25% estimated overlap discount).
    """
    clamped = max(0.0, min(0.9, float(overlap_ratio)))
    return max(0, round(raw_sum * (1.0 - clamped)))


def find_competitors_within_radius(
    db: Session,
    *,
    search_id: UUID,
    latitude: float,
    longitude: float,
    radius_km: int,
) -> list[Competitor]:
    """Query stored competitors inside a true geodesic radius using PostGIS ST_DWithin."""
    center_geog = cast(
        func.ST_SetSRID(func.ST_MakePoint(longitude, latitude), DEFAULT_WGS84_SRID),
        Geography,
    )
    point_geog = cast(Competitor.location_point, Geography)
    radius_meters = float(radius_km) * 1000.0
    stmt = (
        select(Competitor)
        .where(
            Competitor.search_id == search_id,
            Competitor.location_point.is_not(None),
            func.ST_DWithin(point_geog, center_geog, radius_meters),
        )
        .order_by(func.ST_Distance(point_geog, center_geog).asc())
    )
    return list(db.scalars(stmt).all())


def find_competitors_within_boundary(
    db: Session,
    *,
    search_id: UUID,
    location_id: UUID,
) -> list[Competitor]:
    """Query competitors inside an administrative polygon boundary (never a circle)."""
    boundary_subq = (
        select(Location.boundary_geometry)
        .where(Location.id == location_id, Location.boundary_geometry.is_not(None))
        .scalar_subquery()
    )
    stmt = select(Competitor).where(
        Competitor.search_id == search_id,
        Competitor.location_point.is_not(None),
        func.ST_Intersects(Competitor.location_point, boundary_subq),
    )
    return list(db.scalars(stmt).all())
