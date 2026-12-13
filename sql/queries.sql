-- queries.sql - the 12 analysis queries (MySQL 8).
-- Each query starts with a marker line:  -- name: q01_something
-- scripts/run_queries.py runs them and writes outputs/query_results/<name>.csv.
-- All queries read the view v_appointments_full.
--
-- WEEKDAY() is 0 = Monday; DATE_SUB(d, INTERVAL WEEKDAY(d) DAY) is that week's Monday;
-- DATEDIFF(a, b) gives the number of days between two dates; condition_name avoids the reserved word.
-- No percent signs here: the runner sends this text to MySQL unchanged.


-- name: q01_overall_kpis
SELECT COUNT(*)                                   AS total_appointments,
       COUNT(DISTINCT patient_id)                 AS unique_patients,
       SUM(no_show)                               AS no_shows,
       COUNT(*) - SUM(no_show)                    AS attended,
       ROUND(100.0 * AVG(no_show), 2)             AS no_show_rate_pct,
       MIN(appointment_date)                      AS first_appointment_day,
       MAX(appointment_date)                      AS last_appointment_day
FROM v_appointments_full;


-- name: q02_noshow_by_age_group
SELECT CASE
         WHEN age IS NULL  THEN 'Unknown'
         WHEN age <= 12    THEN '0-12'
         WHEN age <= 17    THEN '13-17'
         WHEN age <= 34    THEN '18-34'
         WHEN age <= 49    THEN '35-49'
         WHEN age <= 64    THEN '50-64'
         ELSE                   '65+'
       END                                        AS age_group,
       COUNT(*)                                   AS appointments,
       SUM(no_show)                               AS no_shows,
       ROUND(100.0 * AVG(no_show), 2)             AS no_show_rate_pct
FROM v_appointments_full
GROUP BY age_group
ORDER BY MIN(COALESCE(age, 999));


-- name: q03_noshow_by_neighbourhood
SELECT neighbourhood,
       COUNT(*)                                   AS appointments,
       SUM(no_show)                               AS no_shows,
       ROUND(100.0 * AVG(no_show), 2)             AS no_show_rate_pct
FROM v_appointments_full
GROUP BY neighbourhood
HAVING COUNT(*) >= 200
ORDER BY no_show_rate_pct DESC;


-- name: q04_noshow_by_weekday
-- WEEKDAY() already counts Monday as 0, so sorting by it puts Monday first.
SELECT ELT(wd + 1, 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday') AS appointment_weekday,
       COUNT(*)                                   AS appointments,
       SUM(no_show)                               AS no_shows,
       ROUND(100.0 * AVG(no_show), 2)             AS no_show_rate_pct
FROM (
    SELECT no_show, WEEKDAY(appointment_date) AS wd
    FROM v_appointments_full
) AS t
GROUP BY wd
ORDER BY wd;


-- name: q05_noshow_by_sms
SELECT CASE sms_received WHEN 1 THEN 'SMS received' ELSE 'No SMS' END AS sms_status,
       COUNT(*)                                   AS appointments,
       SUM(no_show)                               AS no_shows,
       ROUND(100.0 * AVG(no_show), 2)             AS no_show_rate_pct
FROM v_appointments_full
GROUP BY sms_received
ORDER BY sms_received;


-- name: q06_noshow_by_chronic_condition
SELECT 'Hypertension' AS condition_name, COUNT(*) AS appointments, SUM(no_show) AS no_shows,
       ROUND(100.0 * AVG(no_show), 2) AS no_show_rate_pct
FROM v_appointments_full WHERE hypertension = 1
UNION ALL
SELECT 'Diabetes', COUNT(*), SUM(no_show), ROUND(100.0 * AVG(no_show), 2)
FROM v_appointments_full WHERE diabetes = 1
UNION ALL
SELECT 'Alcoholism', COUNT(*), SUM(no_show), ROUND(100.0 * AVG(no_show), 2)
FROM v_appointments_full WHERE alcoholism = 1
UNION ALL
SELECT 'Handicap (any level)', COUNT(*), SUM(no_show), ROUND(100.0 * AVG(no_show), 2)
FROM v_appointments_full WHERE handicap_level > 0
UNION ALL
SELECT 'No condition recorded', COUNT(*), SUM(no_show), ROUND(100.0 * AVG(no_show), 2)
FROM v_appointments_full
WHERE hypertension = 0 AND diabetes = 0 AND alcoholism = 0 AND handicap_level = 0;


-- name: q07_weekly_trend
-- Monday of the week of each appointment: go back WEEKDAY(d) days (Monday = 0).
SELECT DATE_SUB(appointment_date, INTERVAL WEEKDAY(appointment_date) DAY) AS week_starting_monday,
       COUNT(*)                                   AS appointments,
       SUM(no_show)                               AS no_shows,
       ROUND(100.0 * AVG(no_show), 2)             AS no_show_rate_pct
FROM v_appointments_full
GROUP BY week_starting_monday
ORDER BY week_starting_monday;


-- name: q08_noshow_by_lead_time
SELECT CASE
         WHEN lead_days < 0   THEN 'Invalid (visit before booking)'
         WHEN lead_days = 0   THEN 'Same day'
         WHEN lead_days <= 3  THEN '1-3 days'
         WHEN lead_days <= 7  THEN '4-7 days'
         WHEN lead_days <= 14 THEN '8-14 days'
         WHEN lead_days <= 30 THEN '15-30 days'
         ELSE                      '31+ days'
       END                                        AS lead_time_bucket,
       COUNT(*)                                   AS appointments,
       SUM(no_show)                               AS no_shows,
       ROUND(100.0 * AVG(no_show), 2)             AS no_show_rate_pct
FROM (
    SELECT no_show,
           DATEDIFF(appointment_date, DATE(scheduled_at)) AS lead_days
    FROM v_appointments_full
) AS t
GROUP BY lead_time_bucket
ORDER BY MIN(lead_days);


-- name: q09_noshow_by_gender
SELECT gender,
       COUNT(*)                                   AS appointments,
       SUM(no_show)                               AS no_shows,
       ROUND(100.0 * AVG(no_show), 2)             AS no_show_rate_pct
FROM v_appointments_full
GROUP BY gender
ORDER BY gender;


-- name: q10_noshow_by_scholarship
SELECT CASE scholarship WHEN 1 THEN 'On scholarship' ELSE 'Not on scholarship' END AS scholarship_status,
       COUNT(*)                                   AS appointments,
       SUM(no_show)                               AS no_shows,
       ROUND(100.0 * AVG(no_show), 2)             AS no_show_rate_pct
FROM v_appointments_full
GROUP BY scholarship
ORDER BY scholarship;


-- name: q11_noshow_by_prior_history
-- Leak-free rule: only appointments on STRICTLY EARLIER days are counted.
SELECT CASE WHEN prev_no_shows = 0 THEN '0'
            WHEN prev_no_shows = 1 THEN '1'
            ELSE '2+' END                         AS previous_no_shows,
       COUNT(*)                                   AS appointments,
       SUM(no_show)                               AS no_shows,
       ROUND(100.0 * AVG(no_show), 2)             AS no_show_rate_pct
FROM (
    SELECT a.no_show,
           (SELECT COALESCE(SUM(b.no_show), 0)
            FROM appointments b
            WHERE b.patient_id = a.patient_id
              AND b.appointment_date < a.appointment_date) AS prev_no_shows
    FROM appointments a
) AS t
GROUP BY previous_no_shows
ORDER BY previous_no_shows;


-- name: q12_data_quality_checks
SELECT 'age is NULL (was -1 in raw file)'     AS check_name, COUNT(*) AS rows_affected
FROM appointments WHERE age IS NULL
UNION ALL
SELECT 'age = 0 (babies - valid, but check)', COUNT(*) FROM appointments WHERE age = 0
UNION ALL
SELECT 'age > 100 (very old - rare)', COUNT(*) FROM appointments WHERE age > 100
UNION ALL
SELECT 'visit date BEFORE booking date', COUNT(*) FROM appointments
WHERE appointment_date < DATE(scheduled_at)
UNION ALL
SELECT 'visit on a Saturday (rare)', COUNT(*) FROM appointments
WHERE DAYOFWEEK(appointment_date) = 7;
