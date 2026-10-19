"""Create only synthetic data for explicit cloud verification. Never copies a library."""
import sys,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'Engine'),str(ROOT/'Tests/EngineTests')]
from test_pipeline import Fixture
from common import atomic,canonical,uid
root=ROOT/'Verification'/('Cloud Fixture-'+uid()[:8]);root.mkdir()
f=Fixture(root);r=f.repo;source=r.one('SELECT source_asset_id FROM transcript_revisions')['source_asset_id']
marker={'format':1,'synthetic_only':True,'source_asset_id':source,'project_id':f.project,'person_id':f.person,'preparation_id':f.imported['preparation_id'],'prompt_id':f.book['prompt_version_id'],'initial_assessments':0}
atomic(r.root/'Synthetic Cloud Fixture.json',canonical(marker));f.close();print(r.root)
