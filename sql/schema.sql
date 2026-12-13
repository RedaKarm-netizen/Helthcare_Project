-- schema.sql - MySQL 8.0.16+ schema: 4 tables, the rules on them, and the v_appointments_full view.
--
-- VARCHAR(32) keys because TEXT columns cannot be indexed without a length; real DATETIME/DATE columns;
-- InnoDB for foreign keys; utf8mb4 + utf8mb4_bin keeps text comparisons case- and accent-sensitive;
-- CHECK constraints are only enforced from MySQL 8.0.16 on.
--
-- scripts/load_db.py runs this file one statement at a time.

-- Start clean (children first, parents last) so the script can be re-run safely.
DROP VIEW  IF EXISTS v_appointments_full;
DROP TABLE IF EXISTS patient_conditions;
DROP TABLE IF EXISTS appointments;
DROP TABLE IF EXISTS locations;
DROP TABLE IF EXISTS patients;

-- 1) patients : one row per unique patient
CREATE TABLE patients (
    patient_id  VARCHAR(32) COLLATE utf8mb4_bin NOT NULL,
    gender      CHAR(1)     NOT NULL,
    PRIMARY KEY (patient_id),
    CONSTRAINT chk_patients_gender CHECK (gender IN ('F', 'M'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 2) locations : one row per neighbourhood (81 in this data)
CREATE TABLE locations (
    location_id    INT NOT NULL AUTO_INCREMENT,
    neighbourhood  VARCHAR(100) COLLATE utf8mb4_bin NOT NULL,
    PRIMARY KEY (location_id),
    UNIQUE KEY uq_locations_neighbourhood (neighbourhood)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 3) appointments : one row per booked appointment (110,527 rows)
--    age may be NULL (the raw file has one impossible age of -1, fixed properly in the cleaning step)
CREATE TABLE appointments (
    appointment_id    INT          NOT NULL,
    patient_id        VARCHAR(32)  COLLATE utf8mb4_bin NOT NULL,
    location_id       INT          NOT NULL,
    scheduled_at      DATETIME     NOT NULL,
    appointment_date  DATE         NOT NULL,
    age               SMALLINT     NULL,
    scholarship       TINYINT      NOT NULL,
    sms_received      TINYINT      NOT NULL,
    no_show           TINYINT      NOT NULL,
    PRIMARY KEY (appointment_id),
    CONSTRAINT fk_appt_patient  FOREIGN KEY (patient_id)  REFERENCES patients(patient_id),
    CONSTRAINT fk_appt_location FOREIGN KEY (location_id) REFERENCES locations(location_id),
    CONSTRAINT chk_appt_age         CHECK (age IS NULL OR (age >= 0 AND age <= 120)),
    CONSTRAINT chk_appt_scholarship CHECK (scholarship IN (0, 1)),
    CONSTRAINT chk_appt_sms         CHECK (sms_received IN (0, 1)),
    CONSTRAINT chk_appt_no_show     CHECK (no_show IN (0, 1))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 4) patient_conditions : health conditions recorded at each appointment (one row per appointment)
CREATE TABLE patient_conditions (
    appointment_id   INT         NOT NULL,
    patient_id       VARCHAR(32) COLLATE utf8mb4_bin NOT NULL,
    hypertension     TINYINT     NOT NULL,
    diabetes         TINYINT     NOT NULL,
    alcoholism       TINYINT     NOT NULL,
    handicap_level   TINYINT     NOT NULL,
    PRIMARY KEY (appointment_id),
    CONSTRAINT fk_cond_appt    FOREIGN KEY (appointment_id) REFERENCES appointments(appointment_id),
    CONSTRAINT fk_cond_patient FOREIGN KEY (patient_id)     REFERENCES patients(patient_id),
    CONSTRAINT chk_cond_hyp  CHECK (hypertension IN (0, 1)),
    CONSTRAINT chk_cond_diab CHECK (diabetes IN (0, 1)),
    CONSTRAINT chk_cond_alc  CHECK (alcoholism IN (0, 1)),
    CONSTRAINT chk_cond_hand CHECK (handicap_level BETWEEN 0 AND 4)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Indexes (like the index at the back of a book). The foreign keys above already create indexes on
-- appointments.patient_id and appointments.location_id, so only the date index is added here.
CREATE INDEX idx_appt_date ON appointments (appointment_date);

-- A convenience view: the 4 tables glued back together.
CREATE VIEW v_appointments_full AS
SELECT  a.appointment_id,
        a.patient_id,
        p.gender,
        a.age,
        l.neighbourhood,
        a.scheduled_at,
        a.appointment_date,
        a.scholarship,
        a.sms_received,
        c.hypertension,
        c.diabetes,
        c.alcoholism,
        c.handicap_level,
        a.no_show
FROM appointments a
JOIN patients            p ON p.patient_id     = a.patient_id
JOIN locations           l ON l.location_id    = a.location_id
JOIN patient_conditions  c ON c.appointment_id = a.appointment_id;
