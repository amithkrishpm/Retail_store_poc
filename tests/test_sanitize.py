from backend.app.lumix.sanitize import strip_markdown


def test_strip_markdown_removes_asterisks_and_headings():
    assert strip_markdown("**bold** and *item*") == "bold and item"
    assert strip_markdown("### Heading") == "Heading"
    assert strip_markdown("- bullet") == "bullet"