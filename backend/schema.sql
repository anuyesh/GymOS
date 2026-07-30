-- GymOS schema — generated from SQLAlchemy models for PostgreSQL.
-- Run this in the Supabase SQL Editor on a fresh/empty public schema.
-- Safe to run once; re-running will error on already-existing objects.

BEGIN;

CREATE TYPE gym_status AS ENUM ('active', 'suspended');

CREATE TYPE booking_status AS ENUM ('booked', 'attended', 'cancelled', 'waitlisted');

CREATE TYPE membership_status AS ENUM ('active', 'expired', 'cancelled');

CREATE TYPE notification_channel AS ENUM ('email', 'in_app', 'push');

CREATE TYPE notification_status AS ENUM ('pending', 'sent', 'failed', 'read');

CREATE TYPE payment_status AS ENUM ('pending', 'succeeded', 'failed', 'refunded');

CREATE TYPE payment_purpose AS ENUM ('membership', 'class_booking');

CREATE TYPE user_role AS ENUM ('super_admin', 'gym_admin', 'staff', 'member');

CREATE TYPE user_status AS ENUM ('active', 'inactive');

CREATE TABLE gyms (
	id BIGSERIAL NOT NULL, 
	name VARCHAR(255) NOT NULL, 
	slug VARCHAR(120) NOT NULL, 
	status gym_status NOT NULL, 
	contact_email VARCHAR(255), 
	contact_phone VARCHAR(50), 
	timezone VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id)
);

CREATE UNIQUE INDEX ix_gyms_slug ON gyms (slug);

CREATE TABLE classes (
	id BIGSERIAL NOT NULL, 
	name VARCHAR(255) NOT NULL, 
	description VARCHAR(1000), 
	instructor VARCHAR(255), 
	capacity INTEGER NOT NULL, 
	room VARCHAR(120), 
	gym_id BIGINT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(gym_id) REFERENCES gyms (id) ON DELETE CASCADE
);

CREATE INDEX ix_classes_gym_id ON classes (gym_id);

CREATE TABLE membership_plans (
	id BIGSERIAL NOT NULL, 
	name VARCHAR(255) NOT NULL, 
	description VARCHAR(1000), 
	price_cents INTEGER NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	duration_days INTEGER NOT NULL, 
	benefits VARCHAR(2000), 
	active BOOLEAN NOT NULL, 
	gym_id BIGINT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(gym_id) REFERENCES gyms (id) ON DELETE CASCADE
);

CREATE INDEX ix_membership_plans_gym_id ON membership_plans (gym_id);

CREATE TABLE users (
	id BIGSERIAL NOT NULL, 
	email VARCHAR(255) NOT NULL, 
	hashed_password VARCHAR(255) NOT NULL, 
	full_name VARCHAR(255) NOT NULL, 
	phone VARCHAR(50), 
	role user_role NOT NULL, 
	status user_status NOT NULL, 
	fcm_token VARCHAR(512), 
	gym_id BIGINT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_users_gym_email UNIQUE (gym_id, email), 
	FOREIGN KEY(gym_id) REFERENCES gyms (id) ON DELETE CASCADE
);

CREATE INDEX ix_users_gym_id ON users (gym_id);

CREATE INDEX ix_users_email ON users (email);

CREATE TABLE class_sessions (
	id BIGSERIAL NOT NULL, 
	class_id BIGINT NOT NULL, 
	start_time TIMESTAMP WITH TIME ZONE NOT NULL, 
	end_time TIMESTAMP WITH TIME ZONE NOT NULL, 
	capacity_override INTEGER, 
	gym_id BIGINT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(class_id) REFERENCES classes (id) ON DELETE CASCADE, 
	FOREIGN KEY(gym_id) REFERENCES gyms (id) ON DELETE CASCADE
);

CREATE INDEX ix_class_sessions_class_id ON class_sessions (class_id);

CREATE INDEX ix_class_sessions_gym_id ON class_sessions (gym_id);

CREATE TABLE memberships (
	id BIGSERIAL NOT NULL, 
	user_id BIGINT NOT NULL, 
	plan_id BIGINT NOT NULL, 
	start_date DATE NOT NULL, 
	end_date DATE NOT NULL, 
	status membership_status NOT NULL, 
	auto_renew BOOLEAN NOT NULL, 
	gym_id BIGINT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(plan_id) REFERENCES membership_plans (id) ON DELETE RESTRICT, 
	FOREIGN KEY(gym_id) REFERENCES gyms (id) ON DELETE CASCADE
);

CREATE INDEX ix_memberships_user_id ON memberships (user_id);

CREATE INDEX ix_memberships_gym_id ON memberships (gym_id);

CREATE TABLE notifications (
	id BIGSERIAL NOT NULL, 
	user_id BIGINT NOT NULL, 
	channel notification_channel NOT NULL, 
	type VARCHAR(100) NOT NULL, 
	payload TEXT, 
	status notification_status NOT NULL, 
	sent_at TIMESTAMP WITH TIME ZONE, 
	read_at TIMESTAMP WITH TIME ZONE, 
	gym_id BIGINT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(gym_id) REFERENCES gyms (id) ON DELETE CASCADE
);

CREATE INDEX ix_notifications_user_id ON notifications (user_id);

CREATE INDEX ix_notifications_gym_id ON notifications (gym_id);

CREATE TABLE payments (
	id BIGSERIAL NOT NULL, 
	user_id BIGINT NOT NULL, 
	amount_cents INTEGER NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	provider VARCHAR(50) NOT NULL, 
	provider_ref VARCHAR(255), 
	status payment_status NOT NULL, 
	purpose payment_purpose NOT NULL, 
	related_id BIGINT, 
	gym_id BIGINT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(gym_id) REFERENCES gyms (id) ON DELETE CASCADE
);

CREATE INDEX ix_payments_gym_id ON payments (gym_id);

CREATE UNIQUE INDEX ix_payments_provider_ref ON payments (provider_ref);

CREATE INDEX ix_payments_user_id ON payments (user_id);

CREATE TABLE bookings (
	id BIGSERIAL NOT NULL, 
	session_id BIGINT NOT NULL, 
	user_id BIGINT NOT NULL, 
	status booking_status NOT NULL, 
	gym_id BIGINT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_bookings_session_user UNIQUE (session_id, user_id), 
	FOREIGN KEY(session_id) REFERENCES class_sessions (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(gym_id) REFERENCES gyms (id) ON DELETE CASCADE
);

CREATE INDEX ix_bookings_gym_id ON bookings (gym_id);

CREATE INDEX ix_bookings_user_id ON bookings (user_id);

CREATE INDEX ix_bookings_session_id ON bookings (session_id);

COMMIT;
