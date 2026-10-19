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
