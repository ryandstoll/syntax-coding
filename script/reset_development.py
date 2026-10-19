"""Clear only recognized fictional libraries; retain credentials and preferences."""
import json,shutil
from pathlib import Path

def reset(root,production=None):
    root=Path(root).absolute();production=Path(production or Path.home()/'Library/Application Support/Syntax').resolve()
    if root.is_symlink():raise ValueError('Refusing a linked workspace.')
    resolved=root.resolve()
    if resolved==production or resolved.is_relative_to(production) or production.is_relative_to(resolved):raise ValueError('Refusing production data or an ancestor.')
    marker=root/'Development Root.json'
    if json.loads(marker.read_text())!={'format':1,'purpose':'syntax-development-root'}:raise ValueError('Missing development marker.')
    allowed={'Development Root.json','Libraries','Codex','.DS_Store'}
    if any(p.name not in allowed for p in root.iterdir()):raise ValueError('Unknown workspace content; retained.')
    libraries=root/'Libraries'
    if libraries.exists():
        for p in [libraries,*libraries.rglob('*')]:
            if p.is_symlink():raise ValueError('Linked content; retained.')
        for library in libraries.iterdir():
            if library.name=='.DS_Store':continue
            m=library/'Development Workspace.json'
            if not m.is_file() or json.loads(m.read_text())!={'format':1,'purpose':'syntax-fictional-development'}:raise ValueError('Unmarked library; retained.')
        shutil.rmtree(libraries)
    print('Fictional libraries reset. Development credentials and preferences retained.')
if __name__=='__main__':reset(Path.home()/'Library/Application Support/Syntax Development')
