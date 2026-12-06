-- Pool before dividing. The baseline uses every valid positive-hours filing.
WITH pooled AS (
    SELECT naics, sector,
           COUNT(*) FILTER (WHERE flagged = 0) AS establishments,
           SUM(hours) FILTER (WHERE flagged = 0) AS hours_worked,
           SUM(days_away + restricted + other) FILTER (WHERE flagged = 0) AS cases,
           SUM(days_away + restricted) FILTER (WHERE flagged = 0) AS dart_cases,
           COUNT(*) AS raw_establishments, SUM(hours) AS raw_hours_worked,
           SUM(days_away + restricted + other) AS raw_cases,
           SUM(days_away + restricted) AS raw_dart_cases
    FROM submissions
    GROUP BY naics, sector
)
SELECT naics, sector, establishments, hours_worked, cases, dart_cases,
       200000.0 * cases / hours_worked AS tcr,
       200000.0 * dart_cases / hours_worked AS dart_rate,
       raw_establishments, raw_hours_worked, raw_cases, raw_dart_cases,
       200000.0 * raw_cases / raw_hours_worked AS raw_tcr,
       200000.0 * raw_dart_cases / raw_hours_worked AS raw_dart_rate
FROM pooled
ORDER BY dart_rate DESC, naics;
