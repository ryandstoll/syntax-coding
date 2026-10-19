-- Cloud transport is native; replication applies only through the single writer.
CREATE TABLE IF NOT EXISTS run_ownership (
 run_id TEXT PRIMARY KEY REFERENCES runs(id), device_id TEXT NOT NULL, device_name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sync_baseline (table_name TEXT NOT NULL, row_key TEXT NOT NULL, value_json TEXT NOT NULL, PRIMARY KEY(table_name,row_key));
CREATE TABLE IF NOT EXISTS sync_packets (id TEXT PRIMARY KEY, state TEXT NOT NULL CHECK(state IN ('outbox','pending','conflict','applied','published')), created_at TEXT NOT NULL, error TEXT);
CREATE TABLE IF NOT EXISTS sync_heads (id TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS sync_event_ids (sequence INTEGER PRIMARY KEY REFERENCES events(sequence), global_id TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS sync_conflicts (packet_id TEXT NOT NULL REFERENCES sync_packets(id), item_key TEXT NOT NULL, details_json TEXT NOT NULL, choice TEXT CHECK(choice IN ('local','incoming')), PRIMARY KEY(packet_id,item_key));
CREATE TABLE IF NOT EXISTS sync_versions (id TEXT PRIMARY KEY, packet_id TEXT NOT NULL REFERENCES sync_packets(id), table_name TEXT NOT NULL, row_key TEXT NOT NULL, value_json TEXT NOT NULL, parents_json TEXT NOT NULL, author_device_id TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sync_record_heads (table_name TEXT NOT NULL, row_key TEXT NOT NULL, version_id TEXT NOT NULL REFERENCES sync_versions(id), PRIMARY KEY(table_name,row_key,version_id));
CREATE TABLE IF NOT EXISTS sync_state (key TEXT PRIMARY KEY, value_json TEXT NOT NULL);
