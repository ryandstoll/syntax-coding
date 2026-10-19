-- Syntax development contract 1.0. New-library reference schema, not a migration.
-- Application transaction invariants are specified in Implementation Contract.md.
PRAGMA foreign_keys = ON;
CREATE TABLE library (id TEXT PRIMARY KEY, schema_version INTEGER NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE assets (
 id TEXT PRIMARY KEY, sha256 TEXT NOT NULL UNIQUE CHECK(length(sha256)=64),
 relative_path TEXT NOT NULL UNIQUE, byte_count INTEGER NOT NULL CHECK(byte_count>=0),
 media_type TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE projects (
 id TEXT PRIMARY KEY, project_code TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
 description TEXT, external_reference TEXT, archived_at TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE people (
 id TEXT PRIMARY KEY, display_name TEXT NOT NULL, external_reference TEXT,
 notes TEXT, archived_at TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE organizations (
 id TEXT PRIMARY KEY, organization_code TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
 external_reference TEXT, notes TEXT, archived_at TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE project_people (
 project_id TEXT NOT NULL REFERENCES projects(id), person_id TEXT NOT NULL REFERENCES people(id),
 project_person_code TEXT NOT NULL, role TEXT NOT NULL, cohort TEXT,
 enrolled_on TEXT, withdrawn_on TEXT, notes TEXT,
 PRIMARY KEY(project_id,person_id,role), UNIQUE(project_id,project_person_code,role)
);
CREATE TABLE project_organizations (
 id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id), organization_id TEXT NOT NULL REFERENCES organizations(id),
 role TEXT NOT NULL, starts_on TEXT, ends_on TEXT,
 CHECK(starts_on IS NULL OR ends_on IS NULL OR ends_on>=starts_on)
);
CREATE UNIQUE INDEX project_organization_relationship ON project_organizations(project_id,organization_id,role,COALESCE(starts_on,''));
CREATE TABLE affiliations (
 id TEXT PRIMARY KEY, person_id TEXT NOT NULL REFERENCES people(id), organization_id TEXT NOT NULL REFERENCES organizations(id),
 role TEXT NOT NULL, job_title TEXT, department TEXT, starts_on TEXT, ends_on TEXT, notes TEXT,
 CHECK(starts_on IS NULL OR ends_on IS NULL OR ends_on>=starts_on)
);
CREATE TABLE session_types (id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE, archived_at TEXT);
CREATE TABLE sessions (
 id TEXT PRIMARY KEY, session_code TEXT NOT NULL UNIQUE, title TEXT NOT NULL,
 session_type_id TEXT REFERENCES session_types(id), occurred_on TEXT, started_at TEXT, time_zone TEXT,
 duration_seconds REAL CHECK(duration_seconds>=0), external_reference TEXT, notes TEXT,
 archived_at TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE project_sessions (
 project_id TEXT NOT NULL REFERENCES projects(id), session_id TEXT NOT NULL REFERENCES sessions(id),
 PRIMARY KEY(project_id,session_id)
);
CREATE TABLE session_people (
 session_id TEXT NOT NULL REFERENCES sessions(id), person_id TEXT NOT NULL REFERENCES people(id),
 role TEXT NOT NULL CHECK(role IN ('participant','guide','other')), participant_session_number INTEGER CHECK(participant_session_number>0),
 PRIMARY KEY(session_id,person_id,role)
);
CREATE TABLE transcripts (
 id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id), transcript_code TEXT NOT NULL UNIQUE,
 title TEXT NOT NULL, source_application TEXT, source_namespace TEXT, source_external_id TEXT,
 current_revision_id TEXT REFERENCES transcript_revisions(id) DEFERRABLE INITIALLY DEFERRED,
 archived_at TEXT, created_at TEXT NOT NULL,
 UNIQUE(source_namespace,source_external_id)
);
CREATE TABLE transcript_revisions (
 id TEXT PRIMARY KEY, transcript_id TEXT NOT NULL REFERENCES transcripts(id), revision_number INTEGER NOT NULL CHECK(revision_number>0),
 source_asset_id TEXT NOT NULL REFERENCES assets(id), source_content_sha256 TEXT NOT NULL CHECK(length(source_content_sha256)=64),
 source_format TEXT NOT NULL, import_adapter TEXT NOT NULL, adapter_version TEXT NOT NULL,
 source_modified_at TEXT, source_metadata_json TEXT NOT NULL DEFAULT '{}',
 media_sha256 TEXT, import_notes TEXT, created_at TEXT NOT NULL,
 UNIQUE(transcript_id,revision_number), UNIQUE(transcript_id,source_content_sha256)
);
CREATE TABLE speakers (
 id TEXT PRIMARY KEY, transcript_revision_id TEXT NOT NULL REFERENCES transcript_revisions(id),
 source_speaker_id TEXT, label TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('participant','guide','other','unassigned')),
 person_id TEXT REFERENCES people(id), UNIQUE(transcript_revision_id,source_speaker_id)
);
CREATE TABLE passages (
 id TEXT PRIMARY KEY, transcript_revision_id TEXT NOT NULL REFERENCES transcript_revisions(id), sequence INTEGER NOT NULL CHECK(sequence>0),
 speaker_id TEXT NOT NULL REFERENCES speakers(id), source_turn_id TEXT, source_segment_ids_json TEXT NOT NULL DEFAULT '[]',
 full_text TEXT NOT NULL, timestamp_label TEXT, start_seconds REAL, end_seconds REAL,
 recording_link INTEGER NOT NULL CHECK(recording_link IN (0,1)),
 UNIQUE(transcript_revision_id,sequence)
);
CREATE TABLE preparations (
 id TEXT PRIMARY KEY, transcript_revision_id TEXT NOT NULL REFERENCES transcript_revisions(id), revision_number INTEGER NOT NULL CHECK(revision_number>0),
 source_transcript_id TEXT NOT NULL, engine_id TEXT NOT NULL, engine_version TEXT NOT NULL, engine_sha256 TEXT NOT NULL,
 configuration_json TEXT NOT NULL, content_sha256 TEXT NOT NULL UNIQUE,
 original_offset_convention TEXT, manifest_asset_id TEXT NOT NULL REFERENCES assets(id),
 imported_prepared INTEGER NOT NULL DEFAULT 0 CHECK(imported_prepared IN (0,1)),
 integrity_status TEXT NOT NULL CHECK(integrity_status IN ('valid','invalid')), created_at TEXT NOT NULL,
 UNIQUE(transcript_revision_id,revision_number)
);
CREATE TABLE blocks (
 id TEXT PRIMARY KEY, preparation_id TEXT NOT NULL REFERENCES preparations(id), block_label TEXT NOT NULL,
 sequence INTEGER NOT NULL CHECK(sequence>0), speaker_id TEXT NOT NULL REFERENCES speakers(id),
 full_text TEXT NOT NULL, timestamp_label TEXT, start_seconds REAL, end_seconds REAL,
 UNIQUE(preparation_id,block_label), UNIQUE(preparation_id,sequence)
);
CREATE TABLE block_sources (
 block_id TEXT NOT NULL REFERENCES blocks(id), ordinal INTEGER NOT NULL CHECK(ordinal>0), passage_id TEXT NOT NULL REFERENCES passages(id),
 passage_start INTEGER NOT NULL, passage_end INTEGER NOT NULL,
 block_start INTEGER NOT NULL, block_end INTEGER NOT NULL, inserted_separator TEXT NOT NULL DEFAULT '',
 PRIMARY KEY(block_id,ordinal), CHECK(passage_start>=0 AND passage_end>=passage_start), CHECK(block_start>=0 AND block_end>=block_start)
);
CREATE TABLE sentences (
 id TEXT PRIMARY KEY, block_id TEXT NOT NULL REFERENCES blocks(id), sentence_label TEXT NOT NULL,
 sequence INTEGER NOT NULL CHECK(sequence>0), full_text TEXT NOT NULL, start_character INTEGER NOT NULL, end_character INTEGER NOT NULL,
 UNIQUE(block_id,sentence_label), UNIQUE(block_id,sequence), CHECK(start_character>=0 AND end_character>start_character)
);
CREATE TABLE dimensions (
 id TEXT PRIMARY KEY, dimension_key TEXT NOT NULL UNIQUE, name TEXT NOT NULL, description TEXT,
 draft_json TEXT, archived_at TEXT, created_at TEXT NOT NULL
);
CREATE TABLE codebook_versions (
 id TEXT PRIMARY KEY, dimension_id TEXT NOT NULL REFERENCES dimensions(id), version TEXT NOT NULL,
 document_asset_id TEXT NOT NULL REFERENCES assets(id), content_sha256 TEXT NOT NULL,
 created_at TEXT NOT NULL, UNIQUE(dimension_id,version)
);
CREATE TABLE codes (
 id TEXT PRIMARY KEY, codebook_version_id TEXT NOT NULL REFERENCES codebook_versions(id), code_key TEXT NOT NULL,
 sequence INTEGER NOT NULL CHECK(sequence>0), label TEXT NOT NULL, definition TEXT NOT NULL,
 inclusion_rules TEXT, exclusion_rules TEXT, examples TEXT,
 UNIQUE(codebook_version_id,code_key), UNIQUE(codebook_version_id,sequence)
);
CREATE TABLE prompt_versions (
 id TEXT PRIMARY KEY, codebook_version_id TEXT NOT NULL REFERENCES codebook_versions(id), version TEXT NOT NULL,
 master_prompt_asset_id TEXT NOT NULL REFERENCES assets(id), prompt_sha256 TEXT NOT NULL,
 schema_json TEXT NOT NULL, schema_sha256 TEXT NOT NULL,
 assignment_order_json TEXT NOT NULL, compatible_method_json TEXT NOT NULL,
 created_at TEXT NOT NULL, UNIQUE(codebook_version_id,version)
);
CREATE TABLE configurations (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, version INTEGER NOT NULL CHECK(version>0),
 prompt_version_id TEXT NOT NULL REFERENCES prompt_versions(id), provider TEXT NOT NULL, mechanism TEXT NOT NULL,
 requested_model TEXT NOT NULL, reasoning_effort TEXT NOT NULL, service_tier TEXT,
 method_json TEXT NOT NULL, execution_json TEXT NOT NULL, content_sha256 TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL,
 UNIQUE(name,version)
);
CREATE TABLE project_codebooks (
 project_id TEXT NOT NULL REFERENCES projects(id), codebook_version_id TEXT NOT NULL REFERENCES codebook_versions(id),
 is_default INTEGER NOT NULL DEFAULT 0 CHECK(is_default IN (0,1)),
 PRIMARY KEY(project_id,codebook_version_id)
);
CREATE TABLE experiments (
 id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id), name TEXT NOT NULL,
 purpose TEXT, design_json TEXT NOT NULL, frozen_at TEXT, created_at TEXT NOT NULL
);
CREATE TABLE experiment_conditions (
 id TEXT PRIMARY KEY, experiment_id TEXT NOT NULL REFERENCES experiments(id), name TEXT NOT NULL,
 sequence INTEGER NOT NULL CHECK(sequence>0), configuration_id TEXT NOT NULL REFERENCES configurations(id),
 concurrency INTEGER NOT NULL CHECK(concurrency>0), UNIQUE(experiment_id,sequence), UNIQUE(experiment_id,name)
);
CREATE TABLE runs (
 id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id), name TEXT NOT NULL,
 kind TEXT NOT NULL CHECK(kind IN ('coding','experiment')),
 execution_mode TEXT NOT NULL DEFAULT 'model' CHECK(execution_mode IN ('model','manual')),
 experiment_condition_id TEXT REFERENCES experiment_conditions(id), repetition INTEGER NOT NULL DEFAULT 1 CHECK(repetition>0),
 rerun_of_id TEXT REFERENCES runs(id), concurrency INTEGER NOT NULL CHECK(concurrency>0),
 configuration_snapshot_json TEXT NOT NULL, manifest_asset_id TEXT REFERENCES assets(id),
 state TEXT NOT NULL CHECK(state IN ('draft','queued','preflight','running','pausing','paused','blocked','cancelling','cancelled','completed','completed_with_failures')),
 queued_at TEXT, started_at TEXT, finished_at TEXT, created_at TEXT NOT NULL,
 CHECK((kind='coding' AND experiment_condition_id IS NULL) OR (kind='experiment' AND experiment_condition_id IS NOT NULL))
);
CREATE TABLE run_targets (
 id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id), sequence INTEGER NOT NULL CHECK(sequence>0),
 preparation_id TEXT NOT NULL REFERENCES preparations(id), configuration_id TEXT REFERENCES configurations(id),
 dimension_id TEXT NOT NULL REFERENCES dimensions(id), codebook_version_id TEXT NOT NULL REFERENCES codebook_versions(id),
 UNIQUE(run_id,sequence), UNIQUE(run_id,preparation_id,dimension_id)
);
CREATE TABLE tasks (
 id TEXT PRIMARY KEY, run_target_id TEXT NOT NULL REFERENCES run_targets(id), block_id TEXT NOT NULL REFERENCES blocks(id),
 input_order INTEGER NOT NULL CHECK(input_order>0), input_text_asset_id TEXT REFERENCES assets(id),
 complete_request_asset_id TEXT REFERENCES assets(id), request_sha256 TEXT,
 status TEXT NOT NULL CHECK(status IN ('Pending','Running','Valid','Request Failed','Validation Failed')),
 status_reason TEXT, UNIQUE(run_target_id,block_id), UNIQUE(run_target_id,input_order)
);
CREATE TABLE task_context (
 task_id TEXT NOT NULL REFERENCES tasks(id), block_id TEXT NOT NULL REFERENCES blocks(id),
 position INTEGER NOT NULL CHECK(position<>0), PRIMARY KEY(task_id,position), UNIQUE(task_id,block_id)
);
CREATE TABLE attempts (
 id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id), task_id TEXT REFERENCES tasks(id),
 kind TEXT NOT NULL CHECK(kind IN ('participant','smoke')), smoke_key TEXT,
 number INTEGER NOT NULL CHECK(number>0), session_id TEXT UNIQUE, request_id TEXT,
 runtime_relative_path TEXT NOT NULL UNIQUE, dispatch_at TEXT NOT NULL, started_at TEXT, finished_at TEXT,
 duration_seconds REAL CHECK(duration_seconds>=0), exit_status INTEGER,
 state TEXT NOT NULL CHECK(state IN ('dispatched','running','valid','request_failed','validation_failed','interrupted')),
 raw_response_asset_id TEXT REFERENCES assets(id), events_asset_id TEXT REFERENCES assets(id), diagnostics_asset_id TEXT REFERENCES assets(id),
 effective_model TEXT, effective_reasoning TEXT, effective_service_tier TEXT,
 input_tokens INTEGER CHECK(input_tokens>=0), cached_input_tokens INTEGER CHECK(cached_input_tokens>=0),
 output_tokens INTEGER CHECK(output_tokens>=0), reasoning_tokens INTEGER CHECK(reasoning_tokens>=0),
 cost_amount REAL CHECK(cost_amount>=0), currency TEXT, error_kind TEXT, error_details TEXT,
 UNIQUE(task_id,number), CHECK((kind='participant' AND task_id IS NOT NULL AND smoke_key IS NULL) OR (kind='smoke' AND task_id IS NULL AND smoke_key IS NOT NULL)),
 CHECK(input_tokens IS NULL OR cached_input_tokens IS NULL OR cached_input_tokens<=input_tokens),
 CHECK(output_tokens IS NULL OR reasoning_tokens IS NULL OR reasoning_tokens<=output_tokens)
);
CREATE TABLE assessments (
 id TEXT PRIMARY KEY, task_id TEXT NOT NULL REFERENCES tasks(id), attempt_id TEXT UNIQUE REFERENCES attempts(id),
 origin TEXT NOT NULL CHECK(origin IN ('model','manual','revision')), parent_assessment_id TEXT REFERENCES assessments(id),
 outcome TEXT NOT NULL CHECK(outcome IN ('Codes Assigned','No Applicable Code','Insufficient Evidence')),
 author TEXT, change_reason TEXT, created_at TEXT NOT NULL,
 CHECK((origin='model' AND attempt_id IS NOT NULL AND parent_assessment_id IS NULL) OR
       (origin='manual' AND attempt_id IS NULL AND parent_assessment_id IS NULL) OR
       (origin='revision' AND attempt_id IS NULL AND parent_assessment_id IS NOT NULL))
);
CREATE UNIQUE INDEX one_model_assessment_per_task ON assessments(task_id) WHERE origin='model';
CREATE TABLE assignments (
 id TEXT PRIMARY KEY, assessment_id TEXT NOT NULL REFERENCES assessments(id), ordinal INTEGER NOT NULL CHECK(ordinal>0),
 code_id TEXT NOT NULL REFERENCES codes(id), UNIQUE(assessment_id,ordinal)
);
CREATE TABLE assignment_sentences (
 assignment_id TEXT NOT NULL REFERENCES assignments(id), sentence_id TEXT NOT NULL REFERENCES sentences(id),
 ordinal INTEGER NOT NULL CHECK(ordinal>0), PRIMARY KEY(assignment_id,ordinal), UNIQUE(assignment_id,sentence_id)
);
CREATE TABLE task_selections (
 task_id TEXT PRIMARY KEY REFERENCES tasks(id), assessment_id TEXT NOT NULL UNIQUE REFERENCES assessments(id),
 selected_at TEXT NOT NULL, selected_by TEXT NOT NULL
);
CREATE TABLE result_selections (
 project_id TEXT NOT NULL REFERENCES projects(id), transcript_id TEXT NOT NULL REFERENCES transcripts(id),
 dimension_id TEXT NOT NULL REFERENCES dimensions(id), run_target_id TEXT NOT NULL REFERENCES run_targets(id),
 selected_at TEXT NOT NULL, selected_by TEXT NOT NULL,
 PRIMARY KEY(project_id,transcript_id,dimension_id)
);
CREATE TABLE annotations (
 id TEXT PRIMARY KEY, task_id TEXT NOT NULL REFERENCES tasks(id), assessment_id TEXT REFERENCES assessments(id),
 assignment_id TEXT REFERENCES assignments(id), parent_annotation_id TEXT REFERENCES annotations(id),
 kind TEXT NOT NULL CHECK(kind IN ('note','flag','unflag')), body TEXT, author TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE events (
 sequence INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT REFERENCES runs(id), attempt_id TEXT REFERENCES attempts(id),
 kind TEXT NOT NULL, occurred_at TEXT NOT NULL, payload_json TEXT NOT NULL
);
CREATE TABLE exports (
 id TEXT PRIMARY KEY, contract_version TEXT NOT NULL, scope_json TEXT NOT NULL, selection_snapshot_json TEXT NOT NULL,
 metadata_snapshot_asset_id TEXT NOT NULL REFERENCES assets(id), manifest_asset_id TEXT NOT NULL REFERENCES assets(id),
 destination_bookmark_key TEXT, created_at TEXT NOT NULL
);
CREATE INDEX tasks_status_order ON tasks(status,run_target_id,input_order);
CREATE INDEX blocks_in_preparation ON blocks(preparation_id,sequence);
CREATE INDEX sessions_by_date ON sessions(occurred_on);
CREATE INDEX attempts_by_run_time ON attempts(run_id,started_at);
CREATE INDEX assessments_by_task ON assessments(task_id,created_at);

-- Additive research-record schema 2.
ALTER TABLE organizations ADD COLUMN organization_type TEXT;
ALTER TABLE organizations ADD COLUMN industry TEXT;
ALTER TABLE organizations ADD COLUMN location TEXT;
ALTER TABLE project_people ADD COLUMN id TEXT;
CREATE UNIQUE INDEX project_person_identity ON project_people(id);
CREATE TRIGGER project_person_assign_identity AFTER INSERT ON project_people WHEN NEW.id IS NULL
BEGIN UPDATE project_people SET id=lower(hex(randomblob(16))) WHERE project_id=NEW.project_id AND person_id=NEW.person_id AND role=NEW.role; END;
CREATE TABLE research_fields (
 id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id), target_kind TEXT NOT NULL,
 field_key TEXT NOT NULL, label TEXT NOT NULL, data_type TEXT NOT NULL,
 options_json TEXT NOT NULL DEFAULT '[]', created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
 UNIQUE(project_id,target_kind,field_key),
 CHECK(target_kind IN ('people','organizations','project_people','affiliations','project_organizations')),
 CHECK(data_type IN ('text','number','date','choice','multiple_choice'))
);
CREATE TABLE research_values (
 field_id TEXT NOT NULL REFERENCES research_fields(id), record_id TEXT NOT NULL,
 value_json TEXT NOT NULL, updated_at TEXT NOT NULL, PRIMARY KEY(field_id,record_id)
);

-- Release 3 authoring and multi-dimension condition records.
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
