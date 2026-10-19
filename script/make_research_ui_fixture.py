"""Separate synthetic library for testing the research editing UI; no model calls."""
import sys,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'Engine'),str(ROOT/'Tests/EngineTests')]
from test_pipeline import Fixture
from common import uid
import research
folder=ROOT/'Verification'/('Research UI '+uid()[:8]);f=Fixture(folder)
f.repo.db.execute("UPDATE projects SET name='Synthetic research UI verification'");f.repo.db.commit()
for key,kind,typ,options in [('experience','people','number',[]),('background','people','choice',['Education','Business','Other']),('topics','people','multiple_choice',['Leadership','Learning']),('work_location','affiliations','text',[]),('enrollment_group','project_people','text',[]),('employee_count','organizations','number',[]),('site_category','project_organizations','choice',['Primary','Secondary'])]:
    research.save_field(f.repo,{'project_id':f.project,'target_kind':kind,'field_key':key,'label':key.replace('_',' ').capitalize(),'data_type':typ,'options':options})
(root:=folder/'Fixture.json').write_text(json.dumps({'library':str(f.repo.root),'project_id':f.project,'person_id':f.person,'guide_id':f.guide},indent=2)+'\n')
print(str(f.repo.root));f.close()
