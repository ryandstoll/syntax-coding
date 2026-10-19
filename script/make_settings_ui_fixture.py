"""Synthetic Settings QA only. No copied research data, model requests or cloud calls."""
import sys,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'Engine'),str(ROOT/'Tests/EngineTests')]
from test_pipeline import Fixture
from common import uid,canonical,atomic
import configurations
base=ROOT/'Verification'/('Settings Alignment QA '+uid()[:8]);f=Fixture(base);r=f.repo
settings={'prompt_ids':[f.book['prompt_version_id']],'model':'gpt-6.1-sol','reasoning':'high','concurrency':24,'preceding':1,'following':0}
first=configurations.save(r,settings|{'name':'Standard coding'})
configurations.save(r,settings|{'name':'Standard coding','preset_id':first['preset_id'],'base_version_id':first['id'],'concurrency':64})
other=configurations.save(r,settings|{'name':'Custom model setup','model':'custom-research-model','reasoning':'custom-effort','concurrency':128})
archived=configurations.save(r,settings|{'name':'Earlier setup'});configurations.archive(r,archived['preset_id'])
root=r.root;f.close()
# A second independent empty library checks the deliberate empty state.
from repository import Repository
empty=Repository(base/'Empty.syntaxlibrary');empty.close()
record={'library':str(root),'empty_library':str(base/'Empty.syntaxlibrary'),'synthetic_only':True,'model_calls':0,'cloud_calls':0}
atomic(ROOT/'Verification/Settings Alignment UI Fixture.json',json.dumps(record,indent=2));print(json.dumps(record))
