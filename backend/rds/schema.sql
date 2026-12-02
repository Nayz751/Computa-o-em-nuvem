-- TraceMark — schema do PostgreSQL (Amazon RDS)
-- Rodar pelo túnel SSH (ver backend/vpc/README.md):  psql -h localhost -U postgres -d tracemark -f schema.sql

CREATE EXTENSION IF NOT EXISTS pgcrypto;  -- gen_random_uuid()

CREATE TYPE photo_status AS ENUM ('PENDENTE', 'PUBLICAVEL', 'ERRO');
CREATE TYPE user_role AS ENUM ('FOTOGRAFO', 'USUARIO');

CREATE TABLE users (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name          TEXT NOT NULL,
  email         TEXT UNIQUE NOT NULL,
  password_hash TEXT NOT NULL,
  role          user_role NOT NULL DEFAULT 'USUARIO',
  bio           TEXT,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Evento (corrida) em que as fotos foram tiradas; agrupa as fotos do fotógrafo
CREATE TABLE events (
  id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name       TEXT NOT NULL,
  city       TEXT NOT NULL,
  date       DATE NOT NULL,
  created_by UUID NOT NULL REFERENCES users(id),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- o mesmo fotógrafo não cria dois eventos com o mesmo nome na mesma data
CREATE UNIQUE INDEX events_owner_name_date_uq ON events (created_by, lower(name), date);

CREATE TABLE photos (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  owner_id        UUID NOT NULL REFERENCES users(id),
  event_id        UUID NOT NULL REFERENCES events(id),
  title           TEXT,
  price           NUMERIC(10,2) NOT NULL,
  original_key    TEXT NOT NULL,
  watermarked_key TEXT,
  status          photo_status NOT NULL DEFAULT 'PENDENTE',
  error_message   TEXT,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX photos_status_created_idx ON photos (status, created_at DESC);
CREATE INDEX photos_event_idx ON photos (event_id);

CREATE TABLE comments (
  id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  photo_id   UUID NOT NULL REFERENCES photos(id) ON DELETE CASCADE,
  user_id    UUID NOT NULL REFERENCES users(id),
  body       TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX comments_photo_idx ON comments (photo_id, created_at);

-- Tempo real: quando o worker muda o status, o banco avisa a API (LISTEN photo_status)
CREATE OR REPLACE FUNCTION notify_photo_status() RETURNS trigger AS $$
BEGIN
  PERFORM pg_notify('photo_status', json_build_object(
    'id', NEW.id, 'ownerId', NEW.owner_id, 'status', NEW.status)::text);
  RETURN NEW;
END; $$ LANGUAGE plpgsql;

CREATE TRIGGER photo_status_changed
AFTER UPDATE OF status ON photos
FOR EACH ROW WHEN (OLD.status IS DISTINCT FROM NEW.status)
EXECUTE FUNCTION notify_photo_status();

-- Foto apagada pelo fotógrafo: avisa a API para tirá-la do mural de quem estiver vendo
CREATE OR REPLACE FUNCTION notify_photo_deleted() RETURNS trigger AS $$
BEGIN
  PERFORM pg_notify('photo_status', json_build_object(
    'id', OLD.id, 'ownerId', OLD.owner_id, 'deleted', true)::text);
  RETURN OLD;
END; $$ LANGUAGE plpgsql;

CREATE TRIGGER photo_deleted
AFTER DELETE ON photos
FOR EACH ROW EXECUTE FUNCTION notify_photo_deleted();

-- Usuário da aplicação (API e worker), sem privilégios de administrador.
-- Troque a senha antes de rodar e não a versione.
-- CREATE USER tracemark_app WITH PASSWORD 'TROQUE_ESTA_SENHA';
-- GRANT SELECT, INSERT, UPDATE, DELETE ON users, events, photos, comments TO tracemark_app;
