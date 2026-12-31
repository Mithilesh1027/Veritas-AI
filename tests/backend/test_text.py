from app.services.claim_detection.text import normalize_text, segment_sentences


def texts(s):
    return [x.text for x in segment_sentences(normalize_text(s))]


def test_normalize_strips_html_and_whitespace():
    assert normalize_text("<p>Hello&nbsp;&amp;   world</p>\r\n\r\n\r\nNext") == "Hello & world\nNext"


def test_normalize_keeps_comparison_symbols():
    assert "a < b and c > d" in normalize_text("a < b and c > d")


def test_segments_basic_sentences():
    assert texts("The bridge opened. It cost 5 crore! Was it late?") == ["The bridge opened.", "It cost 5 crore!", "Was it late?"]


def test_abbreviations_and_decimals_do_not_split():
    out = texts("Dr. Singh met Mr. Rao in the U.S. on Monday. Growth was 3.5 percent.")
    assert out == ["Dr. Singh met Mr. Rao in the U.S. on Monday.", "Growth was 3.5 percent."]


def test_newline_is_hard_boundary_for_headlines():
    assert texts("Metro line opens\nThe line has 12 stations.") == ["Metro line opens", "The line has 12 stations."]


def test_offsets_point_into_normalized_text():
    t = normalize_text("One two. Three four.")
    for s in segment_sentences(t):
        assert t[s.start:s.end] == s.text


def test_empty_text_gives_no_sentences():
    assert segment_sentences(normalize_text("   \n  ")) == []
