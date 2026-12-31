import sys
from types import ModuleType

from app.services.article_fetch import _extract_html_article


def test_html_article_prefers_optional_main_content_extractor(monkeypatch):
    called = {}

    def extract(html, **kwargs):
        called.update(kwargs)
        return "Main article text, without site navigation."

    module = ModuleType("trafilatura")
    module.extract = extract
    monkeypatch.setitem(sys.modules, "trafilatura", module)
    title, text = _extract_html_article(
        "<html><head><title>Story</title></head><body><nav>Menu</nav><article>Short text</article></body></html>"
    )
    assert title == "Story"
    assert text == "Main article text, without site navigation."
    assert called["include_comments"] is False and called["favor_precision"] is True


def test_html_article_falls_back_when_optional_extractor_is_unavailable(monkeypatch):
    def unavailable(name, *args, **kwargs):
        if name == "trafilatura":
            raise ImportError("optional dependency not installed")
        return original_import(name, *args, **kwargs)

    original_import = __import__
    monkeypatch.setattr("builtins.__import__", unavailable)
    title, text = _extract_html_article(
        "<html><head><title>Story</title></head><body><nav>Menu</nav><article><p>Main article.</p></article></body></html>"
    )
    assert title == "Story"
    assert "Main article." in text and "Menu" not in text


def test_html_article_uses_schema_org_article_body_before_generic_extraction(monkeypatch):
    monkeypatch.setitem(sys.modules, "trafilatura", ModuleType("trafilatura"))
    html = '''<html><head><title>Page title</title>
      <script type="application/ld+json">
      {"@context":"https://schema.org","@type":"NewsArticle","headline":"Structured headline",
       "articleBody":"The complete article body has substantially more detail than the visible page excerpt."}
      </script></head><body><nav>Navigation</nav><p>Visible snippet.</p></body></html>'''
    title, text = _extract_html_article(html)
    assert title == "Structured headline"
    assert text.startswith("The complete article body")
    assert "Navigation" not in text


def test_supported_publishers_use_their_article_body_container():
    examples = [
        ("www.bbc.com", '<div data-component="text-block"><p>BBC article paragraph.</p></div>'),
        ("www.reuters.com", '<p data-testid="paragraph">Reuters article paragraph.</p>'),
        ("apnews.com", '<div class="RichTextStoryBody"><p>AP article paragraph.</p></div>'),
        ("www.theguardian.com", '<div class="article-body-commercial-selector"><p>Guardian article paragraph.</p></div>'),
        ("www.nytimes.com", '<div class="StoryBodyCompanionColumn"><p>Times article paragraph.</p></div>'),
    ]
    for host, article in examples:
        html = f'<html><head><title>Publisher headline</title></head><body><nav>Site navigation.</nav>{article}<aside>Recommended stories.</aside></body></html>'
        title, text = _extract_html_article(html, host)
        assert title == "Publisher headline"
        assert "article paragraph" in text
        assert "navigation" not in text.lower() and "recommended" not in text.lower()


def test_longer_structured_body_wins_when_publisher_container_is_incomplete():
    html = '''<html><head><title>Page title</title><script type="application/ld+json">
      {"@type":"NewsArticle","headline":"Full headline","articleBody":"A longer structured article body."}
      </script></head><body><div data-component="text-block">Short snippet.</div></body></html>'''
    title, text = _extract_html_article(html, "bbc.co.uk")
    assert title == "Full headline"
    assert text == "A longer structured article body."
