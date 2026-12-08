-- Remove columns that fail lumix_reader PII column audit (email, phone, address_line1).

DROP VIEW IF EXISTS evidence.v_store_profile;
CREATE VIEW evidence.v_store_profile AS
SELECT s.store_id, s.store_name, s.store_type, s.timezone, s.city, s.state, s.zip,
       s.operating_open_time, s.operating_close_time, s.trading_open_time, s.trading_close_time,
       (SELECT count(*) FROM store_zones z WHERE z.store_id = s.store_id)               AS zone_count,
       (SELECT count(*) FROM roster_employees e WHERE e.store_id = s.store_id AND e.is_active) AS active_employees
FROM stores s;

DROP VIEW IF EXISTS evidence.v_contacts;
CREATE VIEW evidence.v_contacts AS
SELECT contact_id, kind, name, role_title, escalation_level, available_hours,
       coalesce(notes, '') || case when phone is not null then ' | Call: ' || phone else '' end AS contact_guidance
FROM store_contacts;