-- ANKA Türkiye: query and analytics indexes
-- Apply after 001_initial_postgis.sql.
CREATE INDEX IF NOT EXISTS observations_earthquake_province_time_idx
    ON observations ((lower(value ->> 'province')), observed_at DESC)
    WHERE measurement_type = 'earthquake';

CREATE INDEX IF NOT EXISTS observations_earthquake_magnitude_idx
    ON observations (((value ->> 'magnitude')::double precision), observed_at DESC)
    WHERE measurement_type = 'earthquake'
      AND value ->> 'magnitude' ~ '^-?[0-9]+([.][0-9]+)?$';

COMMENT ON INDEX observations_earthquake_province_time_idx IS
    'Supports province and date filters for earthquake observations.';
COMMENT ON INDEX observations_earthquake_magnitude_idx IS
    'Supports numeric magnitude filtering for valid earthquake values.';
