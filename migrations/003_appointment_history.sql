-- Store events independently of the appointment so they survive deletion.
CREATE TABLE IF NOT EXISTS appointment_history (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    appointment_id uuid NOT NULL,
    operation text NOT NULL CHECK (operation IN ('created', 'updated', 'deleted')),
    occurred_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    appointment jsonb NOT NULL,
    changes jsonb NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(changes) = 'array')
);

CREATE INDEX IF NOT EXISTS appointment_history_by_appointment
    ON appointment_history (appointment_id, occurred_at DESC, id DESC);
