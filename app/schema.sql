CREATE TABLE IF NOT EXISTS users (
    id      bigserial PRIMARY KEY,
    email   text UNIQUE NOT NULL,
    name    text NOT NULL,
    pw_hash text NOT NULL,
    created timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS messages (
    id       bigserial PRIMARY KEY,
    user_id  bigint NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    role     text NOT NULL CHECK (role IN ('user', 'assistant')),
    content  text NOT NULL,
    provider text,
    created  timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS messages_user_recent ON messages (user_id, id DESC);
