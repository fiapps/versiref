"""Tests for the Versification class."""

import hashlib
import json
import logging
import pathlib
from importlib import resources

import pytest

from versiref.versification import Versification


def test_empty_versification() -> None:
    """Test that an empty Versification has no books, chapters, or verses."""
    v = Versification()
    assert not v.includes("GEN")
    assert v.last_verse("XYZ", 1) == -1
    assert v.last_verse("GEN", 100) == -1
    assert v.last_verse("REV", 0) == -1


def test_standard_versification_eng() -> None:
    """Test loading the English standard versification."""
    v = Versification.named("eng")
    assert v is not None
    assert v.identifier == "eng"

    # Test specific known verse counts
    assert v.last_verse("GEN", 1) == 31  # Genesis 1 has 31 verses
    assert v.last_verse("GEN", 3) == 24  # Genesis 3 has 24 verses
    assert v.last_verse("PSA", 119) == 176  # Psalm 119 has 176 verses
    assert v.last_verse("JHN", 3) == 36  # John 3 has 36 verses
    assert v.last_verse("REV", 22) == 21  # Revelation 22 has 21 verses


def test_nonexistent_standard_versification() -> None:
    """Test that requesting a nonexistent versification raises FileNotFoundError."""
    with pytest.raises(FileNotFoundError):
        Versification.named("nonexistent")


def test_last_verse_nonexistent_book() -> None:
    """Test that requesting a nonexistent book returns -1."""
    v = Versification.named("eng")
    assert v.last_verse("XYZ", 1) == -1


def test_from_file() -> None:
    """Test loading a versification from a file."""
    # Get the path to one of the standard versification files
    from importlib import resources

    path = resources.files("versiref").joinpath("data", "versifications", "eng.json")

    v = Versification.from_file(str(path), "test-eng")
    assert v is not None
    assert v.identifier == "test-eng"
    assert v.last_verse("GEN", 1) == 31


def test_is_single_chapter() -> None:
    """Test ."""
    v = Versification.named("eng")
    assert v.is_single_chapter("GEN") is False
    assert v.is_single_chapter("PSAS") is False
    assert v.is_single_chapter("2JN") is True


def test_mapping_data_loaded() -> None:
    """Test that mappedVerses data is parsed into mapping dicts."""
    eng = Versification.named("eng")
    assert len(eng._map_to_org) > 0
    assert len(eng._map_from_org) > 0
    # GEN 31:55 in eng maps to GEN 32:1 in org
    assert eng._map_to_org[("GEN", 31, 55, "")] == (
        ("GEN", 32, 1, ""),
        ("GEN", 32, 1, ""),
    )


def test_map_verse_with_mapping() -> None:
    """Test mapping a verse that has an explicit mapping entry."""
    eng = Versification.named("eng")
    org = Versification.named("org")
    assert eng.map_verse("GEN", 32, 1, org) == ("GEN", 32, 2, "")


def test_map_verse_identity() -> None:
    """Test mapping a verse with no mapping entry (identity)."""
    eng = Versification.named("eng")
    org = Versification.named("org")
    assert eng.map_verse("GEN", 1, 1, org) == ("GEN", 1, 1, "")


def test_map_verse_same_versification() -> None:
    """Test mapping to the same versification returns input unchanged."""
    eng = Versification.named("eng")
    assert eng.map_verse("GEN", 32, 1, eng) == ("GEN", 32, 1, "")


def test_map_verse_cross_book() -> None:
    """Test mapping a verse that changes book ID."""
    eng = Versification.named("eng")
    org = Versification.named("org")
    # eng BAR 6:1 maps to org LJE 1:1
    assert eng.map_verse("BAR", 6, 1, org) == ("LJE", 1, 1, "")


def test_map_verse_between_non_org() -> None:
    """Test mapping between two non-org versifications via org."""
    eng = Versification.named("eng")
    vul = Versification.named("vulgata")
    # eng GEN 32:1 -> org GEN 32:2 -> vul GEN 32:1
    assert eng.map_verse("GEN", 32, 1, vul) == ("GEN", 32, 1, "")


def test_map_verse_nonexistent_in_target() -> None:
    """Test that mapping returns None when the verse doesn't exist in target."""
    eng = Versification.named("eng")
    org = Versification.named("org")
    # BAR 6:73 maps to LJE 1:73 but LJE only has 72 verses in org
    assert eng.map_verse("BAR", 6, 73, org) is None


def test_includes() -> None:
    """Test checking if a book is included in the versification."""
    v = Versification.named("eng")
    assert v.includes("GEN") is True
    assert v.includes("PSA") is True
    assert v.includes("PSAS") is True
    assert v.includes("XYZ") is False  # Nonexistent book
    assert v.includes("REV") is True


# A versification that maps plain verses to structural subverse locations in
# org, in the style the upstream eng data once used for Greek Esther.
_SUBVERSE_VERSIFICATION = """{
  "maxVerses": {"ESG": [39, 23, 22, 47, 28, 14, 10, 41, 32, 14]},
  "mappedVerses": {
    "ESG 1:1": "ESG 1:1a",
    "ESG 8:32": "ESG 8:12u"
  }
}"""


def _subverse_versification(tmp_path: pathlib.Path) -> Versification:
    """Build a Versification with subverse mapping entries from a temp file."""
    path = tmp_path / "sub.json"
    path.write_text(_SUBVERSE_VERSIFICATION)
    return Versification.from_file(str(path), "sub")


def test_subverse_mapping_data_loaded(tmp_path: pathlib.Path) -> None:
    """Test that subverse mapping entries are parsed correctly."""
    sub = _subverse_versification(tmp_path)
    assert ("ESG", 1, 1, "") in sub._map_to_org
    assert sub._map_to_org[("ESG", 1, 1, "")] == (
        ("ESG", 1, 1, "a"),
        ("ESG", 1, 1, "a"),
    )


def test_map_verse_subverse_roundtrip(tmp_path: pathlib.Path) -> None:
    """Test round-tripping a subverse mapping sub -> org -> sub."""
    sub = _subverse_versification(tmp_path)
    org = Versification.named("org")
    result = sub.map_verse("ESG", 8, 32, org)
    assert result == ("ESG", 8, 12, "u")
    back = org.map_verse(result[0], result[1], result[2], sub, subverse=result[3])
    assert back == ("ESG", 8, 32, "")


def test_map_verse_vulgate_esther_additions() -> None:
    """Vulgate Esther's 16-chapter numbering maps to integrated Greek Esther.

    The printed Vulgate gathers the Greek additions at the end as chapters
    10:4-16; they belong at their integrated ESG positions, not at the naive
    identity locations the old data assumed. Regression for a mapping that sent
    the additions (and the Hebrew verses they displace) to the wrong verses.
    """
    vul = Versification.named("vulgata")
    eng = Versification.named("eng")
    # Addition A, B, C, D, E, F respectively.
    assert vul.map_verse("EST", 11, 2, eng) == ("ESG", 1, 1, "")
    assert vul.map_verse("EST", 13, 8, eng) == ("ESG", 4, 18, "")
    assert vul.map_verse("EST", 14, 3, eng) == ("ESG", 4, 31, "")
    assert vul.map_verse("EST", 15, 1, eng) == ("ESG", 5, 1, "")
    assert vul.map_verse("EST", 16, 24, eng) == ("ESG", 8, 36, "")
    assert vul.map_verse("EST", 10, 4, eng) == ("ESG", 10, 4, "")


def test_map_verse_vulgate_esther_displaced_hebrew() -> None:
    """Hebrew verses displaced by an inserted addition map past the addition.

    The Hebrew text of Esther 1 follows Addition A, so it lands at ESG 1:18-39;
    the tails of chapters 8 and 10 (and the 11:1 colophon) likewise shift.
    """
    vul = Versification.named("vulgata")
    org = Versification.named("org")
    assert vul.map_verse("EST", 1, 1, org) == ("ESG", 1, 18, "")
    assert vul.map_verse("EST", 8, 17, org) == ("ESG", 8, 41, "")
    assert vul.map_verse("EST", 11, 1, org) == ("ESG", 10, 14, "")


def test_map_verse_vulgate_esther_roundtrip() -> None:
    """Vulgate Esther additions round-trip cleanly through org."""
    vul = Versification.named("vulgata")
    org = Versification.named("org")
    for chapter, verse in [(11, 2), (13, 8), (14, 19), (15, 16), (16, 24), (10, 4)]:
        mapped = vul.map_verse("EST", chapter, verse, org)
        assert mapped is not None
        back = org.map_verse(mapped[0], mapped[1], mapped[2], vul, subverse=mapped[3])
        assert back == ("EST", chapter, verse, "")


def test_map_verse_portion_subverse_carried_through_1_to_1() -> None:
    """A portion-of-verse subverse survives a 1:1 mapping (case 2)."""
    eng = Versification.named("eng")
    vul = Versification.named("vulgata")
    # Ps 45:15b (eng) is Ps 44:16b (vulgata); "b" is a line within the verse.
    assert eng.map_verse("PSA", 45, 15, vul, subverse="b") == ("PSA", 44, 16, "b")


def test_map_verse_portion_subverse_carried_through_identity() -> None:
    """A portion-of-verse subverse survives an unmapped (identity) verse."""
    eng = Versification.named("eng")
    org = Versification.named("org")
    assert eng.map_verse("GEN", 1, 1, org, subverse="a") == ("GEN", 1, 1, "a")


def test_map_verse_portion_subverse_discarded_1_to_n() -> None:
    """A portion-of-verse subverse is discarded across a 1:N mapping."""
    rsc = Versification.named("rsc")
    org = Versification.named("org")
    # PSA 141:0 (rsc) explodes into PSA 142:0-1 (org); the line is ambiguous.
    assert rsc.map_verse("PSA", 141, 0, org, subverse="b") == ("PSA", 142, 0, "")


def test_map_verse_portion_subverse_discarded_n_to_1() -> None:
    """A portion-of-verse subverse is discarded across an N:1 mapping."""
    rsc = Versification.named("rsc")
    org = Versification.named("org")
    # PSA 89:1-2 (rsc) collapses into PSA 90:1 (org); the line is ambiguous.
    assert rsc.map_verse("PSA", 89, 2, org, subverse="b") == ("PSA", 90, 1, "")


def test_mismatched_mapping_data_loaded() -> None:
    """Test that mismatched-size mappedVerses entries are loaded."""
    rsc = Versification.named("rsc")
    # PSA 141:0 in rsc maps to PSA 142:0-1 in org (1:2 mapping)
    assert rsc._map_to_org[("PSA", 141, 0, "")] == (
        ("PSA", 142, 0, ""),
        ("PSA", 142, 1, ""),
    )


def test_map_verse_1_to_n_start() -> None:
    """Test mapping start of a 1:N verse mapping."""
    rsc = Versification.named("rsc")
    org = Versification.named("org")
    assert rsc.map_verse("PSA", 141, 0, org, end=False) == ("PSA", 142, 0, "")


def test_map_verse_1_to_n_end() -> None:
    """Test mapping end of a 1:N verse mapping."""
    rsc = Versification.named("rsc")
    org = Versification.named("org")
    assert rsc.map_verse("PSA", 141, 0, org, end=True) == ("PSA", 142, 1, "")


def test_map_verse_n_to_1() -> None:
    """Test mapping an N:1 verse mapping returns same result for start and end."""
    rsc = Versification.named("rsc")
    org = Versification.named("org")
    # PSA 89:1-2 in rsc maps to PSA 90:1 in org
    assert rsc.map_verse("PSA", 89, 1, org, end=False) == ("PSA", 90, 1, "")
    assert rsc.map_verse("PSA", 89, 1, org, end=True) == ("PSA", 90, 1, "")


def test_available_names_discovers_bundled_versifications() -> None:
    """available_names() should expose the canonical bundled versifications, sorted."""
    available = Versification.available_names()
    assert available
    assert available == sorted(available)
    assert {"org", "eng", "lxx", "vulgata"}.issubset(available)


def test_map_verse_inserted_verse_answering_to_two() -> None:
    """An inserted verse mapping to two verses must not capture its base verse.

    Swete divides Addition E where Rahlfs does not, so the CEI's ESG 8:12u is
    org's ESG 8:34-35. A one-to-many entry used to drop the source's subverse
    and key itself on the base verse, which sent plain ESG 8:12 to 8:34-35 as
    well; it belongs at 8:12.
    """
    cei = Versification.named("cei")
    org = Versification.named("org")
    assert cei.map_verse("ESG", 8, 12, org, "u") == ("ESG", 8, 34, "")
    assert cei.map_verse("ESG", 8, 12, org, "u", end=True) == ("ESG", 8, 35, "")
    assert cei.map_verse("ESG", 8, 12, org) == ("ESG", 8, 12, "")
    assert org.map_verse("ESG", 8, 34, cei) == ("ESG", 8, 12, "")


def test_cei_greek_esther_covers_org_exactly_once() -> None:
    """The CEI's Greek Esther accounts for every verse of org's, exactly once.

    org numbers the additions as Swete divides them, which is finer than Rahlfs
    (whose numbering the CEI follows) in Additions C, D and E: six of Rahlfs'
    verses answer to two or three of org's in chapter 4, six in chapter 5, and
    three in chapter 8. Every chapter must still tile org's exactly, with no
    verse left uncovered and none claimed twice.
    """
    cei = Versification.named("cei")
    org = Versification.named("org")
    for chapter in range(1, len(cei.max_verses["ESG"]) + 1):
        covered: list[int] = []
        for verse in range(1, cei.last_verse("ESG", chapter) + 1):
            ordinals = cei._partial_verses.get(("ESG", chapter, verse), {})
            for subverse in {"", *ordinals}:
                start = cei.map_verse("ESG", chapter, verse, org, subverse)
                end = cei.map_verse("ESG", chapter, verse, org, subverse, end=True)
                assert start is not None
                assert end is not None
                covered.extend(range(start[2], end[2] + 1))
        expected = list(range(1, org.last_verse("ESG", chapter) + 1))
        assert sorted(covered) == expected, f"ESG {chapter} does not tile org's"


def test_map_verse_greek_esther_additions_c_and_d() -> None:
    """Rahlfs' verses that Swete divides map to ranges, aligned to the Greek.

    Rahlfs 4:17c is Swete C:3-4 (org 4:20-21) and 5:1a is D:2-4 (org 5:2-4);
    the verses around them stay one-to-one. The Hebrew text after Addition D
    follows it, so 5:3-14 lands at org 5:17-28.
    """
    cei = Versification.named("cei")
    org = Versification.named("org")

    def span(chapter: int, verse: int, subverse: str = "") -> tuple[int, int]:
        start = cei.map_verse("ESG", chapter, verse, org, subverse)
        end = cei.map_verse("ESG", chapter, verse, org, subverse, end=True)
        assert start is not None
        assert end is not None
        return start[2], end[2]

    assert span(4, 17, "b") == (19, 19)
    assert span(4, 17, "c") == (20, 21)
    assert span(4, 17, "d") == (22, 23)
    assert span(4, 17, "e") == (24, 24)
    assert span(5, 1, "a") == (2, 4)
    assert span(5, 1, "b") == (5, 5)
    assert span(5, 2) == (12, 12)
    assert span(5, 3) == (17, 17)
    assert span(5, 14) == (28, 28)


def test_vulgate_daniel_deuterocanonical_chapter_lengths() -> None:
    """The Clementine has Dan 13:65 and 14:42; the Nova Vulgata has 13:64 and 14:42.

    Weber's Dan 13:65 is the Nova Vulgata's 14:1, so the Nova Vulgata's chapter
    14 runs one verse longer and its chapter 13 one verse shorter. The
    Clementine follows Weber and adds a further 14:42 that neither of the
    others prints.
    """
    vul = Versification.named("vulgata")
    nov = Versification.named("nova_vulgata")
    assert vul.last_verse("DAN", 13) == 65
    assert vul.last_verse("DAN", 14) == 42
    assert nov.last_verse("DAN", 13) == 64
    assert nov.last_verse("DAN", 14) == 42


def test_map_verse_vulgate_daniel_bel() -> None:
    """The Clementine's Bel runs from Dan 13:65, one verse ahead of the Greek."""
    vul = Versification.named("vulgata")
    org = Versification.named("org")
    assert vul.map_verse("DAN", 13, 64, org) == ("SUS", 1, 64, "")
    assert vul.map_verse("DAN", 13, 65, org) == ("BEL", 1, 1, "")
    assert vul.map_verse("DAN", 14, 1, org) == ("BEL", 1, 2, "")
    assert vul.map_verse("DAN", 14, 41, org) == ("BEL", 1, 42, "")
    # The Clementine's extra closing verse has no Greek counterpart of its own.
    assert vul.map_verse("DAN", 14, 42, org) == ("BEL", 1, 42, "")
    assert org.map_verse("BEL", 1, 1, vul) == ("DAN", 13, 65, "")
    assert org.map_verse("BEL", 1, 42, vul) == ("DAN", 14, 41, "")


def test_map_verse_nova_vulgata_daniel_bel() -> None:
    """The Nova Vulgata's chapter 14 is Bel verse for verse."""
    nov = Versification.named("nova_vulgata")
    org = Versification.named("org")
    assert nov.map_verse("DAN", 13, 64, org) == ("SUS", 1, 64, "")
    assert nov.map_verse("DAN", 14, 1, org) == ("BEL", 1, 1, "")
    assert nov.map_verse("DAN", 14, 42, org) == ("BEL", 1, 42, "")
    assert org.map_verse("BEL", 1, 1, nov) == ("DAN", 14, 1, "")


def test_map_verse_daniel_between_vulgates() -> None:
    """The Vulgates differ by one verse from Bel onward."""
    vul = Versification.named("vulgata")
    nov = Versification.named("nova_vulgata")
    assert vul.map_verse("DAN", 13, 64, nov) == ("DAN", 13, 64, "")
    assert vul.map_verse("DAN", 13, 65, nov) == ("DAN", 14, 1, "")
    assert vul.map_verse("DAN", 14, 41, nov) == ("DAN", 14, 42, "")
    assert nov.map_verse("DAN", 14, 1, vul) == ("DAN", 13, 65, "")


def test_map_from_org_ignores_parallel_greek_daniel() -> None:
    """DAG does not claim org's Daniel deuterocanon on the way back.

    DAG numbers Susanna, the Song of the Three and Bel continuously alongside
    DAN, and its entries would otherwise capture the inverse mapping, so that
    org's BEL and SUS returned as a DAG reference no style can name.
    """
    org = Versification.named("org")
    for name, expected in [
        ("vulgata", ("DAN", 13, 65, "")),
        ("nova_vulgata", ("DAN", 14, 1, "")),
        ("eng", ("BEL", 1, 1, "")),
        ("lxx", ("BEL", 1, 1, "")),
    ]:
        target = Versification.named(name)
        assert org.map_verse("BEL", 1, 1, target) == expected
    assert org.map_verse("SUS", 1, 1, Versification.named("eng")) == ("SUS", 1, 1, "")


def test_sirach_has_fifty_one_chapters_in_both_vulgates() -> None:
    """Neither Vulgate prints the Oratio Salomonis as a chapter 52 of Sirach."""
    for name in ("vulgata", "nova_vulgata"):
        assert Versification.named(name).last_verse("SIR", 52) == -1
        assert Versification.named(name).last_verse("SIR", 51) == 38


def test_nova_vulgata_psalter_follows_the_hebrew_numbering() -> None:
    """The Nova Vulgata numbers the psalms as the Hebrew does, not as the Vulgate.

    Its data had been copied wholesale from `vulgata`, which numbers them as
    the Greek does: Psalm 9 ran to 39 verses (the Hebrew 9 and 10 together) and
    the Miserere was Psalm 50. The headings of the printed text give the Hebrew
    number first and the Vulgate's in parentheses ("PSALMUS 51 (50)").
    """
    nov = Versification.named("nova_vulgata")
    vul = Versification.named("vulgata")
    assert nov.last_verse("PSA", 9) == 21
    assert nov.last_verse("PSA", 10) == 18
    assert nov.last_verse("PSA", 51) == 21
    assert nov.last_verse("PSA", 116) == 19
    assert nov.last_verse("PSA", 119) == 176
    # The Vulgate's own numbering, for contrast.
    assert vul.last_verse("PSA", 9) == 39
    assert vul.last_verse("PSA", 50) == 21


def test_nova_vulgata_psalter_titles_are_verses() -> None:
    """Psalm titles count as verses, as in the Hebrew and in the Vulgate."""
    nov = Versification.named("nova_vulgata")
    org = Versification.named("org")
    # Ps 51:1-2 is the title; the Miserere itself begins at verse 3.
    assert nov.map_verse("PSA", 51, 1, org) == ("PSA", 51, 1, "")
    assert nov.map_verse("PSA", 51, 3, org) == ("PSA", 51, 3, "")


def test_map_verse_nova_vulgata_psalms_to_vulgate() -> None:
    """A Nova Vulgata psalm maps to the Vulgate's number for it."""
    nov = Versification.named("nova_vulgata")
    vul = Versification.named("vulgata")
    assert nov.map_verse("PSA", 51, 3, vul) == ("PSA", 50, 3, "")
    assert vul.map_verse("PSA", 50, 3, nov) == ("PSA", 51, 3, "")
    assert nov.map_verse("PSA", 23, 1, vul) == ("PSA", 22, 1, "")
    # The Hebrew 9 and 10 are the Vulgate's single Psalm 9.
    assert nov.map_verse("PSA", 10, 1, vul) == ("PSA", 9, 22, "")
    # Psalms the two number alike.
    assert nov.map_verse("PSA", 119, 1, vul) == ("PSA", 118, 1, "")
    assert nov.map_verse("PSA", 148, 1, vul) == ("PSA", 148, 1, "")


def test_nova_vulgata_psalms_divided_differently_from_the_hebrew() -> None:
    """Six psalms divide their verses differently from the Hebrew.

    Five join a pair the Hebrew keeps apart — always the closing verse, except
    in Psalm 60, where the join falls at verse 12 and the last verse shifts —
    and Psalm 94 splits the Hebrew's final verse in two.
    """
    nov = Versification.named("nova_vulgata")
    org = Versification.named("org")

    def span(chapter: int, verse: int) -> tuple[int, int]:
        start = nov.map_verse("PSA", chapter, verse, org)
        end = nov.map_verse("PSA", chapter, verse, org, end=True)
        assert start is not None
        assert end is not None
        return start[2], end[2]

    assert span(12, 8) == (8, 9)
    assert span(44, 26) == (26, 27)
    assert span(60, 12) == (12, 13)
    assert span(60, 13) == (14, 14)
    assert span(150, 5) == (5, 6)
    assert nov.map_verse("PSA", 94, 23, org) == ("PSA", 94, 23, "")
    assert nov.map_verse("PSA", 94, 24, org) == ("PSA", 94, 23, "")
    assert org.map_verse("PSA", 94, 23, nov, end=True) == ("PSA", 94, 24, "")
    # The colophon closing Book II is not printed as a verse.
    assert nov.last_verse("PSA", 72) == 19
    assert org.map_verse("PSA", 72, 20, nov) is None


def test_nova_vulgata_psalms_otherwise_agree_with_org() -> None:
    """Every other psalm matches org verse for verse, so it needs no mapping."""
    nov = Versification.named("nova_vulgata")
    org = Versification.named("org")
    divergent = {12, 44, 60, 72, 94, 150}
    for chapter in range(1, 151):
        last = nov.last_verse("PSA", chapter)
        assert last == org.last_verse("PSA", chapter) or chapter in divergent
        if chapter in divergent:
            continue
        for verse in (1, last):
            assert nov.map_verse("PSA", chapter, verse, org) == (
                "PSA",
                chapter,
                verse,
                "",
            )


def test_clementine_merged_closing_verses() -> None:
    """The Clementine merges four closing verses that the Greek keeps apart.

    Genesis 5:31 carries Noah's begetting of Shem, Ham and Japheth, John 11:56
    carries the chief priests' order, and the Clementine ends 2 Corinthians 1
    and 3 John a verse earlier than the Greek. The Nova Vulgata keeps all four
    apart.
    """
    vul = Versification.named("vulgata")
    org = Versification.named("org")

    def span(book: str, chapter: int, verse: int) -> tuple[int, int]:
        start = vul.map_verse(book, chapter, verse, org)
        end = vul.map_verse(book, chapter, verse, org, end=True)
        assert start is not None
        assert end is not None
        return start[2], end[2]

    assert vul.last_verse("GEN", 5) == 31
    assert vul.last_verse("JHN", 11) == 56
    assert vul.last_verse("2CO", 1) == 23
    assert vul.last_verse("3JN", 1) == 14
    assert span("GEN", 5, 31) == (31, 32)
    assert span("JHN", 11, 56) == (56, 57)
    assert span("2CO", 1, 23) == (23, 24)
    assert span("3JN", 1, 14) == (14, 15)
    assert org.map_verse("GEN", 5, 32, vul) == ("GEN", 5, 31, "")
    assert org.map_verse("JHN", 11, 57, vul) == ("JHN", 11, 56, "")
    assert org.map_verse("2CO", 1, 24, vul) == ("2CO", 1, 23, "")
    assert org.map_verse("3JN", 1, 15, vul) == ("3JN", 1, 14, "")


def test_nova_vulgata_keeps_the_verses_the_clementine_merges() -> None:
    """The Nova Vulgata divides all four as the Greek does."""
    nov = Versification.named("nova_vulgata")
    assert nov.last_verse("GEN", 5) == 32
    assert nov.last_verse("JHN", 11) == 57
    assert nov.last_verse("2CO", 1) == 24
    assert nov.last_verse("3JN", 1) == 15


def test_clementine_psalm_15_closing_verse_holds_two_of_the_hebrew() -> None:
    """The Clementine's Ps 15:10 is the Hebrew 16:10-11.

    The data had mapped it to 16:11 alone, which left the Hebrew 16:10 with no
    Vulgate verse, so it fell through to Vulgate 16:10 (the Hebrew 17:10).
    """
    vul = Versification.named("vulgata")
    org = Versification.named("org")
    assert vul.map_verse("PSA", 15, 10, org) == ("PSA", 16, 10, "")
    assert vul.map_verse("PSA", 15, 10, org, end=True) == ("PSA", 16, 11, "")
    assert org.map_verse("PSA", 16, 10, vul) == ("PSA", 15, 10, "")
    assert org.map_verse("PSA", 16, 11, vul) == ("PSA", 15, 10, "")


_DOUAY_CHAPTERS = {
    # (book, chapter): (Clementine verses, Douay verses)
    ("2SA", 13): (39, 38),
    ("PSA", 15): (10, 11),
    ("PSA", 19): (10, 9),
    ("PSA", 28): (11, 10),
    ("PSA", 42): (5, 6),
    ("PSA", 125): (6, 7),
    ("PSA", 135): (26, 27),
    ("PSA", 150): (6, 5),
    ("ISA", 45): (25, 26),
    ("ISA", 46): (13, 12),
    ("AMO", 9): (15, 14),
    ("1TH", 4): (18, 17),
    ("2TH", 2): (17, 16),
    ("JDT", 4): (17, 16),
    ("SIR", 29): (35, 34),
}


def _span(
    source: Versification, target: Versification, book: str, chapter: int, verse: int
) -> tuple[int, int]:
    start = source.map_verse(book, chapter, verse, target)
    end = source.map_verse(book, chapter, verse, target, end=True)
    assert start is not None
    assert end is not None
    assert start[:2] == end[:2] == (book, chapter)
    return start[2], end[2]


@pytest.mark.parametrize(("book", "chapter"), sorted(_DOUAY_CHAPTERS))
def test_douay_rheims_chapter_lengths(book: str, chapter: int) -> None:
    """The printed Challoner Douay divides fifteen chapters unlike the Clementine."""
    clementine, douay = _DOUAY_CHAPTERS[(book, chapter)]
    assert Versification.named("vulgata").last_verse(book, chapter) == clementine
    assert Versification.named("douay-rheims").last_verse(book, chapter) == douay


@pytest.mark.parametrize(
    ("book", "chapter", "douay", "clementine"),
    [
        # A pair of Clementine verses joined into one Douay verse, with the
        # rest of the chapter shifting back.
        ("2SA", 13, 38, (38, 39)),
        ("PSA", 19, 9, (9, 10)),
        ("PSA", 28, 10, (10, 11)),
        ("PSA", 150, 5, (5, 6)),
        ("AMO", 9, 14, (14, 15)),
        ("ISA", 46, 11, (11, 12)),
        ("ISA", 46, 12, (13, 13)),
        ("1TH", 4, 11, (11, 12)),
        ("1TH", 4, 12, (13, 13)),
        ("1TH", 4, 17, (18, 18)),
        ("2TH", 2, 10, (10, 11)),
        ("2TH", 2, 16, (17, 17)),
        ("JDT", 4, 5, (5, 6)),
        ("JDT", 4, 6, (7, 7)),
        ("JDT", 4, 16, (17, 17)),
        ("SIR", 29, 16, (16, 17)),
        ("SIR", 29, 17, (18, 18)),
        ("SIR", 29, 34, (35, 35)),
        # One Clementine verse split into two Douay verses.
        ("PSA", 15, 10, (10, 10)),
        ("PSA", 15, 11, (10, 10)),
        ("PSA", 125, 7, (6, 6)),
        ("PSA", 135, 27, (26, 26)),
        ("ISA", 45, 24, (23, 23)),
        ("ISA", 45, 26, (25, 25)),
        # Ps 42's boundaries cross mid-verse, so the three Douay verses and the
        # two Clementine verses map to one another as a block.
        ("PSA", 42, 3, (3, 3)),
        ("PSA", 42, 4, (4, 5)),
        ("PSA", 42, 6, (4, 5)),
    ],
)
def test_map_verse_douay_rheims_to_clementine(
    book: str, chapter: int, douay: int, clementine: tuple[int, int]
) -> None:
    """Each Douay verse maps to the Clementine verses it holds."""
    dr = Versification.named("douay-rheims")
    vul = Versification.named("vulgata")
    assert _span(dr, vul, book, chapter, douay) == clementine


@pytest.mark.parametrize(
    ("book", "chapter", "clementine", "douay"),
    [
        ("2SA", 13, 39, (38, 38)),
        ("PSA", 15, 10, (10, 11)),
        ("PSA", 42, 5, (4, 6)),
        ("PSA", 135, 26, (26, 27)),
        ("ISA", 45, 23, (23, 24)),
        ("ISA", 45, 25, (26, 26)),
        ("1TH", 4, 12, (11, 11)),
        ("1TH", 4, 18, (17, 17)),
        ("JDT", 4, 17, (16, 16)),
    ],
)
def test_map_verse_clementine_to_douay_rheims(
    book: str, chapter: int, clementine: int, douay: tuple[int, int]
) -> None:
    """Each Clementine verse maps to the Douay verses that hold it."""
    dr = Versification.named("douay-rheims")
    vul = Versification.named("vulgata")
    assert _span(vul, dr, book, chapter, clementine) == douay


def test_douay_rheims_otherwise_matches_the_clementine() -> None:
    """Outside those fifteen chapters the Douay maps to org as the Clementine does."""
    dr = Versification.named("douay-rheims")
    vul = Versification.named("vulgata")
    org = Versification.named("org")
    assert dr.max_verses.keys() == vul.max_verses.keys()
    for book, chapters in dr.max_verses.items():
        for index, last in enumerate(chapters):
            chapter = index + 1
            if (book, chapter) in _DOUAY_CHAPTERS:
                continue
            assert last == vul.last_verse(book, chapter)
            for verse in range(last + 1):
                for end in (False, True):
                    assert dr.map_verse(
                        book, chapter, verse, org, end=end
                    ) == vul.map_verse(book, chapter, verse, org, end=end)


def test_excluded_verses_loaded(
    tmp_path: pathlib.Path, caplog: pytest.LogCaptureFixture
) -> None:
    """The excludedVerses list accepts single verses and ranges, not subverses."""
    path = tmp_path / "ex.json"
    path.write_text(
        '{"maxVerses": {"PSA": [6, 12]},'
        ' "excludedVerses": ["PSA 2:1-3", "PSA 1:4", "PSA 1:5a"]}'
    )
    with caplog.at_level(logging.WARNING, logger="versiref.versification"):
        v = Versification.from_file(str(path))
    assert [v.is_excluded("PSA", 2, n) for n in range(1, 5)] == [
        True,
        True,
        True,
        False,
    ]
    assert v.is_excluded("PSA", 1, 4)
    assert v.is_excluded("PSAS", 1, 4)
    assert not v.is_excluded("PSA", 1, 5)
    assert "PSA 1:5a" in caplog.text


def test_first_verse() -> None:
    """A chapter begins at its first verse that is not excluded, or a title."""
    vul = Versification.named("vulgata")
    eng = Versification.named("eng")
    org = Versification.named("org")
    assert vul.first_verse("PSA", 50) == 1
    # The Clementine continues Ps 114 and 146 into Ps 115 and 147.
    assert vul.first_verse("PSA", 115) == 10
    assert vul.first_verse("PSA", 147) == 12
    # eng's unnumbered title is its verse 0, which is org's verse 1.
    assert eng.first_verse("PSA", 3) == 0
    assert eng.first_verse("PSA", 1) == 1
    assert org.first_verse("PSA", 3) == 1


def test_nabre_excludes_the_verses_it_does_not_print() -> None:
    """The NABRE omits the familiar text-critical verses, not their successors."""
    nab = Versification.named("nabre")
    for book, chapter, verse in [
        ("MAT", 17, 21),
        ("MRK", 11, 26),
        ("JHN", 5, 4),
        ("ACT", 8, 37),
        ("ROM", 16, 24),
        ("TOB", 11, 12),
        ("SIR", 1, 5),
        ("SIR", 26, 19),
        ("SIR", 26, 27),
    ]:
        assert nab.is_excluded(book, chapter, verse)
    for book, chapter, verse in [
        ("MAT", 17, 22),
        ("JHN", 5, 5),
        ("ROM", 16, 25),
        ("JOB", 10, 2),
        ("SIR", 26, 28),
    ]:
        assert not nab.is_excluded(book, chapter, verse)


def test_eng_two_verse_psalm_titles() -> None:
    """The unnumbered eng title is both org title verses in Ps 51, 52, 54, 60."""
    eng = Versification.named("eng")
    org = Versification.named("org")
    for chapter in (51, 52, 54, 60):
        assert eng.map_verse("PSA", chapter, 0, org) == ("PSA", chapter, 1, "")
        assert eng.map_verse("PSA", chapter, 0, org, end=True) == (
            "PSA",
            chapter,
            2,
            "",
        )
        assert org.map_verse("PSA", chapter, 1, eng) == ("PSA", chapter, 0, "")
        assert org.map_verse("PSA", chapter, 3, eng) == ("PSA", chapter, 1, "")


def test_clementine_psalm_12_verse_divisions() -> None:
    """The Clementine's Ps 12:1 is the Hebrew 13:1-2, and its 12:2-3 are 13:3."""
    vul = Versification.named("vulgata")
    org = Versification.named("org")
    assert vul.map_verse("PSA", 12, 1, org) == ("PSA", 13, 1, "")
    assert vul.map_verse("PSA", 12, 1, org, end=True) == ("PSA", 13, 2, "")
    assert org.map_verse("PSA", 13, 3, vul) == ("PSA", 12, 2, "")
    assert org.map_verse("PSA", 13, 3, vul, end=True) == ("PSA", 12, 3, "")


def _shared_targets(v: Versification) -> set[str]:
    """Return the org verses that more than one one-to-one entry maps to."""
    sources: dict[tuple[str, int, int, str], int] = {}
    for loc, (start, end) in v._map_to_org.items():
        if start == end and loc not in v._multi_to_org and loc[0] != "DAG":
            sources[start] = sources.get(start, 0) + 1
    return {f"{t[0]} {t[1]}:{t[2]}" for t, count in sources.items() if count > 1}


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        # The Clementine's Dan 14:42 has no Greek counterpart and deliberately
        # shares BEL 1:42 with 14:41. The Isaiah pairs straddle a chapter
        # boundary, which a mappedVerses range cannot.
        ("vulgata", {"BEL 1:42", "ISA 8:23", "ISA 63:19"}),
        ("douay-rheims", {"BEL 1:42", "ISA 8:23", "ISA 63:19"}),
        ("nova_vulgata", {"ISA 8:23", "ISA 63:19"}),
        ("eng", set()),
        ("nabre", set()),
        ("cei", set()),
    ],
)
def test_one_to_one_entries_do_not_share_a_target(
    name: str, expected: set[str]
) -> None:
    """Two verses answering to one are one range entry, not two entries.

    As two entries, the later would overwrite the earlier on the way back, so
    the org verse would return to only one of them.
    """
    assert _shared_targets(Versification.named(name)) == expected


def test_merged_entries_map_back_to_both_verses() -> None:
    """An org verse that two Vulgate verses share maps back to both."""
    vul = Versification.named("vulgata")
    org = Versification.named("org")
    assert org.map_verse("NUM", 20, 28, vul) == ("NUM", 20, 28, "")
    assert org.map_verse("NUM", 20, 28, vul, end=True) == ("NUM", 20, 29, "")
    assert org.map_verse("JHN", 6, 51, vul, end=True) == ("JHN", 6, 52, "")
    # The Clementine's Ps 10:1 is the title alone; with 10:2 it is org 11:1.
    assert org.map_verse("PSA", 11, 1, vul) == ("PSA", 10, 1, "")
    assert org.map_verse("PSA", 11, 1, vul, end=True) == ("PSA", 10, 2, "")
    # The Clementine's Isa 9:20 runs into org 9:20, the rest of which is 9:21.
    assert vul.map_verse("ISA", 9, 20, org) == ("ISA", 9, 19, "")
    assert vul.map_verse("ISA", 9, 20, org, end=True) == ("ISA", 9, 20, "")


@pytest.mark.parametrize(
    "name",
    ["rsc", "rso", "lxx", "vulgata", "douay-rheims", "eng", "nova_vulgata", "cei"],
)
def test_psalter_round_trips_through_org(name: str) -> None:
    """Every org psalm verse maps into the versification and back to itself.

    A failure is the signature of a verse the data maps one way but not the
    other: rsc and rso once sent org Ps 87:1 back as Ps 87:2, and the
    Clementine's Ps 55:11 held org 56:11-12 but was mapped to 56:12 alone.
    """
    target = Versification.named(name)
    org = Versification.named("org")
    for chapter in range(1, 151):
        for verse in range(1, org.last_verse("PSA", chapter) + 1):
            there = org.map_verse("PSA", chapter, verse, target)
            if there is None:
                continue
            start = target.map_verse(there[0], there[1], there[2], org)
            end = target.map_verse(there[0], there[1], there[2], org, end=True)
            assert start is not None
            assert end is not None
            assert start[:2] == end[:2] == ("PSA", chapter)
            assert start[2] <= verse <= end[2]


@pytest.mark.parametrize("chapter", [0, -1, 51])
def test_last_verse_of_a_chapter_that_does_not_exist(chapter: int) -> None:
    """Chapter 0 is no more a chapter than one past the end of the book."""
    assert Versification.named("eng").last_verse("GEN", chapter) == -1


@pytest.mark.parametrize(
    ("eng_verse", "org_verse"),
    [
        (("ACT", 19, 40), ("ACT", 19, 40)),
        (("ACT", 19, 41), ("ACT", 19, 40)),
        (("2CO", 13, 12), ("2CO", 13, 12)),
        (("2CO", 13, 13), ("2CO", 13, 12)),
        (("2CO", 13, 14), ("2CO", 13, 13)),
    ],
)
def test_eng_verses_that_divide_one_greek_verse(
    eng_verse: tuple[str, int, int], org_verse: tuple[str, int, int]
) -> None:
    """English Acts 19:40-41 and 2 Cor 13:12-13 are each one verse in org."""
    eng = Versification.named("eng")
    org = Versification.named("org")
    mapped = eng.map_verse(*eng_verse, org)
    assert mapped is not None
    assert mapped[:3] == org_verse


@pytest.mark.parametrize(
    ("org_verse", "first", "last"),
    [
        (("ACT", 19, 40), 40, 41),
        (("2CO", 13, 12), 12, 13),
        (("2CO", 13, 13), 14, 14),
    ],
)
def test_org_verses_that_eng_divides(
    org_verse: tuple[str, int, int], first: int, last: int
) -> None:
    """An org verse that eng divides maps back to both of its parts."""
    eng = Versification.named("eng")
    org = Versification.named("org")
    start = org.map_verse(*org_verse, eng)
    end = org.map_verse(*org_verse, eng, end=True)
    assert start is not None
    assert end is not None
    assert (start[2], end[2]) == (first, last)


def test_named_ignores_case() -> None:
    """An identifier names the same versification however it is capitalized."""
    assert Versification.named("Vulgata") is Versification.named("vulgata")
    assert Versification.named("Vulgata").identifier == "vulgata"


def _versification(tmp_path: pathlib.Path, data: str) -> Versification:
    """Build an unnamed Versification from JSON text."""
    path = tmp_path / "v.json"
    path.write_text(data)
    return Versification.from_file(str(path))


def test_from_file_requires_max_verses(tmp_path: pathlib.Path) -> None:
    """A file without maxVerses does not match the schema."""
    with pytest.raises(ValueError, match="does not match schema"):
        _versification(tmp_path, "{}")


def test_str_without_identifier(tmp_path: pathlib.Path) -> None:
    """An unnamed versification has no concise form to show."""
    v = _versification(tmp_path, '{"maxVerses": {"GEN": [31]}}')
    assert str(v) != 'Versification.named("None")'
    assert "Versification" in str(v)


def test_malformed_entries_are_skipped(
    tmp_path: pathlib.Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Malformed mapping and partial-verse entries are logged and left out."""
    with caplog.at_level(logging.DEBUG, logger="versiref.versification"):
        v = _versification(
            tmp_path,
            """{
              "maxVerses": {"GEN": [31, 25]},
              "mappedVerses": {
                "bogus": "GEN 1:1",
                "GEN 1:5-3": "GEN 1:1",
                "GEN 2:1": "GEN 2:2"
              },
              "partialVerses": {"bogus": ["a"], "GEN 1:1": ["-", "a"]}
            }""",
        )
    assert list(v._map_to_org) == [("GEN", 2, 1, "")]
    assert list(v._partial_verses) == [("GEN", 1, 1)]
    messages = [(r.levelno, r.getMessage()) for r in caplog.records]
    assert messages == [
        (
            logging.WARNING,
            "Skipping malformed mappedVerses entry: 'bogus' -> 'GEN 1:1'",
        ),
        (
            logging.DEBUG,
            "Skipping mappedVerses entry with invalid range: 'GEN 1:5-3' -> 'GEN 1:1'",
        ),
        (logging.WARNING, "Skipping malformed partialVerses entry: 'bogus'"),
    ]


def test_parallel_book_range_is_not_mapped_from_org(tmp_path: pathlib.Path) -> None:
    """A parallel book's unequal range maps to org but nothing maps back to it."""
    v = _versification(
        tmp_path,
        """{
          "maxVerses": {"DAN": [21], "DAG": [21]},
          "mappedVerses": {"DAG 1:1-2": "DAN 1:1"}
        }""",
    )
    assert v._map_to_org[("DAG", 1, 2, "")] == (("DAN", 1, 1, ""), ("DAN", 1, 1, ""))
    assert v._map_from_org == {}


def test_plural_psalms_is_read_as_psalms() -> None:
    """The plural-name key PSAS is taken for the book PSA."""
    lxx = Versification.named("lxx")
    assert lxx.last_verse("PSAS", 150) == lxx.last_verse("PSA", 150) > 0
    assert lxx.first_verse("PSAS", 3) == lxx.first_verse("PSA", 3)
    assert lxx.partial_ordinal("PSAS", 1, 1, "") == 0
    assert lxx.verse_parts("PSAS", 1, 1) == [""]


def test_map_verse_portion_of_unmapped_lettered_verse(tmp_path: pathlib.Path) -> None:
    """A portion of a lettered verse with no mapping maps as its base verse."""
    v = _versification(
        tmp_path,
        """{
          "maxVerses": {"EST": [22, 23, 15, 17]},
          "partialVerses": {"EST 4:17": ["-", "C1", "C2"]}
        }""",
    )
    org = Versification.named("org")
    assert v.map_verse("EST", 4, 17, org, subverse="C2a") == ("EST", 4, 17, "C2a")


@pytest.mark.parametrize("identifier", Versification.available_names())
def test_bundled_versification_loads_without_warnings(
    identifier: str, caplog: pytest.LogCaptureFixture
) -> None:
    """No entry in a bundled versification is skipped as malformed."""
    path = resources.files("versiref").joinpath(
        "data", "versifications", f"{identifier}.json"
    )
    with caplog.at_level(logging.WARNING, logger="versiref.versification"):
        Versification.from_file(str(path), identifier)
    assert not caplog.records


def test_key_revision_loaded(tmp_path: pathlib.Path) -> None:
    """A file's keyRevision is loaded, and a file without one has revision 0."""
    assert Versification.named("org").key_revision >= 1
    v = _versification(tmp_path, '{"keyRevision": 7, "maxVerses": {"GEN": [31]}}')
    assert v.key_revision == 7
    v = _versification(tmp_path, '{"maxVerses": {"GEN": [31]}}')
    assert v.key_revision == 0
    assert Versification().key_revision == 0


@pytest.mark.parametrize("value", ['"1"', "-1", "1.0", "true"])
def test_key_revision_must_be_non_negative_integer(
    tmp_path: pathlib.Path, value: str
) -> None:
    """A keyRevision that is not a non-negative integer is rejected."""
    with pytest.raises(ValueError, match="keyRevision"):
        _versification(tmp_path, f'{{"keyRevision": {value}, "maxVerses": {{}}}}')


# The keyRevision of each bundled versification, and a fingerprint of the data
# that decides its integer verse keys: maxVerses (book order and chapter
# lengths) and partialVerses (subverse ordinals). When this test fails because
# that data changed, increment the file's keyRevision and record the new
# revision and fingerprint here. Software that stored keys under the old
# revision will then refuse them instead of misreading them.
_KEY_FINGERPRINTS = {
    "cei": (1, "9339584423b80c0cab529d5d1a1a112a3015a0eaedf91ad29cc30785ac816adf"),
    "douay-rheims": (
        1,
        "b3d084261748272f9eecfc9ad6fe4c8847ee2772ed580dbf00642c75efcefddf",
    ),
    "eng": (1, "7c4cc32c2703bb5caad29c3db1830997d7d03c3dda1f61cca042425c113336dc"),
    "lxx": (1, "854827c9c910d03e80458fb817794e35677e7cd103ed2226acac1ca35b7f1082"),
    "nabre": (1, "f3eaa8490ff65c6bbb3a6706a7d9a4871d8becb22d4e6671ea5f81da71ca7115"),
    "nova_vulgata": (
        1,
        "fb1eb1986c9718953c66eac68308ae5d9f5ed865e81daeb2412e6b7af02270cd",
    ),
    "org": (1, "943b743722b98af6b3548b3e210438d208397d27bced508afee05bffc45cf8e9"),
    "rsc": (1, "c60fca5bca66230a64cca0796e48e4f86114aa97d7b7bc8fecef42f8c8df3322"),
    "rso": (1, "1fd3a5f9799db156b35a8c023a072ad5b05746c56553f267b670ce1f128c12b4"),
    "vulgata": (
        1,
        "bc8234adad6646450146bb68cc53b9a5cfacddb5eee6dd281b100dab91eedeca",
    ),
}


def test_every_bundled_versification_has_a_key_fingerprint() -> None:
    """Each bundled versification is covered by the key-revision check."""
    assert sorted(_KEY_FINGERPRINTS) == sorted(Versification.available_names())


@pytest.mark.parametrize("identifier", Versification.available_names())
def test_key_revision_bumped_when_key_data_changes(identifier: str) -> None:
    """A change to the data that decides verse keys comes with a new keyRevision."""
    path = resources.files("versiref").joinpath(
        "data", "versifications", f"{identifier}.json"
    )
    data = json.loads(path.read_text(encoding="utf-8"))
    key_data = {
        "maxVerses": data["maxVerses"],
        "partialVerses": dict(sorted(data.get("partialVerses", {}).items())),
    }
    fingerprint = hashlib.sha256(json.dumps(key_data).encode()).hexdigest()
    revision = Versification.named(identifier).key_revision
    recorded_revision, recorded_fingerprint = _KEY_FINGERPRINTS[identifier]
    if fingerprint != recorded_fingerprint:
        assert revision > recorded_revision, (
            f"{identifier}: maxVerses or partialVerses changed; "
            f"increment keyRevision (now {revision}) in {identifier}.json"
        )
    assert (revision, fingerprint) == (recorded_revision, recorded_fingerprint), (
        f"{identifier}: record ({revision}, {fingerprint!r}) in _KEY_FINGERPRINTS"
    )
