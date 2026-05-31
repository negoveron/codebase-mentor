import tree_sitter_python as tspython
from tree_sitter import Language, Parser
from pathlib import Path
from typing import List, Dict, Any

PY_LANGUAGE = Language(tspython.language())
parser = Parser(PY_LANGUAGE)

IGNORE = ['venv', '__pycache__', '.git', 'node_modules', '.egg-info', 'dist', 'build']


def _get_name(node, source_str: str) -> str:
    for child in node.children:
        if child.type == 'identifier':
            return source_str[child.start_byte:child.end_byte]
    return 'unknown'


def extract_chunks(file_path: Path) -> List[Dict[str, Any]]:
    """Extrae funciones y clases de un archivo Python usando AST real."""
    try:
        source = file_path.read_bytes()
    except Exception:
        return []

    tree = parser.parse(source)
    source_str = source.decode('utf-8', errors='replace')
    chunks = []

    def visit(node):
        if node.type in ('function_definition', 'class_definition'):
            text = source_str[node.start_byte:node.end_byte]

            # ignorar chunks muy cortos o muy largos
            if len(text) < 30 or len(text) > 6000:
                for child in node.children:
                    visit(child)
                return

            name = _get_name(node, source_str)
            sym_type = 'function' if node.type == 'function_definition' else 'class'

            chunks.append({
                'content': text,
                'metadata': {
                    'file_path': str(file_path),
                    'symbol_name': name,
                    'type': sym_type,
                    'start_line': node.start_point[0],
                    'end_line': node.end_point[0],
                    'language': 'python',
                }
            })

        for child in node.children:
            visit(child)

    visit(tree.root_node)
    return chunks


def chunk_repo(repo_path: str) -> List[Dict[str, Any]]:
    """
    Recorre un repo y extrae chunks de todos los archivos .py,
    ignorando venv, cache, .git, etc.
    """
    all_chunks = []
    path = Path(repo_path)

    if not path.exists():
        raise FileNotFoundError(f"Ruta no encontrada: {repo_path}")

    for f in sorted(path.rglob('*.py')):
        if any(p in f.parts for p in IGNORE):
            continue
        file_chunks = extract_chunks(f)
        all_chunks.extend(file_chunks)

    return all_chunks