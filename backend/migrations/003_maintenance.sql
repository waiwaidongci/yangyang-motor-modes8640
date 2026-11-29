-- Combined-batch lineage, manual retests, and maintenance-order dispatch.
CREATE TABLE batch_compositions (
    merged_dataset_id uuid PRIMARY KEY REFERENCES datasets(id),
    sources jsonb NOT NULL CHECK (jsonb_typeof(sources) = 'array'),
    source_count integer NOT NULL CHECK (source_count >= 2),
    duplicate_points integer NOT NULL CHECK (duplicate_points >= 0),
    created_by uuid NOT NULL REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE retests (
    id uuid PRIMARY KEY,
    run_id uuid NOT NULL REFERENCES runs(id),
    cluster_id integer NOT NULL CHECK (cluster_id >= 0),
    point_id text NOT NULL CHECK (char_length(point_id) BETWEEN 1 AND 48),
    verdict text NOT NULL CHECK (verdict IN ('same', 'different')),
    status text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'withdrawn')),
    request_key text,
    note text NOT NULL DEFAULT '' CHECK (char_length(note) <= 600),
    created_by uuid NOT NULL REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    withdrawn_at timestamptz
);
CREATE INDEX retests_groups ON retests (run_id, cluster_id, status);
CREATE INDEX retests_point ON retests (run_id, point_id);
CREATE UNIQUE INDEX retests_request_key ON retests (created_by, request_key) WHERE request_key IS NOT NULL;
CREATE SEQUENCE maintenance_order_seq START 1;
CREATE TABLE maintenance_orders (
    id uuid PRIMARY KEY,
    run_id uuid NOT NULL REFERENCES runs(id),
    cluster_id integer NOT NULL CHECK (cluster_id >= 0),
    order_no text NOT NULL,
    representative_id text NOT NULL CHECK (char_length(representative_id) BETWEEN 1 AND 48),
    transferred_from uuid REFERENCES maintenance_orders(id),
    evidence jsonb NOT NULL CHECK (jsonb_typeof(evidence) = 'object'),
    created_by uuid NOT NULL REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (run_id, cluster_id)
);
CREATE INDEX maintenance_orders_run ON maintenance_orders (run_id, cluster_id);
CREATE UNIQUE INDEX maintenance_orders_number ON maintenance_orders (order_no, run_id);
CREATE INDEX maintenance_orders_recent ON maintenance_orders (created_at DESC, id DESC);
