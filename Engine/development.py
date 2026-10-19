"""Fictional persistent workspace and deterministic transport. No model requests."""
import asyncio,json,os
from pathlib import Path
from common import atomic,canonical,uid,require

def isolated():return os.environ.get('SYNTAX_APP_ENVIRONMENT') in ['development','test']
def simulated():return isolated() and os.environ.get('SYNTAX_SIMULATED_CODING','1')=='1'
def root():return Path(os.environ['SYNTAX_WORKSPACE_ROOT']).expanduser().resolve()
def safe_path(path,managed=False):
    if not isolated():return
    candidate=Path(path).expanduser().resolve();own=root()
    production=Path.home()/'Library/Application Support/Syntax'
    for forbidden in [production,Path('/Applications/Syntax.app')]+[Path(p) for p in json.loads(os.environ.get('SYNTAX_PROTECTED_LIBRARIES','[]'))]:
        f=forbidden.resolve()
        require(candidate!=f and not candidate.is_relative_to(f),'Development/QA cannot access production Syntax data or the installed app.')
    if managed:require(candidate.is_relative_to(own),'Development/QA libraries must stay inside their workspace.')
    if not candidate.is_relative_to(own):
        for p in [candidate,*candidate.parents]:
            require(p.suffix!='.syntaxlibrary' and not (p/'Research.sqlite').exists(),'Use a disposable library inside the development/QA workspace.')
    # Inspect selected directories for aliases before an importer/backup can follow them.
    if candidate.is_dir():
        for base,dirs,files in os.walk(candidate,followlinks=False):
            for name in dirs+files:
                item=Path(base)/name
                if item.is_symlink():
                    target=item.resolve();require(target.is_relative_to(candidate),'Selected folder contains an external symbolic link.')

def guard(method,params):
    if not isolated():return
    if method.startswith('sync_') and method not in ['sync_status']:
        raise ValueError('Cloud connections are disabled in development and QA.')
    managed=method in ['library_open','library_create','library_move','library_restore']
    for key in ['path','source','destination','backup_destination']:
        value=params.get(key)
        if isinstance(value,str) and value:safe_path(value,managed=managed)
    if method=='storage_configure' and params.get('backup_destination'):safe_path(params['backup_destination'])

class Simulation:
    def __init__(self,repo):self.repo=repo
    async def __call__(self,text,task,key):
        from planning import task_data
        scenario=self.repo.setting('development_scenario','normal')
        await asyncio.sleep(1.5 if scenario=='slow' else 0.12)
        if key:obj=json.loads(text.split('\n',1)[1])
        else:
            if task['input_order']==1 and scenario=='request_failure':raise ConnectionError('Simulated development connection failure; no service called.')
            if task['input_order']==1 and scenario=='invalid_response':return {'raw':'deliberately invalid simulated JSON','session_id':uid(),'usage':{}}
            data=task_data(self.repo,task['id']);codes=data['codes'];sentences=data['sentences']
            assignments=[]
            if task['input_order']%3==1 and codes and sentences:
                assignments=[{'code':codes[0]['code_key'],'source_sentence_ids':[sentences[0]['sentence_label']]}]
            obj=data['expected']|{'outcome':'Codes Assigned' if assignments else 'No Applicable Code','assignments':assignments}
        return {'raw':canonical(obj),'session_id':uid(),'usage':{},'diagnostics':'SIMULATED DEVELOPMENT OUTPUT. No model called. Token/cost measurements unavailable.'}

def runner(repo,notify):
    from execution import Runner
    return Runner(repo,notify,transport=Simulation(repo) if simulated() else None)

def seed(repo):
    if not isolated():return
    marker=repo.root/'Development Workspace.json'
    if marker.exists():
        require(json.loads(marker.read_text())=={'format':1,'purpose':'syntax-fictional-development'},'Unrecognized development workspace marker.');return
    if repo.one('SELECT id FROM projects LIMIT 1'):return # Explicit test libraries keep their existing fixtures.
    import research,codebooks,importing,planning,configurations
    project=research.save_record(repo,'projects',{'name':'Fictional study','project_code':'DEV'})['id']
    guide=research.save_record(repo,'people',{'display_name':'Morgan — fictional guide','role':'guide'})['id']
    research.save_record(repo,'organizations',{'name':'Fictional Research Cooperative'})
    prompts=[]
    for dim,name in [('EX','Example choices'),('REF','Example reflection')]:
        prompt=f'Master prompt version: {dim}-1-P1\nDimension ID: {dim}\nCodebook version: {dim}-1\nContext policy: preceding=1; following=0\nCoding contract: syntax-assessment-v2\n\nFictional development codebook; not a research instrument.\ncode must be one of:\n- EXAMPLE\n\nSort assignments by:\n1. Their earliest supporting sentence.\n2. The code order listed above.\n3. Their remaining supporting sentence IDs in source order.\n'
        book=codebooks.save(repo,{'dimension_key':dim,'name':name,'codebook_version':dim+'-1','prompt_version':dim+'-1-P1','master_prompt':prompt,'codes':[{'key':'EXAMPLE','label':'Example','definition':'Fictional development fixture.'}],'ordering':'source-code-remainder'})
        research.permit(repo,project,book['codebook_version_id']);prompts.append(book['prompt_version_id'])
    preparations=[]
    for person_name in ['Alex','Sam']:
        person=research.save_record(repo,'people',{'display_name':person_name+' — fictional participant'})['id']
        for session in [1,2]:
            source=repo.root/'Imports'/f'{person_name}-{session}.verbatim';source.mkdir(parents=True)
            record={'schemaVersion':1,'id':uid(),'title':f'{person_name} · Fictional session {session}','sourceHash':__import__('hashlib').sha256(str(source.name).encode()).hexdigest(),'speakers':[{'id':'G','name':'Morgan','role':'Interviewer'},{'id':'P','name':person_name,'role':'Participant'}],'segments':[],'metadata':{}}
            for i in range(12):record['segments'].append({'id':'SEG'+str(i),'turnID':'TURN'+str(i),'speakerID':'P' if i%2 else 'G','text':'I compared the fictional options. I chose a next step. This passage is invented for interface testing.' if i%2 else 'What happened in this fictional example?','start':i*10,'end':i*10+9})
            atomic(source/'Project.json',canonical(record))
            imported=importing.import_transcript(repo,{'path':str(source),'project_id':project,'session_title':record['title'],'speakers':{'G':{'role':'guide','person_id':guide},'P':{'role':'participant','person_id':person}},'confirmed_content':True})
            preparations.append(imported['preparation_id'])
    settings={'project_id':project,'preparation_ids':preparations,'prompt_ids':prompts,'model':'gpt-6.1-sol','reasoning':'high','concurrency':8,'preceding':1,'following':0}
    configurations.save(repo,settings|{'name':'Fictional standard setup'})
    planning.freeze(repo,settings|{'name':'Fictional batch · Simulated coding'})
    planning.experiments(repo,{'name':'Fictional reasoning comparison','purpose':'Simulated interface fixture; no scientific comparison.','project_id':project,'preparation_ids':preparations[:1],'conditions':[settings|{'name':'High'},settings|{'name':'Low','reasoning':'low'}],'repetitions':1})
    atomic(marker,canonical({'format':1,'purpose':'syntax-fictional-development'}))
