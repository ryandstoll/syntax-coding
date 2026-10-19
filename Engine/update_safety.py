"""Fail-closed update readiness. Frozen unfinished runs stay on the current app."""
from common import require
import library_storage

def status(app):
    if app.update_prepared:return {'ready':True,'prepared':True,'unfinished_runs':[]}
    r=app.repo
    unfinished=r.rows("SELECT id,name,state FROM runs WHERE execution_mode='model' AND state NOT IN ('completed','completed_with_failures','cancelled') AND id IN (SELECT run_id FROM run_ownership WHERE device_id=?) ORDER BY created_at",(r.device['id'],))
    attempts=r.one("SELECT count(*) n FROM attempts WHERE state IN ('running','dispatched') AND run_id IN (SELECT run_id FROM run_ownership WHERE device_id=?)",(r.device['id'],))['n']
    pumping=bool(app.runner.pump_task and not app.runner.pump_task.done())
    return {'ready':not unfinished and not attempts and not pumping,'prepared':False,'unfinished_runs':unfinished,'active_or_interrupted_attempts':attempts,'queue_draining':pumping}

def prepare(app):
    require(status(app)['ready'],'Finish or explicitly cancel unfinished coding runs before installing the update. Paused and blocked runs retain their frozen execution version.')
    app.storage_idle()
    library_storage.verify(app.repo.root)
    recovery=library_storage.backup(app.repo,kind='before-update')
    app.repo.db.commit()
    checkpoint=app.repo.db.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()
    require(checkpoint[0]==0,'The database is busy; the update has been postponed.')
    app.repo.close();app.update_prepared=True
    return {'prepared':True,'backup':recovery['path'],'database_closed':True}

def abort(app):
    if app.update_prepared:
        from repository import Repository
        from execution import Runner
        app.repo=Repository(app.repo.root);app.runner=Runner(app.repo,app.changed);app.update_prepared=False
    return {'prepared':False,'database_open':True}
