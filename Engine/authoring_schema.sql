CREATE TABLE configuration_presets (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, archived_at TEXT, created_at TEXT NOT NULL
);
CREATE TABLE configuration_preset_versions (
 id TEXT PRIMARY KEY, preset_id TEXT NOT NULL REFERENCES configuration_presets(id),
 version INTEGER NOT NULL CHECK(version>0), settings_json TEXT NOT NULL,
 content_sha256 TEXT NOT NULL, created_at TEXT NOT NULL, UNIQUE(preset_id,version)
);
CREATE TABLE experiment_condition_configurations (
 condition_id TEXT NOT NULL REFERENCES experiment_conditions(id),
 configuration_id TEXT NOT NULL REFERENCES configurations(id),
 sequence INTEGER NOT NULL CHECK(sequence>0), PRIMARY KEY(condition_id,configuration_id), UNIQUE(condition_id,sequence)
);
CREATE TABLE codebook_drafts (
 id TEXT PRIMARY KEY, dimension_id TEXT REFERENCES dimensions(id),
 title TEXT NOT NULL, request_json TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>0),
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
INSERT INTO experiment_condition_configurations(condition_id,configuration_id,sequence)
 SELECT id,configuration_id,1 FROM experiment_conditions;
