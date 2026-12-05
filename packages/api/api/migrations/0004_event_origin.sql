-- Jobs stored the event as a day of the month and an HHMM clock. They now
-- store the full UTC instant. The month is the latest one, up to the job's
-- creation, in which that day exists; a day or clock that is not real falls
-- back to the creation time. The web resolved stored sources the same way.
WITH legacy AS (
  SELECT
    id,
    created_at,
    input_params->>'hhmm' AS hhmm,
    input_params->>'dia' AS dia
  FROM compute.jobs
  WHERE input_params ? 'hhmm'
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
UPDATE compute.jobs j
SET input_params = (j.input_params - 'hhmm' - 'dia')
  || jsonb_build_object(
    'origin', to_char(o.origin AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"')
  )
FROM origins o
WHERE j.id = o.id;

-- Arrivals were "HH:MM DDMon" in the service's clock month. Only the clock and
-- whether the day number moved from the event's day were reliable, so each
-- becomes the instant at that clock on the event's day or the day after.
UPDATE compute.jobs j
SET travel_times = jsonb_build_object(
  'distances', j.travel_times->'distances',
  'arrival_times', coalesce((
    SELECT jsonb_object_agg(
      a.port,
      to_char(
        (date_trunc('day', e.origin AT TIME ZONE 'UTC')
          + make_interval(
            days => CASE
              WHEN substr(a.text, 7) ~ ('^0?' || extract(day FROM e.origin AT TIME ZONE 'UTC') || '\D')
              THEN 0 ELSE 1 END,
            hours => substr(a.text, 1, 2)::int,
            mins => substr(a.text, 4, 2)::int
          )),
        'YYYY-MM-DD"T"HH24:MI:SS"Z"'
      )
    )
    FROM jsonb_each_text(j.travel_times->'arrival_times') AS a(port, text)
    WHERE a.text ~ '^\d{2}:\d{2} \d{1,2}'
  ), '{}'::jsonb)
)
FROM (SELECT id, (input_params->>'origin')::timestamptz AS origin FROM compute.jobs) e
WHERE j.id = e.id AND j.travel_times ? 'epicenter_info';
