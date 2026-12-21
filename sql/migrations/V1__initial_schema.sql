CREATE TABLE IF NOT EXISTS transactions (
    id               bigint PRIMARY KEY,
    trade_date       date NOT NULL,
    entity           text NOT NULL,
    transaction_type text NOT NULL,
    asset_owner      text NOT NULL,
    duration         double precision,
    asset_yield      double precision
);

CREATE TABLE IF NOT EXISTS users (
    name text PRIMARY KEY,
    role text NOT NULL CHECK (role IN ('admin', 'approver'))
);

CREATE TABLE IF NOT EXISTS results (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    txn_id       bigint NOT NULL REFERENCES transactions (id),
    spread       double precision NOT NULL,
    curve_source text NOT NULL,
    computed_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS corrections (
    result_id   bigint NOT NULL REFERENCES results (id),
    version     integer NOT NULL,
    spread      double precision NOT NULL,
    reason      text NOT NULL CHECK (btrim(reason) <> ''),
    proposed_by text NOT NULL REFERENCES users (name),
    status      text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
    decided_by  text REFERENCES users (name),
    decided_at  timestamptz,
    PRIMARY KEY (result_id, version),
    CHECK (decided_by <> proposed_by),
    CHECK ((status = 'pending') = (decided_by IS NULL))
);

CREATE OR REPLACE FUNCTION refuse_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION '% is append-only', TG_TABLE_NAME;
END $$;

CREATE OR REPLACE TRIGGER results_append_only
    BEFORE UPDATE OR DELETE OR TRUNCATE ON results EXECUTE FUNCTION refuse_change();
CREATE OR REPLACE TRIGGER corrections_keep
    BEFORE DELETE OR TRUNCATE ON corrections EXECUTE FUNCTION refuse_change();

-- A correction may be decided once; what was proposed never changes.
CREATE OR REPLACE FUNCTION decide_once() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.status <> 'pending'
       OR ROW(NEW.result_id, NEW.version, NEW.spread, NEW.reason, NEW.proposed_by)
          IS DISTINCT FROM ROW(OLD.result_id, OLD.version, OLD.spread, OLD.reason, OLD.proposed_by) THEN
        RAISE EXCEPTION 'a correction can only be decided once';
    END IF;
    RETURN NEW;
END $$;

CREATE OR REPLACE TRIGGER corrections_decide_once
    BEFORE UPDATE ON corrections FOR EACH ROW EXECUTE FUNCTION decide_once();
