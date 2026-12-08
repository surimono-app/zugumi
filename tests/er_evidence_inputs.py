"""Bind focused ER evidence to every local measurement and runtime input."""

from hashlib import sha256
from pathlib import Path
import ast


def er_input_hashes(root: Path, fixtures):
    # The runtime is small enough to bind every checked-in TypeScript source.
    # This also covers transitive imports in the separately compiled probes.
    files = {path.relative_to(root).as_posix() for path in (root / 'src').rglob('*.ts')}
    files.update(fixtures)
    files.update([
        'package.json', 'bun.lock', 'scripts/browser_env.py', 'scripts/browser-lock.json',
        'comparison/vendor/mermaid-12.2.0.min.js', 'fixtures/field-notes.mmd',
        'tests/er_evidence_inputs.py', 'tests/inspect_native_orientation.py',
        'tests/inspect_orientation_routes.py', 'tests/inspect_er_cell_padding.py',
        'tests/inspect_er_paper_fit.py', 'tests/inspect_er_visibility.py',
        'tests/browser_er_visibility.js', 'tests/inspect_er_horizontal_clearance.py',
        'tests/inspect_er_branch_fit.py', 'tests/inspect_er_comment_density.py',
        'tests/inspect_er_comment_branch.py', 'tests/browser_er_cell_padding.ts',
        'tests/browser_er_comment_branch.ts',
    ])
    # Bind the Python import closure as well as the explicitly used JS probes.
    # Imports used only by another module's CLI are harmless extra provenance.
    pending = [name for name in files if name.endswith('.py')]
    inspected = set()
    while pending:
        name = pending.pop()
        if name in inspected:
            continue
        inspected.add(name)
        for node in ast.walk(ast.parse((root / name).read_text())):
            modules = ([node.module] if isinstance(node, ast.ImportFrom) and node.module else
                       [alias.name for alias in node.names] if isinstance(node, ast.Import) else [])
            for module in modules:
                for directory in ('tests', 'scripts'):
                    local = f"{directory}/{module.replace('.', '/')}.py"
                    if (root / local).is_file() and local not in files:
                        files.add(local)
                        pending.append(local)
    return {name: sha256((root / name).read_bytes()).hexdigest() for name in sorted(files)}
