"""The per-area tool pages stay complete, in sync with the registry and linked from the README."""

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))

# Importing the generator enables write tools; do not let that leak into other tests.
with pytest.MonkeyPatch.context() as env:
    env.setenv('VPC_MCP_ALLOW_WRITE', '1')
    import gen_tool_map  # noqa: E402

ROWS = gen_tool_map.build()['tools']
PAGES = sorted((ROOT / 'docs' / 'tools').glob('*.md'))


def table_tools(text):
    return re.findall(r'^\| `(\w+)` \|', text, re.M)


def test_every_tool_is_on_exactly_one_page():
    listed = [name for page in PAGES for name in table_tools(page.read_text())]
    assert sorted(listed) == sorted(row['name'] for row in ROWS)
    assert len(PAGES) == 11


@pytest.mark.parametrize('page', PAGES, ids=lambda p: p.stem)
def test_page_has_example_prompts_outside_the_generated_block(page):
    handwritten = page.read_text().split(gen_tool_map.START)[0]
    assert '## Example prompts' in handwritten
    assert len(re.findall(r'^> ', handwritten, re.M)) >= 2


def test_committed_docs_are_up_to_date():
    for path, text in gen_tool_map.documents(ROWS).items():
        assert path.read_text() == text, f'run python scripts/gen_tool_map.py ({path.name})'


def test_regenerating_keeps_handwritten_text():
    page = f'# Title\n\nmine\n\n{gen_tool_map.START}\nold\n{gen_tool_map.END}\n\nafter\n'
    assert gen_tool_map.replace_block(page, 'new') == (
        f'# Title\n\nmine\n\n{gen_tool_map.START}\n\nnew\n{gen_tool_map.END}\n\nafter\n')


def test_readme_links_every_page_and_relative_links_resolve():
    readme = (ROOT / 'README.md').read_text()
    for page in PAGES:
        assert f'docs/tools/{page.name}' in readme
    for source in [ROOT / 'README.md', *(ROOT / 'docs').glob('*.md'), *PAGES]:
        for target in re.findall(r'\]\(([^)#]+)(?:#[^)]*)?\)', source.read_text()):
            if '://' not in target:
                assert (source.parent / target).exists(), f'{source.name}: {target}'
