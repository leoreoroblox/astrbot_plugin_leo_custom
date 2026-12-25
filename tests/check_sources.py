"""Parse and compile sources in memory; never creates bytecode or imports AstrBot."""
import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

if __name__ == '__main__':
    sources = sorted(ROOT.rglob('*.py'))
    for path in sources:
        source = path.read_text(encoding='utf-8-sig')
        ast.parse(source, filename=str(path), feature_version=(3, 10))
        compile(source, str(path), 'exec')
    documents = sorted(ROOT.rglob('*.json'))
    for path in documents:
        json.loads(path.read_text(encoding='utf-8-sig'))
    print(f'PASS: {len(sources)} Python sources (3.10 grammar), {len(documents)} JSON documents')
