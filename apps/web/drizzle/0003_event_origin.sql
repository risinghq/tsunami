-- A simulation stored the event as a day of the month and an HHMM clock. It
-- now stores the full UTC instant. The month is the latest one, up to the
-- simulation's creation, in which that day exists; a day or clock that is not
-- real falls back to the creation time. The compute service's jobs migrate the
-- same way.
WITH legacy AS (
  SELECT
    id,
    created_at,
    params->>'hhmm' AS hhmm,
    params->>'dia' AS dia
  FROM simulation
  WHERE params ? 'hhmm'
),
valid AS (
  SELECT
    id,
    created_at,
    dia::int AS day,
    substr(hhmm, 1, 2)::int AS hour,
    substr(hhmm, 3, 2)::int AS minute
  FROM legacy
  WHERE hhmm ~ '^\d{4}$'
    AND dia ~ '^\d{1,2}$'
    AND dia::int BETWEEN 1 AND 31
    AND substr(hhmm, 1, 2)::int <= 23
    AND substr(hhmm, 3, 2)::int <= 59
),
candidates AS (
  SELECT
    v.id,
    v.created_at,
    v.day,
    (date_trunc('month', v.created_at AT TIME ZONE 'UTC') - make_interval(months => back)
      + make_interval(days => v.day - 1, hours => v.hour, mins => v.minute)
    ) AT TIME ZONE 'UTC' AS origin
  FROM valid v, generate_series(0, 11) AS back
),
chosen AS (
  SELECT DISTINCT ON (id) id, origin
  FROM candidates
  WHERE extract(day FROM origin AT TIME ZONE 'UTC') = day AND origin <= created_at
  ORDER BY id, origin DESC
),
origins AS (
  SELECT l.id, coalesce(c.origin, l.created_at) AS origin
  FROM legacy l
  LEFT JOIN chosen c USING (id)
)
UPDATE simulation s
SET params = (s.params - 'hhmm' - 'dia')
  || jsonb_build_object(
    'origin', to_char(o.origin AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"')
  )
FROM origins o
WHERE s.id = o.id;
