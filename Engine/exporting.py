"""Relational data export with exact evidence, typed Excel and canonical JSONL."""
from pathlib import Path
import csv,io,json,math,os,shutil,time
from common import now,uid,canonical,digest,atomic,require,spans_text
from results import listing,detail,selected_where,BASE
ROOT=Path(__file__).resolve().parent
MAP={'ConfigurationPresets':('configuration_presets','preset_id'),'ConfigurationPresetVersions':('configuration_preset_versions','preset_version_id'),'ConditionConfigurations':('experiment_condition_configurations',None),'ResearchFields':('research_fields','research_field_id'),'ResearchValues':('research_values',None),'ResearchChoices':('research_choices',None),'Projects':('projects','project_id'),'People':('people','person_id'),'Organizations':('organizations','organization_id'),'ProjectPeople':('project_people','project_person_id'),'ProjectOrganizations':('project_organizations','project_organization_id'),'Affiliations':('affiliations','affiliation_id'),'Sessions':('sessions','session_id'),'SessionTypes':('session_types','session_type_id'),'ProjectSessions':('project_sessions',None),'SessionPeople':('session_people',None),'Transcripts':('transcripts','transcript_id'),'TranscriptRevisions':('transcript_revisions','transcript_revision_id'),'Speakers':('speakers','speaker_id'),'Preparations':('preparations','preparation_id'),'Blocks':('blocks','block_id'),'Sentences':('sentences','sentence_id'),'Dimensions':('dimensions','dimension_id'),'CodebookVersions':('codebook_versions','codebook_version_id'),'Codes':('codes','code_id'),'Prompts':('prompt_versions','prompt_version_id'),'Configurations':('configurations','configuration_id'),'Runs':('runs','run_id'),'RunTargets':('run_targets','run_target_id'),'ResultSelections':('result_selections',None),'Annotations':('annotations','annotation_id'),'Experiments':('experiments','experiment_id'),'ExperimentConditions':('experiment_conditions','experiment_condition_id'),'Attempts':('attempts','attempt_id')}
def collect(repo,filters):
    # Task-first scope includes failures and requests without an assessment.
    conditions=[];args=[]
    if filters.get('run_id'):conditions.append('r.id=?');args.append(filters['run_id'])
    else:conditions.append('EXISTS(SELECT 1 FROM result_selections rs WHERE rs.run_target_id=rt.id AND rs.project_id=r.project_id)')
    for key,col in [('project_id','r.project_id'),('person_id','sp.person_id'),('session_id','tx.session_id'),('dimension_id','rt.dimension_id')]:
        if filters.get(key):conditions.append(col+'=?');args.append(filters[key])
    if filters.get('code_id'):conditions.append('EXISTS(SELECT 1 FROM task_selections pick JOIN assignments code_match ON code_match.assessment_id=pick.assessment_id WHERE pick.task_id=t.id AND code_match.code_id=?)');args.append(filters['code_id'])
    if filters.get('query'):conditions.append('(b.full_text LIKE ? OR tx.title LIKE ?)');args.extend(['%'+filters['query']+'%']*2)
    tasks=repo.rows('''SELECT t.*,rt.run_id FROM tasks t JOIN run_targets rt ON rt.id=t.run_target_id JOIN runs r ON r.id=rt.run_id JOIN blocks b ON b.id=t.block_id JOIN speakers sp ON sp.id=b.speaker_id JOIN preparations p ON p.id=rt.preparation_id JOIN transcript_revisions tr ON tr.id=p.transcript_revision_id JOIN transcripts tx ON tx.id=tr.transcript_id WHERE '''+' AND '.join(conditions)+' ORDER BY r.created_at,rt.sequence,t.input_order',args)
    sets={};output={};assignments=[];evidence=[];assessments=[];status=[]
    def rows(table,key,values):
        values=list(dict.fromkeys(v for v in values if v is not None))
        if not values:return []
        # Chunk SQLite parameters for large longitudinal datasets.
        data=[]
        for start in range(0,len(values),500):
            part=values[start:start+500];data+=repo.rows(f'SELECT * FROM {table} WHERE {key} IN ({",".join("?" for _ in part)})',part)
        return data
    sets['run_targets']=rows('run_targets','id',[t['run_target_id'] for t in tasks]);sets['runs']=rows('runs','id',[t['run_id'] for t in tasks])
    sets['preparations']=rows('preparations','id',[t['preparation_id'] for t in sets['run_targets']]);sets['transcript_revisions']=rows('transcript_revisions','id',[p['transcript_revision_id'] for p in sets['preparations']]);sets['transcripts']=rows('transcripts','id',[r['transcript_id'] for r in sets['transcript_revisions']]);sets['sessions']=rows('sessions','id',[t['session_id'] for t in sets['transcripts']]);sets['session_people']=rows('session_people','session_id',[s['id'] for s in sets['sessions']]);sets['projects']=rows('projects','id',[r['project_id'] for r in sets['runs']]);sets['speakers']=rows('speakers','transcript_revision_id',[v['id'] for v in sets['transcript_revisions']]);sets['people']=rows('people','id',[s['person_id'] for s in sets['session_people']]+[s['person_id'] for s in sets['speakers']]);sets['affiliations']=rows('affiliations','person_id',[p['id'] for p in sets['people']]);sets['project_organizations']=rows('project_organizations','project_id',[p['id'] for p in sets['projects']]);sets['organizations']=rows('organizations','id',[a['organization_id'] for a in sets['affiliations']+sets['project_organizations']]);sets['project_people']=[p for p in rows('project_people','project_id',[p['id'] for p in sets['projects']]) if p['person_id'] in {p['id'] for p in sets['people']}];sets['project_sessions']=[p for p in rows('project_sessions','project_id',[p['id'] for p in sets['projects']]) if p['session_id'] in {s['id'] for s in sets['sessions']}];sets['session_types']=rows('session_types','id',[s['session_type_id'] for s in sets['sessions']]);sets['blocks']=rows('blocks','preparation_id',[p['id'] for p in sets['preparations']]);sets['sentences']=rows('sentences','block_id',[b['id'] for b in sets['blocks']]);sets['dimensions']=rows('dimensions','id',[t['dimension_id'] for t in sets['run_targets']]);sets['codebook_versions']=rows('codebook_versions','id',[t['codebook_version_id'] for t in sets['run_targets']]);sets['codes']=rows('codes','codebook_version_id',[c['id'] for c in sets['codebook_versions']]);sets['configurations']=rows('configurations','id',[t['configuration_id'] for t in sets['run_targets']]);sets['prompt_versions']=rows('prompt_versions','id',[c['prompt_version_id'] for c in sets['configurations']]);sets['result_selections']=[s for s in rows('result_selections','run_target_id',[t['id'] for t in sets['run_targets']]) if s['project_id'] in {p['id'] for p in sets['projects']}];sets['annotations']=rows('annotations','task_id',[t['id'] for t in tasks]);sets['attempts']=rows('attempts','run_id',[r['id'] for r in sets['runs']]);sets['experiment_conditions']=rows('experiment_conditions','id',[r['experiment_condition_id'] for r in sets['runs']]);sets['experiments']=rows('experiments','id',[c['experiment_id'] for c in sets['experiment_conditions']])
    # Close references for multi-dimension conditions and reused setup versions.
    sets['experiment_condition_configurations']=rows('experiment_condition_configurations','condition_id',[c['id'] for c in sets['experiment_conditions']])
    sets['configurations']=rows('configurations','id',[c['id'] for c in sets['configurations']]+[c['configuration_id'] for c in sets['experiment_condition_configurations']]+[c['configuration_id'] for c in sets['experiment_conditions']])
    sets['prompt_versions']=rows('prompt_versions','id',[c['prompt_version_id'] for c in sets['configurations']])
    sets['codebook_versions']=rows('codebook_versions','id',[c['id'] for c in sets['codebook_versions']]+[p['codebook_version_id'] for p in sets['prompt_versions']])
    sets['dimensions']=rows('dimensions','id',[c['dimension_id'] for c in sets['codebook_versions']])
    sets['codes']=rows('codes','codebook_version_id',[c['id'] for c in sets['codebook_versions']])
    preset_ids=[json.loads(run['configuration_snapshot_json']).get('based_on_preset_version_id') for run in sets['runs']]
    sets['configuration_preset_versions']=rows('configuration_preset_versions','id',preset_ids)
    sets['configuration_presets']=rows('configuration_presets','id',[v['preset_id'] for v in sets['configuration_preset_versions']])
    add_research_values(repo,sets)
    idx={k:{r.get('id'):r for r in v} for k,v in sets.items()}
    for t in tasks:
        selected=repo.one('SELECT assessment_id FROM task_selections WHERE task_id=?',(t['id'],));aid=selected['assessment_id'] if selected else None
        status.append({'task_id':t['id'],'run_id':t['run_id'],'run_target_id':t['run_target_id'],'preparation_id':idx['run_targets'][t['run_target_id']]['preparation_id'],'block_id':t['block_id'],'input_order':t['input_order'],'status':t['status'],'status_reason':t['status_reason'],'attempt_count':repo.one('SELECT count(*) n FROM attempts WHERE task_id=?',(t['id'],))['n'],'selected_assessment_id':aid,'request_sha256':t['request_sha256']})
        if not aid:continue
        d=detail(repo,aid);a=d['assessment'];rt=idx['run_targets'][t['run_target_id']];p=idx['preparations'][rt['preparation_id']];tr=idx['transcript_revisions'][p['transcript_revision_id']];b=idx['blocks'][t['block_id']];sp=idx['speakers'][b['speaker_id']];cb=idx['codebook_versions'][rt['codebook_version_id']];cfg=idx['configurations'].get(rt['configuration_id'])
        assessments.append({'assessment_id':aid,'task_id':t['id'],'run_id':t['run_id'],'run_target_id':rt['id'],'transcript_id':tr['transcript_id'],'transcript_revision_id':tr['id'],'preparation_id':p['id'],'block_id':b['id'],'focal_block_id':b['block_label'],'speaker_id':sp['id'],'person_id':sp['person_id'],'dimension_id':rt['dimension_id'],'codebook_version_id':cb['id'],'codebook_version':cb['version'],'prompt_version_id':cfg['prompt_version_id'] if cfg else None,'configuration_id':rt['configuration_id'],'outcome':a['outcome'],'origin':a['origin'],'parent_assessment_id':a['parent_assessment_id'],'author':a['author'],'change_reason':a['change_reason'],'created_at':a['created_at'],'assignment_count':len(d['assignments']),'distinct_code_count':len({x['code_id'] for x in d['assignments']}),'full_focal_text':b['full_text']})
        for x in d['assignments']:
            assignments.append({'assignment_id':x['id'],'assessment_id':aid,'ordinal':x['ordinal'],'code_id':x['code_id'],'code':x['code_key'],'supporting_text':x['supporting_text'],'source_sentence_ids_json':canonical([s['sentence_label'] for s in x['sentences']])})
            span=0;previous=-2
            for i,s in enumerate(x['sentences'],1):
                if s['sequence']!=previous+1:span+=1
                previous=s['sequence'];evidence.append({'assignment_id':x['id'],'ordinal':i,'sentence_id':s['id'],'source_sentence_id':s['sentence_label'],'block_id':s['block_id'],'start_character':s['start_character'],'end_character':s['end_character'],'span_ordinal':span,'sentence_text':s['full_text']})
    for run in sets['runs']:
        owner=repo.one('SELECT device_id,device_name FROM run_ownership WHERE run_id=?',(run['id'],))
        require(owner,'Run is missing its originating Mac.');run.update(owner_device_id=owner['device_id'],owner_device_name=owner['device_name'])
    return shape(sets,{'Assessments':assessments,'Assignments':assignments,'Evidence':evidence,'TaskStatus':status})

def shape(sets,special=None,research_only=False):
    special=special or {};output={}
    contract=json.loads((ROOT/'export_contract.json').read_text())
    if research_only:contract['tables']=[t for t in contract['tables'] if t['name'] in RESEARCH_TABLES]
    for table in contract['tables']:
        name=table['name']
        if name in ['Assessments','Assignments','Evidence','TaskStatus']:values=special.get(name,[])
        else:
            source,id_column=MAP[name];values=[]
            for original in sets.get(source,[]):
                value=dict(original)
                if id_column:value[id_column]=original['id']
                if name=='TranscriptRevisions':value['source_asset_sha256']=original['source_asset_id']
                values.append(value)
            values.sort(key=lambda x:tuple(str(x.get(k,'')) for k in table['primary_key']))
        final=[]
        for row in values:
            value={c['name']:row.get(c['name']) for c in table['columns']}
            for c in table['columns']:require(c['nullable'] or value[c['name']] is not None,'Missing required export value: '+name+'.'+c['name'])
            final.append(value)
        output[name]=final
    return contract,output


RESEARCH_TABLES={'Projects','People','Organizations','ProjectPeople','ProjectOrganizations','Affiliations','Sessions','SessionTypes','ProjectSessions','SessionPeople','ResearchFields','ResearchValues','ResearchChoices'}

def add_research_values(repo,sets):
    projects={r['id'] for r in sets.get('projects',[])}
    definitions=[r for r in repo.rows('SELECT * FROM research_fields') if r['project_id'] in projects]
    targets={kind:{r['id']:r for r in sets.get(kind,[])} for kind in ['people','organizations','project_people','project_organizations','affiliations']}
    fields={r['id']:r for r in definitions};values=[];choices=[]
    for original in repo.rows('SELECT * FROM research_values ORDER BY field_id,record_id'):
        definition=fields.get(original['field_id'])
        if not definition:continue
        kind=definition['target_kind'];record=targets[kind].get(original['record_id'])
        if not record:continue
        value=json.loads(original['value_json']);typ=definition['data_type']
        row={'research_field_id':definition['id'],'project_id':definition['project_id'],'record_id':original['record_id'],'value_json':original['value_json'],
             'person_id':record['id'] if kind=='people' else record.get('person_id'),
             'organization_id':record['id'] if kind=='organizations' else record.get('organization_id'),
             'project_person_id':record['id'] if kind=='project_people' else None,
             'affiliation_id':record['id'] if kind=='affiliations' else None,
             'project_organization_id':record['id'] if kind=='project_organizations' else None,
             'value_text':value if typ in ('text','choice') else None,'value_number':value if typ=='number' else None,'value_date':value if typ=='date' else None}
        values.append(row)
        if typ=='multiple_choice':
            choices.extend({'research_field_id':definition['id'],'record_id':original['record_id'],'ordinal':i,'choice':choice} for i,choice in enumerate(value,1))
    sets.update(research_fields=definitions,research_values=values,research_choices=choices)

def collect_research(repo,project_id=None):
    sets={};sets['projects']=repo.rows('SELECT * FROM projects'+(' WHERE id=?' if project_id else ''),(project_id,) if project_id else ())
    ids={r['id'] for r in sets['projects']}
    for name in ['project_people','project_organizations','project_sessions']:
        sets[name]=[r for r in repo.rows('SELECT * FROM '+name) if r['project_id'] in ids]
    session_ids={r['session_id'] for r in sets['project_sessions']}
    sets['sessions']=[r for r in repo.rows('SELECT * FROM sessions') if not project_id or r['id'] in session_ids]
    session_ids={r['id'] for r in sets['sessions']}
    sets['session_people']=[r for r in repo.rows('SELECT * FROM session_people') if r['session_id'] in session_ids]
    people={r['person_id'] for r in sets['project_people']+sets['session_people']}
    sets['people']=[r for r in repo.rows('SELECT * FROM people') if not project_id or r['id'] in people]
    people={r['id'] for r in sets['people']}
    sets['affiliations']=[r for r in repo.rows('SELECT * FROM affiliations') if r['person_id'] in people]
    orgs={r['organization_id'] for r in sets['affiliations']+sets['project_organizations']}
    sets['organizations']=[r for r in repo.rows('SELECT * FROM organizations') if not project_id or r['id'] in orgs]
    types={r['session_type_id'] for r in sets['sessions']}
    sets['session_types']=[r for r in repo.rows('SELECT * FROM session_types') if r['id'] in types]
    add_research_values(repo,sets)
    return shape(sets,research_only=True)

def export(repo,request):
    import openpyxl
    from openpyxl.styles import Alignment,Font,PatternFill
    start=time.monotonic();filters=request.get('filters',{});research_only=request.get('kind')=='research';contract,tables=collect_research(repo,filters.get('project_id')) if research_only else collect(repo,filters);destination=Path(request['destination']).expanduser().resolve()
    require(not destination.exists(),'Choose a new export folder; existing exports are never overwritten.')
    eid=uid();staging=repo.root/'Staging'/('export-'+eid);staging.mkdir();exceptions=[];limits=[]
    workbook=openpyxl.Workbook();workbook.remove(workbook.active);spss=['* Syntax data package 1.1. UTF-8. Review the export manifest for limitations.','SET UNICODE=ON.']
    try:
        for table in contract['tables']:
            name=table['name'];records=tables[name]
            if table['optional_audit'] and not records:continue
            columns=table['columns'];keys=[c['name'] for c in columns]
            atomic(staging/(name+'.jsonl'),''.join(canonical(row)+'\n' for row in records))
            with (staging/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
                writer=csv.writer(f,lineterminator='\r\n');writer.writerow(keys)
                for row in records:writer.writerow([row[k] for k in keys])
            # SPSS uses actual byte widths; oversized text stays in the canonical companion.
            variables=[]
            for c in columns:
                if c['type'] in ['integer','real','boolean']:fmt='F20.6' if c['type']=='real' else 'F20.0'
                else:
                    width=max([len(str(row[c['name']]).encode('utf-8')) for row in records if row[c['name']] is not None]+[1]);fmt='A'+str(min(width,32767))
                    if width>32767:limits.append({'table':name,'column':c['name'],'reason':'SPSS string width exceeds 32767 bytes; use keyed canonical JSONL. Import syntax excludes this table to avoid truncation.'})
                variables.append(c['name']+' '+fmt)
            if not any(x['table']==name for x in limits):spss+=['GET DATA /TYPE=TXT'," /FILE='"+name+".csv'",' /ENCODING=\'UTF8\' /ARRANGEMENT=DELIMITED /DELCASE=LINE /DELIMITERS="," /QUALIFIER=\'"\' /FIRSTCASE=2', ' /VARIABLES=\n '+ '\n '.join(variables)+'.','DATASET NAME '+name+'.']
            for part,start_row in enumerate(range(0,max(1,len(records)),1048575),1):
                title=name if len(records)<=1048575 else name[:25]+'_'+str(part);ws=workbook.create_sheet(title);ws.append(keys)
                for row_index,row in enumerate(records[start_row:start_row+1048575],2):
                    for col_index,c in enumerate(columns,1):
                        value=row[c['name']];cell=ws.cell(row_index,col_index)
                        if isinstance(value,str):
                            bad=len(value)>32767 or any(ord(ch)<32 and ch not in '\t\n\r' for ch in value)
                            if bad:exceptions.append({'table':name,'record_key':{k:row[k] for k in table['primary_key']},'sheet':title,'cell':cell.coordinate,'column':c['name'],'canonical_file':name+'.jsonl'});value='[Full value preserved in '+name+'.jsonl]'
                            cell.value=value;cell.data_type='s';cell.number_format='@'
                        else:cell.value=value
                        cell.alignment=Alignment(vertical='top',wrap_text=True)
                for cell in ws[1]:cell.font=Font(name='Arial',bold=True,color='000000');cell.fill=PatternFill('solid',fgColor='D2F05A')
                ws.freeze_panes='A2';ws.auto_filter.ref=ws.dimensions
                for i,k in enumerate(keys,1):ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width=55 if any(t in k for t in ['text','definition','json']) else 25
        workbook_name='Research Records.xlsx' if research_only else 'Results.xlsx'
        workbook.save(staging/workbook_name);workbook.close()
        # Read actual saved cells. Canonical companions cover every Excel exception.
        checked=openpyxl.load_workbook(staging/workbook_name,data_only=False)
        for ws in checked:
            for row in ws.iter_rows():require(all(c.data_type!='f' for c in row),'Export unexpectedly contains a formula.')
        checked.close()
        atomic(staging/'Data Dictionary.json',json.dumps(contract,ensure_ascii=False,indent=2)+'\n');atomic(staging/'Import.sps','\n'.join(spss)+'\n');atomic(staging/'Excel Exceptions.json',canonical(exceptions))
        limitation_notes=['SPSS syntax has not been roundtrip-tested in an installed SPSS application; quoted multiline source text requires verification. Canonical JSONL preserves every full value.']+limits
        if not research_only:
            import pricing
            estimates=pricing.export_estimates(repo,[r['run_id'] for r in tables.get('Runs',[])])
            atomic(staging/'API Cost Estimates.jsonl',''.join(canonical(v)+'\n' for v in estimates))
        selection=tables.get('ResultSelections',[]);counts={k:len(v) for k,v in tables.items()};files={p.name:digest(p.read_bytes()) for p in staging.iterdir() if p.is_file()}
        manifest={'environment':{'kind':os.environ.get('SYNTAX_APP_ENVIRONMENT','production'),'simulated':os.environ.get('SYNTAX_SIMULATED_CODING')=='1'},'export_id':eid,'application':'Syntax','contract_version':contract['version'],'exporter_version':'0.2.0','package_kind':'research' if research_only else 'coding','created_at':now(),'scope':filters,'selection_snapshot':selection,'counts_by_table':counts,'task_status_counts':{s:sum(t['status']==s for t in tables.get('TaskStatus',[])) for s in ['Pending','Running','Valid','Request Failed','Validation Failed']},'file_sha256':files,'limitations':limitation_notes,'text_and_sheet_exceptions':exceptions,'elapsed_seconds':time.monotonic()-start}
        manifest.update(metadata_snapshot_sha256=digest(canonical(tables).encode('utf-8')),canonical_order=contract['ordering'],
            source_hashes={r['transcript_revision_id']:r['source_content_sha256'] for r in tables.get('TranscriptRevisions',[])},
            request_hashes={r['task_id']:r['request_sha256'] for r in tables.get('TaskStatus',[]) if r.get('request_sha256')},
            configuration_hashes={r['configuration_id']:r['content_sha256'] for r in tables.get('Configurations',[])})
        atomic(staging/'Export Manifest.json',json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
        # Commit published export and its provenance after the full staging package verifies.
        destination.parent.mkdir(parents=True,exist_ok=True);pending_destination=destination.with_name('.'+destination.name+'.'+eid+'.staging');shutil.copytree(staging,pending_destination)
        require(all(digest((pending_destination/k).read_bytes())==h for k,h in files.items()),'Published export verification failed.');require(not destination.exists(),'Export destination already exists.');pending_destination.rename(destination)
        with repo.transaction():repo.insert('exports',id=eid,contract_version=contract['version'],scope_json=canonical(filters),selection_snapshot_json=canonical(selection),metadata_snapshot_asset_id=repo.asset(canonical(tables)),manifest_asset_id=repo.asset(canonical(manifest)),created_at=now())
        shutil.rmtree(staging)
        return {'path':str(destination),'assessments':counts.get('Assessments',0),'assignments':counts.get('Assignments',0),'people':counts.get('People',0),'organizations':counts.get('Organizations',0),'exceptions':len(exceptions),'limitations':limitation_notes}
    except BaseException:
        # Preserve staging for diagnostics; never overwrite or repair an existing export.
        raise
