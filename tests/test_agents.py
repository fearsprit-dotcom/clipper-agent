import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_agent_files_have_frontmatter_and_only_use_existing_commands():
    helptext = subprocess.run([sys.executable, "-m", "clipper", "--help"], cwd=ROOT, capture_output=True, text=True).stdout
    known = set(re.search(r"{([^}]+)}", helptext).group(1).split(","))
    files = list((ROOT / ".claude" / "agents").glob("*.md"))
    assert files
    for f in files:
        text = f.read_text(encoding="utf-8")
        assert re.match(r"---\nname: \S+\ndescription: .+", text), f.name
        used = set(re.findall(r"-m clipper (\w+)", text))
        assert used and used <= known, (f.name, used - known)
