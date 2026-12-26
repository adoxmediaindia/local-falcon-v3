# Administrative GIS Boundary Sources & Licensing Evaluation

LOCAL FALCON V3 **never** approximates states, districts, or countries as circular radius polygons. Administrative boundaries are stored in `locations.boundary_geometry` (`PostGIS`, `SRID 4326`, GiST-indexed) and queried with `ST_Intersects`.

## Evaluated Sources

| Level | Source | License | Accuracy & India Caveats | Update Cadence | Status |
|---|---|---|---|---|---|
| **India Country (Official)** | Survey of India (SOI) Online Maps Portal | Government of India Open/Registration terms | Official legal boundary of India; requires manual download & acceptance of terms | Periodic official releases | Pending manual SOI download |
| **Country (Global / Fallback)** | Natural Earth `10m Admin 0 Countries` | **Public Domain** | Uses *de facto* boundaries (NOT official Survey of India depiction for disputed borders) | Irregular (~annual) | Evaluated — do NOT use for official India-published maps without review |
| **States & UTs (India, 2021)** | DataMeet India `maps/States/Admin2.shp` (SOI-aligned Ladakh & J&K, merged DNH+DD) | **CC BY 4.0** (attribution required) | **36/36** post-2019 States & UTs, SRID 4326, `0` invalid geometries | Community-maintained (Oct 2021) | **IMPORTED & VERIFIED** (`datameet:states2021:*`) |
| **Districts (India, 2021)** | geoBoundaries `IND-ADM2-76128533` (Pathways Data Pvt. Ltd. / `lgdirectory.gov.in`) | **ODbL 1.0** (attribution required) | **735/735** post-2019 districts (`734` spatially linked to parent state; all 7 duplicate cross-state names preserved with unique `source_record_id`) | Periodic snapshot | **IMPORTED & VERIFIED** (`geoBoundaries:IND-ADM2:*`) |
| **Villages / Localities** | LGD / Census / OSM | Mixed / restricted | Complete, openly licensed, up-to-date polygon boundaries for all Indian villages and urban localities are **not freely available** in one reliable GeoJSON package | Varies by state | **Documented limitation** — use point/radius targeting or verified locality polygons only when supplied |

## Importing Validated GeoJSON Boundaries

```bash
cd backend
.\.venv\Scripts\python.exe scripts\import_admin_boundaries.py \
  --input data\india_districts.geojson \
  --level district \
  --name-prop DISTRICT \
  --data-source "DataMeet India (CC BY 4.0)" \
  --dry-run
```

Remove `--dry-run` only after reviewing the validation counts (`skipped_invalid == 0` preferred) and verifying attribution & licensing compliance.
