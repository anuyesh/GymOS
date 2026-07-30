-- GymOS demo seed for Supabase SQL Editor
-- Run AFTER schema.sql.
-- Idempotent: safe to re-run.

BEGIN;

DO $$
DECLARE
  admin_hash CONSTANT text := '$2b$12$Tofkq8R.08zxD3mzunjHA.YUrzU9nxQbmEB3oWecG10A7y8SnWp0O';  -- Admin123!
  member_hash CONSTANT text := '$2b$12$.csMsHtmMfJ/Et8qLI3mwOLlCBDmNhJ.KDdarmOqcFBg2f/zi1dRO'; -- Member123!

  v_gym_a bigint;
  v_gym_b bigint;
  v_admin_a bigint;
  v_member_a bigint;
  v_admin_b bigint;
  v_member_b bigint;
  v_plan_a bigint;
  v_membership_a bigint;
  v_class_a bigint;
  v_session_a bigint;
  v_start CONSTANT timestamptz := '2030-01-01 09:00:00+00';
  v_end   CONSTANT timestamptz := '2030-01-01 10:00:00+00';
BEGIN
  -- ---------------------------
  -- Tenant A: downtown-fitness
  -- ---------------------------
  INSERT INTO gyms (name, slug, status, contact_email, contact_phone, timezone)
  VALUES ('Downtown Fitness', 'downtown-fitness', 'active', 'owner@downtown-fitness.example', NULL, 'UTC')
  ON CONFLICT (slug) DO UPDATE
    SET name = EXCLUDED.name,
        status = EXCLUDED.status,
        contact_email = EXCLUDED.contact_email,
        contact_phone = EXCLUDED.contact_phone,
        timezone = EXCLUDED.timezone,
        updated_at = now()
  RETURNING id INTO v_gym_a;

  INSERT INTO users (gym_id, email, hashed_password, full_name, phone, role, status, fcm_token)
  VALUES (v_gym_a, 'admin@example.com', admin_hash, 'Downtown Fitness Admin', NULL, 'gym_admin', 'active', NULL)
  ON CONFLICT (gym_id, email) DO UPDATE
    SET hashed_password = EXCLUDED.hashed_password,
        full_name = EXCLUDED.full_name,
        phone = EXCLUDED.phone,
        role = EXCLUDED.role,
        status = EXCLUDED.status,
        fcm_token = EXCLUDED.fcm_token,
        updated_at = now()
  RETURNING id INTO v_admin_a;

  INSERT INTO users (gym_id, email, hashed_password, full_name, phone, role, status, fcm_token)
  VALUES (v_gym_a, 'member@example.com', member_hash, 'Downtown Fitness Member', NULL, 'member', 'active', NULL)
  ON CONFLICT (gym_id, email) DO UPDATE
    SET hashed_password = EXCLUDED.hashed_password,
        full_name = EXCLUDED.full_name,
        phone = EXCLUDED.phone,
        role = EXCLUDED.role,
        status = EXCLUDED.status,
        fcm_token = EXCLUDED.fcm_token,
        updated_at = now()
  RETURNING id INTO v_member_a;

  SELECT id
  INTO v_plan_a
  FROM membership_plans
  WHERE gym_id = v_gym_a AND name = 'Monthly'
  ORDER BY id
  LIMIT 1;

  IF v_plan_a IS NULL THEN
    INSERT INTO membership_plans (
      gym_id, name, description, price_cents, currency, duration_days, benefits, active
    )
    VALUES (
      v_gym_a, 'Monthly', 'Full access, billed monthly', 4999, 'usd', 30, 'Gym floor, group classes', true
    )
    RETURNING id INTO v_plan_a;
  ELSE
    UPDATE membership_plans
    SET description = 'Full access, billed monthly',
        price_cents = 4999,
        currency = 'usd',
        duration_days = 30,
        benefits = 'Gym floor, group classes',
        active = true,
        updated_at = now()
    WHERE id = v_plan_a;
  END IF;

  SELECT id
  INTO v_membership_a
  FROM memberships
  WHERE gym_id = v_gym_a
    AND user_id = v_member_a
    AND plan_id = v_plan_a
    AND status = 'active'
  ORDER BY id DESC
  LIMIT 1;

  IF v_membership_a IS NULL THEN
    INSERT INTO memberships (
      gym_id, user_id, plan_id, start_date, end_date, status, auto_renew
    )
    VALUES (
      v_gym_a, v_member_a, v_plan_a, current_date, current_date + 30, 'active', true
    )
    RETURNING id INTO v_membership_a;
  END IF;

  SELECT id
  INTO v_class_a
  FROM classes
  WHERE gym_id = v_gym_a AND name = 'Morning Yoga'
  ORDER BY id
  LIMIT 1;

  IF v_class_a IS NULL THEN
    INSERT INTO classes (
      gym_id, name, description, instructor, capacity, room
    )
    VALUES (
      v_gym_a, 'Morning Yoga', 'Vinyasa flow', 'Alex', 20, 'Studio A'
    )
    RETURNING id INTO v_class_a;
  ELSE
    UPDATE classes
    SET description = 'Vinyasa flow',
        instructor = 'Alex',
        capacity = 20,
        room = 'Studio A',
        updated_at = now()
    WHERE id = v_class_a;
  END IF;

  SELECT id
  INTO v_session_a
  FROM class_sessions
  WHERE gym_id = v_gym_a
    AND class_id = v_class_a
    AND start_time = v_start
  ORDER BY id
  LIMIT 1;

  IF v_session_a IS NULL THEN
    INSERT INTO class_sessions (
      gym_id, class_id, start_time, end_time, capacity_override
    )
    VALUES (
      v_gym_a, v_class_a, v_start, v_end, NULL
    )
    RETURNING id INTO v_session_a;
  ELSE
    UPDATE class_sessions
    SET end_time = v_end,
        capacity_override = NULL,
        updated_at = now()
    WHERE id = v_session_a;
  END IF;

  INSERT INTO bookings (gym_id, session_id, user_id, status)
  VALUES (v_gym_a, v_session_a, v_member_a, 'booked')
  ON CONFLICT (session_id, user_id) DO UPDATE
    SET status = EXCLUDED.status,
        updated_at = now();

  INSERT INTO payments (
    gym_id, user_id, amount_cents, currency, provider, provider_ref, status, purpose, related_id
  )
  VALUES (
    v_gym_a, v_member_a, 4999, 'usd', 'stripe', 'seed_downtown_pi_001', 'succeeded', 'membership', v_membership_a
  )
  ON CONFLICT (provider_ref) DO UPDATE
    SET amount_cents = EXCLUDED.amount_cents,
        currency = EXCLUDED.currency,
        status = EXCLUDED.status,
        purpose = EXCLUDED.purpose,
        related_id = EXCLUDED.related_id,
        updated_at = now();

  IF NOT EXISTS (
    SELECT 1
    FROM notifications
    WHERE gym_id = v_gym_a
      AND user_id = v_member_a
      AND channel = 'in_app'
      AND type = 'payment_confirmation'
      AND payload = '{"amount_cents":4999}'
  ) THEN
    INSERT INTO notifications (
      gym_id, user_id, channel, type, payload, status, sent_at, read_at
    )
    VALUES (
      v_gym_a, v_member_a, 'in_app', 'payment_confirmation', '{"amount_cents":4999}', 'pending', NULL, NULL
    );
  END IF;

  -- -------------------------
  -- Tenant B: uptown-athletics
  -- -------------------------
  INSERT INTO gyms (name, slug, status, contact_email, contact_phone, timezone)
  VALUES ('Uptown Athletics', 'uptown-athletics', 'active', 'owner@uptown-athletics.example', NULL, 'UTC')
  ON CONFLICT (slug) DO UPDATE
    SET name = EXCLUDED.name,
        status = EXCLUDED.status,
        contact_email = EXCLUDED.contact_email,
        contact_phone = EXCLUDED.contact_phone,
        timezone = EXCLUDED.timezone,
        updated_at = now()
  RETURNING id INTO v_gym_b;

  INSERT INTO users (gym_id, email, hashed_password, full_name, phone, role, status, fcm_token)
  VALUES (v_gym_b, 'admin@example.com', admin_hash, 'Uptown Athletics Admin', NULL, 'gym_admin', 'active', NULL)
  ON CONFLICT (gym_id, email) DO UPDATE
    SET hashed_password = EXCLUDED.hashed_password,
        full_name = EXCLUDED.full_name,
        phone = EXCLUDED.phone,
        role = EXCLUDED.role,
        status = EXCLUDED.status,
        fcm_token = EXCLUDED.fcm_token,
        updated_at = now()
  RETURNING id INTO v_admin_b;

  INSERT INTO users (gym_id, email, hashed_password, full_name, phone, role, status, fcm_token)
  VALUES (v_gym_b, 'member@example.com', member_hash, 'Uptown Athletics Member', NULL, 'member', 'active', NULL)
  ON CONFLICT (gym_id, email) DO UPDATE
    SET hashed_password = EXCLUDED.hashed_password,
        full_name = EXCLUDED.full_name,
        phone = EXCLUDED.phone,
        role = EXCLUDED.role,
        status = EXCLUDED.status,
        fcm_token = EXCLUDED.fcm_token,
        updated_at = now()
  RETURNING id INTO v_member_b;
END $$;

COMMIT;

-- Quick verification:
-- 1) You should see two gyms.
SELECT id, slug, name, status FROM gyms ORDER BY id;

-- 2) Same email exists in two different tenants (proves per-tenant uniqueness).
SELECT gym_id, email, role FROM users WHERE email IN ('admin@example.com', 'member@example.com') ORDER BY gym_id, email;

-- 3) Row counts by gym for key tables.
SELECT
  g.slug,
  (SELECT count(*) FROM users u WHERE u.gym_id = g.id) AS users_count,
  (SELECT count(*) FROM membership_plans p WHERE p.gym_id = g.id) AS plans_count,
  (SELECT count(*) FROM memberships m WHERE m.gym_id = g.id) AS memberships_count,
  (SELECT count(*) FROM classes c WHERE c.gym_id = g.id) AS classes_count,
  (SELECT count(*) FROM class_sessions s WHERE s.gym_id = g.id) AS sessions_count,
  (SELECT count(*) FROM bookings b WHERE b.gym_id = g.id) AS bookings_count,
  (SELECT count(*) FROM payments p WHERE p.gym_id = g.id) AS payments_count
FROM gyms g
ORDER BY g.id;
