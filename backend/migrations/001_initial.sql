CREATE TABLE repos (
    id bigint PRIMARY KEY,
    full_name text NOT NULL,
    installation_id bigint NOT NULL,
    private boolean NOT NULL,
    accessible boolean NOT NULL DEFAULT true,
    enabled boolean NOT NULL DEFAULT false,
    auto_review boolean NOT NULL DEFAULT true,
    provider_order jsonb NOT NULL DEFAULT '["gemini","groq","ollama"]',
    consents jsonb NOT NULL DEFAULT '{}',
    rules jsonb NOT NULL DEFAULT '[]',
    config_version integer NOT NULL DEFAULT 1
);

CREATE TABLE reviews (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    repo_id bigint NOT NULL REFERENCES repos,
    number integer NOT NULL CHECK (number > 0),
    head_sha text NOT NULL DEFAULT '',
    base_sha text NOT NULL DEFAULT '',
    request_key text NOT NULL UNIQUE,
    state text NOT NULL DEFAULT 'queued',
    stage text NOT NULL DEFAULT 'queued',
    result jsonb NOT NULL DEFAULT '{}',
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    retry_at timestamptz NOT NULL DEFAULT now(),
    attempts integer NOT NULL DEFAULT 0
);
CREATE INDEX reviews_jobs ON reviews (state, retry_at, created_at);
CREATE INDEX reviews_history ON reviews (repo_id, created_at DESC);

CREATE TABLE deliveries (id text PRIMARY KEY);

CREATE TABLE sessions (
    id text PRIMARY KEY,
    csrf text NOT NULL,
    expires_at timestamptz NOT NULL
);

CREATE TABLE messages (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    review_id uuid NOT NULL REFERENCES reviews ON DELETE CASCADE,
    question text NOT NULL,
    answer text NOT NULL DEFAULT '',
    state text NOT NULL DEFAULT 'queued',
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX messages_jobs ON messages (state, created_at);
CREATE INDEX messages_history ON messages (review_id, created_at);

CREATE TABLE events (
    id bigserial PRIMARY KEY,
    review_id uuid NOT NULL REFERENCES reviews ON DELETE CASCADE,
    stage text NOT NULL,
    state text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX events_history ON events (review_id, id);

CREATE FUNCTION record_review_event() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO events (review_id, stage, state) VALUES (NEW.id, NEW.stage, NEW.state);
    RETURN NEW;
END;
$$;

CREATE TRIGGER review_event AFTER INSERT OR UPDATE ON reviews
FOR EACH ROW EXECUTE FUNCTION record_review_event();
