-- #231 real corpus: OSM layers loaded by ogr2ogr into osm_raw (EPSG:4326) become the three
-- published tables in EPSG:3857. Text-only properties keep numeric spelling out of the oracles.
-- ids are dense (1..N by OSM id): GeoServer drops MVT ids above 2^31, so OSM ids would make
-- its tiles unverifiable. osm.<layer>_source keeps the OSM id of every row, unpublished.
-- The compose container has 64 MiB of /dev/shm: parallel VACUUM would run out of it.
SET max_parallel_maintenance_workers = 0;
DROP SCHEMA IF EXISTS osm CASCADE;
CREATE SCHEMA osm;

CREATE TABLE osm.points_source AS
SELECT row_number() OVER (ORDER BY osm_id::bigint) AS id, osm_id::bigint AS osm_id, name,
       coalesce(place, highway, man_made, barrier) AS kind, geom
FROM osm_raw.points;

CREATE TABLE osm.lines_source AS
SELECT row_number() OVER (ORDER BY osm_id::bigint) AS id, osm_id::bigint AS osm_id, name,
       coalesce(highway, waterway, railway, aerialway, barrier, man_made) AS kind, geom
FROM osm_raw.lines;

-- Closed ways first by way id, then relations by relation id (osm_type tells them apart).
CREATE TABLE osm.polygons_source AS
SELECT row_number() OVER (ORDER BY osm_way_id IS NULL, coalesce(osm_way_id, osm_id)::bigint) AS id,
       coalesce(osm_way_id, osm_id)::bigint AS osm_id,
       CASE WHEN osm_way_id IS NULL THEN 'relation' ELSE 'way' END AS osm_type, name,
       CASE WHEN building IS NOT NULL THEN 'building'
            ELSE coalesce(landuse, "natural", leisure, amenity, boundary) END AS kind, geom
FROM osm_raw.multipolygons;

CREATE TABLE osm.points AS
SELECT id, name, kind, ST_Transform(geom, 3857)::geometry(Point, 3857) AS geom
FROM osm.points_source ORDER BY id;
CREATE TABLE osm.lines AS
SELECT id, name, kind, ST_Transform(geom, 3857)::geometry(LineString, 3857) AS geom
FROM osm.lines_source ORDER BY id;
CREATE TABLE osm.polygons AS
SELECT id, name, kind, ST_Transform(geom, 3857)::geometry(MultiPolygon, 3857) AS geom
FROM osm.polygons_source ORDER BY id;

ALTER TABLE osm.points_source DROP COLUMN name, DROP COLUMN kind, DROP COLUMN geom;
ALTER TABLE osm.lines_source DROP COLUMN name, DROP COLUMN kind, DROP COLUMN geom;
ALTER TABLE osm.polygons_source DROP COLUMN name, DROP COLUMN kind, DROP COLUMN geom;
ALTER TABLE osm.points ADD PRIMARY KEY (id);
ALTER TABLE osm.lines ADD PRIMARY KEY (id);
ALTER TABLE osm.polygons ADD PRIMARY KEY (id);
CREATE INDEX ON osm.points USING GIST (geom);
CREATE INDEX ON osm.lines USING GIST (geom);
CREATE INDEX ON osm.polygons USING GIST (geom);
DROP SCHEMA osm_raw CASCADE;
VACUUM ANALYZE osm.points;
VACUUM ANALYZE osm.lines;
VACUUM ANALYZE osm.polygons;
