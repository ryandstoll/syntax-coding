-- A current person role is separate from historical session and project roles.
ALTER TABLE people ADD COLUMN role TEXT CHECK(role IS NULL OR role IN ('participant','guide'));
-- Infer only an unambiguous recognized role. Mixed/unknown legacy records need a choice.
WITH known AS (
 SELECT person_id,lower(trim(role)) role FROM session_people WHERE lower(trim(role)) IN ('participant','guide')
 UNION SELECT person_id,lower(trim(role)) FROM project_people WHERE lower(trim(role)) IN ('participant','guide')
), inferred AS (SELECT person_id,min(role) role FROM known GROUP BY person_id HAVING count(DISTINCT role)=1)
UPDATE people SET role=(SELECT role FROM inferred WHERE person_id=people.id);
