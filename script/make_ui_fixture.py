"""Create a separate synthetic UI verification library; never modifies the default library."""
import sys,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'Engine'),str(ROOT/'Tests/EngineTests')]
from test_pipeline import Fixture
import results
from common import atomic,canonical,uid
folder=ROOT/'Verification'/('Native UI '+uid()[:8]);fixture=Fixture(folder)
fixture.repo.db.execute("UPDATE projects SET name='Synthetic UI verification'");fixture.repo.db.commit()
run=fixture.run(manual=True,name='Synthetic manual coding fixture')
for task in fixture.repo.rows('SELECT * FROM tasks ORDER BY input_order'):results.accept(fixture.repo,task['id'],fixture.response(task),origin='manual',author='Synthetic test fixture')
results.select_first(fixture.repo,run['run_id']);fixture.repo.db.execute("UPDATE runs SET state='completed' WHERE id=?",(run['run_id'],));fixture.repo.db.commit()
print(str(fixture.repo.root));fixture.close()
