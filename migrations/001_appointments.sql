CREATE EXTENSION IF NOT EXISTS btree_gist;

CREATE TABLE appointments (
    id uuid PRIMARY KEY,
    client_name varchar(200) NOT NULL CHECK (btrim(client_name) <> ''),
    client_cpf varchar(11) NOT NULL CHECK (client_cpf ~ '^[0-9]{11}$'),
    client_email varchar(254) NOT NULL,
    professional_name varchar(200) NOT NULL CHECK (btrim(professional_name) <> ''),
    professional_cpf varchar(11) NOT NULL CHECK (professional_cpf ~ '^[0-9]{11}$'),
    starts_at timestamptz NOT NULL,
    ends_at timestamptz NOT NULL,
    created_at timestamptz NOT NULL DEFAULT statement_timestamp(),
    updated_at timestamptz NOT NULL DEFAULT statement_timestamp(),
    CHECK (ends_at > starts_at),
    CONSTRAINT appointments_professional_no_overlap EXCLUDE USING gist (
        professional_cpf WITH =,
        tstzrange(starts_at, ends_at, '[)') WITH &&
    )
);

CREATE INDEX appointments_starts_at_id ON appointments (starts_at, id);
