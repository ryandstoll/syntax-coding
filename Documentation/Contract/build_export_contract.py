"""Build the versioned export data dictionary; no research data is read."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
T=[]
def table(name,grain,key,columns,optional=False):
    cols=[]
    for item in columns.split():
        pieces=item.split(':'); col=pieces[0]; typ=pieces[1] if len(pieces)>1 else 'text'
        nullable=typ.endswith('?'); typ=typ.rstrip('?')
        cols.append({'name':col,'type':typ,'nullable':nullable})
    T.append({'name':name,'filename':name+'.csv','grain':grain,'primary_key':key.split(), 'optional_audit':optional,'columns':cols})
table('Projects','One referenced research project','project_id','project_id project_code name description:text? external_reference:text?')
table('People','One referenced persistent person','person_id','person_id display_name role:text? external_reference:text? notes:text?')
table('Organizations','One referenced organization','organization_id','organization_id organization_code name external_reference:text? notes:text? organization_type:text? industry:text? location:text?')
table('ProjectPeople','One project/person/role membership','project_id person_id role','project_person_id project_id person_id project_person_code role cohort:text? enrolled_on:date? withdrawn_on:date? notes:text?')
table('ProjectOrganizations','One project/organization/role/time relationship','project_organization_id','project_organization_id project_id organization_id role starts_on:date? ends_on:date?')
table('Affiliations','One dated person/organization relationship','affiliation_id','affiliation_id person_id organization_id role job_title:text? department:text? starts_on:date? ends_on:date? notes:text?')
table('ResearchFields','One project-defined typed research field','research_field_id','research_field_id project_id target_kind field_key label data_type options_json:json')
table('ResearchValues','One supplied research field value for one record','research_field_id record_id','research_field_id record_id project_id person_id:text? organization_id:text? project_person_id:text? affiliation_id:text? project_organization_id:text? value_text:text? value_number:real? value_date:date? value_json:json')
table('ResearchChoices','One selected option of a multiple-choice research value','research_field_id record_id ordinal','research_field_id record_id ordinal:integer choice')
table('Sessions','One referenced interaction','session_id','session_id session_code title session_type_id:text? occurred_on:date? started_at:timestamp? time_zone:text? duration_seconds:real? external_reference:text?')
table('SessionTypes','One session type used by referenced sessions','session_type_id','session_type_id name')
table('ProjectSessions','One research-project/session relationship','project_id session_id','project_id session_id')
table('SessionPeople','One session/person/role relationship','session_id person_id role','session_id person_id role participant_session_number:integer?')
table('Transcripts','One referenced logical transcript','transcript_id','transcript_id session_id transcript_code title source_application:text? source_namespace:text? source_external_id:text?')
table('TranscriptRevisions','One frozen source revision','transcript_revision_id','transcript_revision_id transcript_id revision_number:integer source_asset_sha256 source_content_sha256 source_format import_adapter adapter_version source_modified_at:timestamp? media_sha256:text? source_metadata_json:json')
table('Speakers','One revision-specific speaker','speaker_id','speaker_id transcript_revision_id source_speaker_id:text? label role person_id:text?')
table('Preparations','One immutable preparation','preparation_id','preparation_id transcript_revision_id revision_number:integer source_transcript_id engine_id engine_version engine_sha256 configuration_json:json content_sha256 original_offset_convention:text? imported_prepared:boolean integrity_status created_at:timestamp')
table('Blocks','One prepared source block','block_id','block_id preparation_id block_label sequence:integer speaker_id full_text timestamp_label:text? start_seconds:real? end_seconds:real?')
table('Sentences','One exact focal source sentence span','sentence_id','sentence_id block_id sentence_label sequence:integer full_text start_character:integer end_character:integer')
table('Dimensions','One stable dimension identity','dimension_id','dimension_id dimension_key name description:text?')
table('CodebookVersions','One frozen dimension codebook','codebook_version_id','codebook_version_id dimension_id version content_sha256 created_at:timestamp')
table('Codes','One code in one codebook version','code_id','code_id codebook_version_id code_key sequence:integer label definition inclusion_rules:text? exclusion_rules:text? examples:text?')
table('Prompts','One immutable complete prompt/schema reference','prompt_version_id','prompt_version_id codebook_version_id version prompt_sha256 schema_sha256 assignment_order_json:json compatible_method_json:json')
table('Configurations','One immutable execution configuration','configuration_id','configuration_id name version:integer prompt_version_id provider mechanism requested_model reasoning_effort service_tier:text? method_json:json execution_json:json content_sha256')
table('ConfigurationPresets','One reusable setup identity','preset_id','preset_id name archived_at:timestamp? created_at:timestamp')
table('ConfigurationPresetVersions','One immutable reusable setup version','preset_version_id','preset_version_id preset_id version:integer settings_json:json content_sha256 created_at:timestamp')
table('ConditionConfigurations','One condition/configuration relationship','condition_id configuration_id','condition_id configuration_id sequence:integer')
table('Runs','One ordinary run or experiment condition repetition','run_id','run_id project_id name kind execution_mode experiment_condition_id:text? repetition:integer rerun_of_id:text? concurrency:integer configuration_snapshot_json:json state queued_at:timestamp? started_at:timestamp? finished_at:timestamp?')
table('RunTargets','One run/preparation/dimension condition','run_target_id','run_target_id run_id sequence:integer preparation_id configuration_id:text? dimension_id codebook_version_id')
table('ResultSelections','One chosen target for project/transcript/dimension','project_id transcript_id dimension_id','project_id transcript_id dimension_id run_target_id selected_at:timestamp selected_by')
table('Assessments','One selected valid block/dimension assessment','assessment_id','assessment_id task_id run_id run_target_id transcript_id transcript_revision_id preparation_id block_id focal_block_id speaker_id person_id:text? dimension_id codebook_version_id codebook_version prompt_version_id:text? configuration_id:text? outcome origin parent_assessment_id:text? author:text? change_reason:text? created_at:timestamp assignment_count:integer distinct_code_count:integer full_focal_text')
table('Assignments','One original ordered code/evidence assignment','assignment_id','assignment_id assessment_id ordinal:integer code_id code supporting_text source_sentence_ids_json:json')
table('Evidence','One selected sentence supporting one assignment','assignment_id ordinal','assignment_id ordinal:integer sentence_id source_sentence_id block_id start_character:integer end_character:integer span_ordinal:integer sentence_text')
table('TaskStatus','One requested focal-block/dimension task, including missing work','task_id','task_id run_id run_target_id preparation_id block_id input_order:integer status status_reason:text? attempt_count:integer selected_assessment_id:text? request_sha256:text?')
table('Annotations','One immutable note/flag event for included results','annotation_id','annotation_id task_id assessment_id:text? assignment_id:text? parent_annotation_id:text? kind body:text? author created_at:timestamp')
table('Experiments','One referenced frozen experiment','experiment_id','experiment_id project_id name purpose:text? design_json:json frozen_at:timestamp?',True)
table('ExperimentConditions','One referenced experiment condition','experiment_condition_id','experiment_condition_id experiment_id name sequence:integer configuration_id concurrency:integer',True)
table('Attempts','One participant/smoke attempt; usage remains nullable','attempt_id','attempt_id run_id task_id:text? kind smoke_key:text? number:integer session_id:text? request_id:text? dispatch_at:timestamp started_at:timestamp? finished_at:timestamp? duration_seconds:real? exit_status:integer? state effective_model:text? effective_reasoning:text? effective_service_tier:text? input_tokens:integer? cached_input_tokens:integer? output_tokens:integer? reasoning_tokens:integer? cost_amount:real? currency:text? error_kind:text? error_details:text?',True)
refs={
'ResearchFields':[('project_id','Projects','project_id')],
'ResearchValues':[('research_field_id','ResearchFields','research_field_id'),('project_id','Projects','project_id'),('person_id','People','person_id'),('organization_id','Organizations','organization_id'),('project_person_id','ProjectPeople','project_person_id'),('affiliation_id','Affiliations','affiliation_id'),('project_organization_id','ProjectOrganizations','project_organization_id')],
'ResearchChoices':[('research_field_id','ResearchFields','research_field_id')],
'ProjectPeople':[('project_id','Projects','project_id'),('person_id','People','person_id')],
'ProjectOrganizations':[('project_id','Projects','project_id'),('organization_id','Organizations','organization_id')],
'Affiliations':[('person_id','People','person_id'),('organization_id','Organizations','organization_id')],
'Sessions':[('session_type_id','SessionTypes','session_type_id')],
'ProjectSessions':[('project_id','Projects','project_id'),('session_id','Sessions','session_id')],
'SessionPeople':[('session_id','Sessions','session_id'),('person_id','People','person_id')],
'Transcripts':[('session_id','Sessions','session_id')],
'TranscriptRevisions':[('transcript_id','Transcripts','transcript_id')],
'Speakers':[('transcript_revision_id','TranscriptRevisions','transcript_revision_id'),('person_id','People','person_id')],
'Preparations':[('transcript_revision_id','TranscriptRevisions','transcript_revision_id')],
'Blocks':[('preparation_id','Preparations','preparation_id'),('speaker_id','Speakers','speaker_id')],
'Sentences':[('block_id','Blocks','block_id')],
'CodebookVersions':[('dimension_id','Dimensions','dimension_id')],
'Codes':[('codebook_version_id','CodebookVersions','codebook_version_id')],
'Prompts':[('codebook_version_id','CodebookVersions','codebook_version_id')],
'Configurations':[('prompt_version_id','Prompts','prompt_version_id')],
'ConfigurationPresetVersions':[('preset_id','ConfigurationPresets','preset_id')],
'ConditionConfigurations':[('condition_id','ExperimentConditions','experiment_condition_id'),('configuration_id','Configurations','configuration_id')],
'Runs':[('project_id','Projects','project_id')],
'RunTargets':[('run_id','Runs','run_id'),('preparation_id','Preparations','preparation_id'),('configuration_id','Configurations','configuration_id'),('dimension_id','Dimensions','dimension_id'),('codebook_version_id','CodebookVersions','codebook_version_id')],
'ResultSelections':[('project_id','Projects','project_id'),('transcript_id','Transcripts','transcript_id'),('dimension_id','Dimensions','dimension_id'),('run_target_id','RunTargets','run_target_id')],
'Assessments':[('task_id','TaskStatus','task_id'),('run_id','Runs','run_id'),('run_target_id','RunTargets','run_target_id'),('transcript_id','Transcripts','transcript_id'),('transcript_revision_id','TranscriptRevisions','transcript_revision_id'),('preparation_id','Preparations','preparation_id'),('block_id','Blocks','block_id'),('speaker_id','Speakers','speaker_id'),('person_id','People','person_id'),('dimension_id','Dimensions','dimension_id'),('codebook_version_id','CodebookVersions','codebook_version_id'),('prompt_version_id','Prompts','prompt_version_id'),('configuration_id','Configurations','configuration_id')],
'Assignments':[('assessment_id','Assessments','assessment_id'),('code_id','Codes','code_id')],
'Evidence':[('assignment_id','Assignments','assignment_id'),('sentence_id','Sentences','sentence_id'),('block_id','Blocks','block_id')],
'TaskStatus':[('run_id','Runs','run_id'),('run_target_id','RunTargets','run_target_id'),('preparation_id','Preparations','preparation_id'),('block_id','Blocks','block_id'),('selected_assessment_id','Assessments','assessment_id')],
'Annotations':[('task_id','TaskStatus','task_id')],
'Experiments':[('project_id','Projects','project_id')],
'ExperimentConditions':[('experiment_id','Experiments','experiment_id'),('configuration_id','Configurations','configuration_id')],
'Attempts':[('run_id','Runs','run_id'),('task_id','TaskStatus','task_id')]
}
for t in T:
    t['foreign_keys']=[{'column':a,'table':b,'target_column':c} for a,b,c in refs.get(t['name'],[])]
contract={'contract':'Syntax statistical data package','version':'1.4','selection':'Selected project/transcript/dimension targets and chosen task assessments; explicit run/condition scopes remain separate. Metadata includes all referenced records.','format':{'csv_encoding':'UTF-8 with BOM','csv_records':'CRLF','csv_quoting':'RFC 4180','missing':'Empty CSV field; canonical table JSONL preserves null versus empty string','canonical_companion':'One JSONL per table, exact same rows/fields, preserving full strings and types','xlsx':'Same detailed tables; literal text, no truncation; deterministic sheet parts and keyed exceptions when limits exceeded','sp_ss':'Import.sps generated from explicit types/widths; oversize fields use key-linked external text with limitation report; real roundtrip required'},'default_aggregates':[],'tables':T,'ordering':{'run_targets':'Frozen run-target sequence','Assessments':'Target sequence, canonical task input_order','Assignments':'Assessment order then returned ordinal','Evidence':'Assignment order then source sentence ordinal','TaskStatus':'Target sequence then canonical input_order','metadata':'Stable primary-key order'},'derived_fields':{'People.role':'Current person profile role: participant or guide; null for unresolved legacy profiles. Historical SessionPeople/Speakers roles remain unchanged.','Assessments.assignment_count':'count(Assignments for assessment_id)','Assessments.distinct_code_count':'count(distinct code_id for assessment_id)','Assessments.full_focal_text':'Blocks.full_text without normalization','Assignments.supporting_text':'Exact merged adjacent source spans; LF between nonadjacent spans','Assignments.source_sentence_ids_json':'Ordered array of source sentence labels, not UUIDs','Evidence.span_ordinal':'Increment when selected sentences cease to be adjacent in source sequence','TaskStatus.attempt_count':'Participant attempts only; exclude smoke'},'closure_rules':['Include all referenced codebook, prompt, configuration, source, speaker, session and research records','If an experiment run is included, Experiments and ExperimentConditions become required','Original ancestors of selected revisions are retained as provenance in audit assets; parent IDs need not point to another selected assessment row','TaskStatus includes all tasks in selected targets, even when assessments do not exist','TaskStatus.selected_assessment_id is set only when that assessment is included in this export scope','ResultSelections contains actual selected targets in scope; an explicit historical export need not invent selection rows','Notes/flags never filter outcomes automatically','No join against multi-valued affiliations or organization roles may multiply assessment/assignment rows'],'manifest_required':['export_id','contract_version','exporter_version','created_at','scope','selection_snapshot','metadata_snapshot_sha256','canonical_order','counts_by_table','task_status_counts','source_hashes','request_hashes','configuration_hashes','file_sha256','limitations','text_and_sheet_exceptions']}
(ROOT/'Export Contract.json').write_text(json.dumps(contract,indent=2)+'\n')
print(f'Wrote {len(T)} detailed export table definitions; no aggregate tables.')
