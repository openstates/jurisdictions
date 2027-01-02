"""Post fixtures, read from the golden sample output.

Like the other record fixtures, these load ``tests/sample_output/posts``
instead of restating the records in Python. To change a fixture, edit its
YAML there.
"""

from pathlib import Path

from src.models.post import Post

SAMPLE_DIR = Path(__file__).resolve().parents[1] / "sample_output" / "posts"


def load_posts() -> list[Post]:
    """Return every sample Post, in file order."""
    return [Post.load_post(path) for path in sorted(SAMPLE_DIR.rglob("*.yaml"))]


post_list = load_posts()
