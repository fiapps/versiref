"""Tests for the RefStyle class."""

import json
import tempfile
from pathlib import Path

import pytest

from versiref import BibleRef, RefParser, Versification
from versiref.ref_style import RefStyle, available_standard_names, standard_names


def test_standard_names_abbreviations() -> None:
    """Test loading standard abbreviations."""
    names = standard_names("en-sbl_abbreviations")
    assert names is not None
    assert names["DEU"] == "Deut"
    assert names["1PE"] == "1 Pet"
    assert names["2MA"] == "2 Macc"


def test_standard_names_full_names() -> None:
    """Test loading standard full names."""
    names = standard_names("en-sbl_names")
    assert names is not None
    assert names["1MA"] == "1 Maccabees"
    assert names["GEN"] == "Genesis"
    assert names["2TI"] == "2 Timothy"


def test_standard_names_nonexistent() -> None:
    """Test that loading a nonexistent names file raises ValueError."""
    with pytest.raises(FileNotFoundError):
        standard_names("nonexistent-file")


def test_style_initialization() -> None:
    """Test that a RefStyle can be initialized with standard names."""
    names = standard_names("en-sbl_abbreviations")
    style = RefStyle(names=names)
    assert style.names["GEN"] == "Gen"
    assert style.recognized_names["Gen"] == "GEN"


# --- from_dict tests ---


def test_from_dict_with_string_names() -> None:
    """Test from_dict with a standard names identifier string."""
    style = RefStyle.from_dict({"names": "en-sbl_abbreviations"})
    assert style.names["GEN"] == "Gen"
    assert style.recognized_names["Gen"] == "GEN"


def test_from_dict_with_dict_names() -> None:
    """Test from_dict with an inline names dictionary."""
    style = RefStyle.from_dict({"names": {"GEN": "Genesis", "EXO": "Exodus"}})
    assert style.names["GEN"] == "Genesis"
    assert style.recognized_names["Genesis"] == "GEN"


def test_from_dict_with_separators() -> None:
    """Test from_dict applies separator overrides."""
    style = RefStyle.from_dict(
        {
            "names": "en-sbl_abbreviations",
            "chapter_verse_separator": ",",
            "range_separator": "-",
            "verse_range_separator": ". ",
            "chapter_separator": " / ",
        }
    )
    assert style.chapter_verse_separator == ","
    assert style.range_separator == "-"
    assert style.verse_range_separator == ". "
    assert style.chapter_separator == " / "


def test_from_dict_missing_names() -> None:
    """Test from_dict raises ValueError when names is missing."""
    with pytest.raises(ValueError, match="names"):
        RefStyle.from_dict({"chapter_verse_separator": ":"})


@pytest.mark.parametrize(
    ("data", "match"),
    [
        (
            {"base": "en-sbl", "chapter_seperator": "; "},
            "Unknown key.*chapter_seperator",
        ),
        ({"base": "en-sbl", "also_recognise": ["en-sbl_names"]}, "also_recognise"),
        ({"base": "en-sbl", "chapter_separator": 5}, "'chapter_separator' must be"),
        ({"names": 5}, "'names' must be"),
        ({"names": {"GEN": 1}}, "'names' must be"),
        ({"base": "en-sbl", "chapter_number_style": "greek"}, "chapter_number_style"),
        ({"base": "en-sbl", "also_recognize": "en-sbl_names"}, "also_recognize"),
        ({"base": "en-sbl", "also_recognize": ["en-sbl_names", 5]}, "also_recognize"),
        ({"base": "en-sbl", "override_names": ["GEN"]}, "override_names"),
        ({"base": 5}, "'base' must be"),
    ],
)
def test_from_dict_rejects_unknown_keys_and_wrong_types(
    data: dict[str, object], match: str
) -> None:
    """A key from_dict doesn't know, or a value of the wrong type, raises ValueError."""
    with pytest.raises(ValueError, match=match):
        RefStyle.from_dict(data)


def test_from_dict_with_base_sets_chapter_number_style() -> None:
    """A base style's chapter_number_style can be overridden."""
    style = RefStyle.from_dict({"base": "en-sbl", "chapter_number_style": "roman"})
    assert style.chapter_number_style == "roman"


def test_from_dict_with_base() -> None:
    """Test from_dict with base inherits names and separators from the base style."""
    base = RefStyle.named("en-sbl")
    style = RefStyle.from_dict({"base": "en-sbl"})
    assert style.names == base.names
    assert style.chapter_verse_separator == base.chapter_verse_separator
    assert style.identifier is None


def test_from_dict_with_base_override() -> None:
    """Test from_dict with base applies separator overrides."""
    style = RefStyle.from_dict(
        {"base": "en-sbl", "chapter_verse_separator": ",", "range_separator": "-"}
    )
    assert style.names == RefStyle.named("en-sbl").names
    assert style.chapter_verse_separator == ","
    assert style.range_separator == "-"


def test_from_dict_with_base_and_also_recognize() -> None:
    """Test from_dict with base processes also_recognize."""
    style = RefStyle.from_dict({"base": "en-sbl", "also_recognize": ["en-sbl_names"]})
    assert style.recognized_names["Genesis"] == "GEN"
    assert style.recognized_names["Gen"] == "GEN"


def test_from_dict_base_and_names_raises() -> None:
    """Test from_dict raises ValueError when both base and names are present."""
    with pytest.raises(ValueError, match="both"):
        RefStyle.from_dict({"base": "en-sbl", "names": "en-sbl_abbreviations"})


def test_from_dict_with_also_recognize_mixed() -> None:
    """Test from_dict processes a mix of string and dict entries."""
    style = RefStyle.from_dict(
        {
            "names": "en-sbl_abbreviations",
            "also_recognize": [
                "en-sbl_names",
                {"Cant": "SNG"},
            ],
        }
    )
    assert style.recognized_names["Genesis"] == "GEN"
    assert style.recognized_names["Cant"] == "SNG"


def test_also_recognized_book_round_trips() -> None:
    """A book the style only recognizes is formatted by its first such name."""
    style = RefStyle.from_dict(
        {
            "base": "la-vetus",
            "also_recognize": [{"Gen.": "2ES", "IV Esdrae": "2ES"}, {"4 Esd.": "2ES"}],
        }
    )
    parser = RefParser(style, Versification.named("vulgata"))
    for text in ("IV Esdrae II, 6", "4 Esd. II, 6"):
        ref = parser.parse(text)
        assert ref is not None
        assert ref.format(style) == "IV Esdrae II, 6"
    assert style.recognized_names["Gen."] == "GEN"


def test_also_recognize_standard_names_fills_gaps() -> None:
    """Recognized names supply missing books without replacing existing names."""
    names = {"GEN": "Gn", "PSA": "Ps."}
    style = RefStyle(names)
    style.also_recognize("en-sbl_names")
    assert style.book_name("GEN") == "Gn"
    assert style.book_name("EXO") == "Exodus"
    assert style.book_name("PSA", plural=True) == "Ps."
    assert style.names == {"GEN": "Gn", "PSA": "Ps."}


def test_override_names_displaces_a_recognized_formatting_name() -> None:
    """An override may take the name that another book was formatted with."""
    style = RefStyle({"GEN": "Gn"})
    style.also_recognize({"Cant": "SNG", "Song": "SNG"})
    assert style.book_name("SNG") == "Cant"
    style.override_names({"ECC": "Cant"})
    assert style.book_name("ECC") == "Cant"
    assert style.book_name("SNG") == "Song"


def test_invalid_reason_names_psalm_151_by_a_recognized_name() -> None:
    """Psalm 151 keeps its number when only recognized_names has the Psalms."""
    style = RefStyle({"GEN": "Gn"})
    style.also_recognize({"Ps": "PSA"})
    ref = BibleRef.for_range("PS2", 1, 99, versification=Versification.named("lxx"))
    reason = ref.invalid_reason(style)
    assert reason is not None
    assert "Ps 151" in reason


def test_cmos_long_abbreviates_tobit_and_judith() -> None:
    """Tobit and Judith have their traditional Chicago abbreviations."""
    style = RefStyle.named("en-cmos_long")
    parser = RefParser(style, Versification.named("eng"))
    for text, full in (("Tob. 4:15", "Tobit 4:15"), ("Jth. 9:11", "Judith 9:11")):
        for source in (text, full):
            ref = parser.parse(source)
            assert ref is not None
            assert ref.format(style) == text


@pytest.mark.parametrize("style_name", ["en-cmos_long", "en-cmos_short"])
def test_cmos_styles_recognize_alternative_apocrypha_names(style_name: str) -> None:
    """Names that Chicago lists as alternatives are recognized."""
    recognized = RefStyle.named(style_name).recognized_names
    assert recognized["Ecclus."] == "SIR"
    assert recognized["Rest of Esther"] == "ESG"
    assert recognized["Prayer of Manasses"] == "MAN"


def test_cmos_long_abbreviates_wisdom_of_solomon() -> None:
    """Wisdom has its documented abbreviation, and the former one still parses."""
    assert RefStyle.named("en-cmos_long").book_name("WIS") == "Wisd. of Sol."
    for name in ("en-cmos_long", "en-cmos_short", "en-nabre", "en-bibleworks"):
        recognized = RefStyle.named(name).recognized_names
        assert recognized["Ws."] == "WIS"
        assert recognized["Wisd. of Sol."] == "WIS"


@pytest.mark.parametrize(
    ("style_name", "book", "name"),
    [
        ("en-cmos_long", "HOS", "Hosea"),
        ("en-cmos_short", "ZEP", "Zep"),
        ("en-cmos_short", "1TI", "1 Tm"),
        ("en-cmos_short", "2TI", "2 Tm"),
        ("en-cmos_short", "SUS", "Sus"),
    ],
)
def test_cmos_styles_use_chicago_names(style_name: str, book: str, name: str) -> None:
    """These books are formatted with the names Chicago gives them."""
    assert RefStyle.named(style_name).book_name(book) == name


# --- override_names tests ---


def test_override_names_swaps_names() -> None:
    """Overrides applied together may swap names between books."""
    style = RefStyle.named("it-cei")
    assert style.names["JON"] == "Gn"
    style.override_names({"GEN": "Gn", "JON": "Gio"})
    assert style.names["GEN"] == "Gn"
    assert style.names["JON"] == "Gio"
    assert style.recognized_names["Gn"] == "GEN"
    assert style.recognized_names["Gio"] == "JON"


def test_override_names_keeps_previous_name_recognized() -> None:
    """A book's previous name still parses as that book."""
    style = RefStyle.named("it-cei")
    style.override_names({"GEN": "Gn", "JON": "Gio"})
    assert style.recognized_names["Gen"] == "GEN"
    assert style.recognized_names["Giona"] == "JON"


def test_override_names_conflict_raises() -> None:
    """A name still used by another book raises, leaving the style unchanged."""
    style = RefStyle.named("it-cei")
    with pytest.raises(ValueError, match="Gn"):
        style.override_names({"GEN": "Gn"})
    assert style.names["GEN"] == "Gen"
    assert style.recognized_names["Gn"] == "JON"


def test_override_names_shared_pair() -> None:
    """PSA and PSAS may share an overridden name, which parses as PSA."""
    style = RefStyle.named("it-cei")
    style.override_names({"PSAS": "Sl", "PSA": "Sl"})
    assert style.names["PSA"] == "Sl"
    assert style.names["PSAS"] == "Sl"
    assert style.recognized_names["Sl"] == "PSA"
    assert style.recognized_names["Sal"] == "PSA"


def test_from_dict_with_override_names() -> None:
    """from_dict applies override_names to a base style."""
    style = RefStyle.from_dict(
        {"base": "it-cei", "override_names": {"GEN": "Gn", "JON": "Gio"}}
    )
    assert style.names["GEN"] == "Gn"
    assert style.recognized_names["Gn"] == "GEN"


def test_from_dict_override_names_before_also_recognize() -> None:
    """also_recognize cannot reclaim a name that override_names assigned."""
    style = RefStyle.from_dict(
        {
            "base": "en-sbl",
            "override_names": {"SNG": "Cant"},
            "also_recognize": [{"Cant": "ECC"}],
        }
    )
    assert style.recognized_names["Cant"] == "SNG"


def test_override_names_parse_and_format() -> None:
    """An overridden name is used for both parsing and formatting."""
    style = RefStyle.named("it-cei")
    style.override_names({"GEN": "Gn", "JON": "Gio"})
    parser = RefParser(style, Versification.named("cei"))
    ref = parser.parse("Gn 1,1")
    assert ref is not None
    assert ref.books() == ["GEN"]
    assert ref.format(style) == "Gn 1,1"
    jon = parser.parse("Gio 2,1")
    assert jon is not None
    assert jon.books() == ["JON"]
    assert jon.format(style) == "Gio 2,1"


# --- from_file tests ---


def test_from_file() -> None:
    """Test from_file loads a JSON file and creates a RefStyle."""
    data = {
        "names": "en-sbl_abbreviations",
        "chapter_verse_separator": ":",
    }
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump(data, f)
        f.flush()
        style = RefStyle.from_file(f.name, identifier="test-style")
    assert style.names["GEN"] == "Gen"
    assert style.identifier == "test-style"
    Path(f.name).unlink()


def test_from_file_without_identifier() -> None:
    """Test from_file without an identifier."""
    data = {"names": "en-sbl_abbreviations"}
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump(data, f)
        f.flush()
        style = RefStyle.from_file(f.name)
    assert style.identifier is None
    Path(f.name).unlink()


# --- identifier and __str__ tests ---


def test_identifier_default_none() -> None:
    """Test that identifier defaults to None."""
    style = RefStyle(names={"GEN": "Gen"})
    assert style.identifier is None


def test_str_with_identifier() -> None:
    """Test __str__ returns named form when identifier is set."""
    style = RefStyle(names={"GEN": "Gen"}, identifier="en-sbl")
    assert str(style) == 'RefStyle.named("en-sbl")'


def test_str_without_identifier() -> None:
    """Test __str__ returns default form when no identifier is set."""
    style = RefStyle(names={"GEN": "Gen"})
    result = str(style)
    assert "RefStyle.named" not in result


# --- named tests ---


def test_named_en_sbl() -> None:
    """Test loading the en-sbl standard style."""
    style = RefStyle.named("en-sbl")
    assert style.names["GEN"] == "Gen"
    assert style.identifier == "en-sbl"
    assert style.chapter_verse_separator == ":"
    assert style.recognized_names["Genesis"] == "GEN"
    assert style.recognized_names["Cant"] == "SNG"
    assert style.recognized_names["Qoheleth"] == "ECC"


def test_named_en_cmos_short() -> None:
    """Test loading the en-cmos_short standard style."""
    style = RefStyle.named("en-cmos_short")
    assert style.identifier == "en-cmos_short"
    assert style.recognized_names["Genesis"] == "GEN"
    assert style.recognized_names["Apocalypse"] == "REV"


def test_named_en_cmos_long() -> None:
    """Test loading the en-cmos_long standard style."""
    style = RefStyle.named("en-cmos_long")
    assert style.identifier == "en-cmos_long"
    assert style.recognized_names["Song of Solomon"] == "SNG"
    assert style.recognized_names["Apocalypse"] == "REV"


def test_named_en_bibleworks() -> None:
    """Test loading the en-bibleworks standard style."""
    style = RefStyle.named("en-bibleworks")
    assert style.identifier == "en-bibleworks"
    assert style.recognized_names["Esg"] == "ESG"
    assert style.recognized_names["Jda"] == "JDG"


def test_named_it_cei() -> None:
    """Test loading the it-cei standard style."""
    style = RefStyle.named("it-cei")
    assert style.identifier == "it-cei"
    assert style.chapter_verse_separator == ","
    assert style.verse_range_separator == "."
    assert style.recognized_names["Genesi"] == "GEN"


def test_named_nonexistent() -> None:
    """Test that loading a nonexistent style raises FileNotFoundError."""
    with pytest.raises(FileNotFoundError):
        RefStyle.named("nonexistent-style")


# --- available_names / available_standard_names tests ---


def test_available_names_discovers_bundled_styles() -> None:
    """available_names() should expose the canonical bundled styles, sorted."""
    available = RefStyle.available_names()
    assert available
    assert available == sorted(available)
    assert {"en-sbl", "it-cei"}.issubset(available)


def test_available_names_filters_by_glob() -> None:
    """available_names() should restrict results to the given glob."""
    english = RefStyle.available_names("en-*")
    italian = RefStyle.available_names("it-*")
    assert english
    assert italian
    assert all(ident.startswith("en-") for ident in english)
    assert all(ident.startswith("it-") for ident in italian)
    assert set(english).isdisjoint(italian)


def test_available_names_glob_no_matches() -> None:
    """A glob that matches nothing should return an empty list."""
    assert RefStyle.available_names("xx-*") == []


def test_available_standard_names_discovers_bundled_files() -> None:
    """available_standard_names() should expose the canonical book-name sets, sorted."""
    available = available_standard_names()
    assert available
    assert available == sorted(available)
    assert {"en-sbl_abbreviations", "en-sbl_names", "it-cei_nomi"}.issubset(available)


def test_available_standard_names_round_trip() -> None:
    """Every identifier from available_standard_names() must load via standard_names()."""
    for ident in available_standard_names():
        standard_names(ident)


def test_available_standard_names_filters_by_glob() -> None:
    """available_standard_names() should restrict results to the given glob."""
    english = available_standard_names("en-*")
    italian = available_standard_names("it-*")
    assert english
    assert italian
    assert all(ident.startswith("en-") for ident in english)
    assert all(ident.startswith("it-") for ident in italian)
    assert set(english).isdisjoint(italian)


def test_available_standard_names_glob_no_matches() -> None:
    """A glob that matches nothing should return an empty list."""
    assert available_standard_names("xx-*") == []


def test_also_recognize_versifications_existing_wins() -> None:
    """also_recognize_versifications keeps existing entries on conflict."""
    style = RefStyle(names=standard_names("en-sbl_abbreviations"))
    style.also_recognize_versifications({"Vulg.": "vulgata"})
    style.also_recognize_versifications({"Vulg.": "nova_vulgata", "LXX": "lxx"})
    assert style.versification_identifiers == {"Vulg.": "vulgata", "LXX": "lxx"}


def test_from_dict_versification_identifiers_names_form() -> None:
    """from_dict reads a versification_identifiers block on a names-based style."""
    style = RefStyle.from_dict(
        {
            "names": "en-sbl_abbreviations",
            "versification_identifiers": {"Vulg.": "vulgata", "LXX": "lxx"},
        }
    )
    assert style.versification_identifiers == {"Vulg.": "vulgata", "LXX": "lxx"}


def test_named_la_cce() -> None:
    """Test loading the Latin Catechism style."""
    style = RefStyle.named("la-cce")
    assert style.identifier == "la-cce"
    assert style.names["JHN"] == "Io"
    assert style.names["JDG"] == "Idc"
    assert style.chapter_number_style == "arabic"
    assert style.chapter_verse_separator == ", "
    # Full Latin names are recognized for parsing
    assert style.recognized_names["Canticum Canticorum"] == "SNG"


def test_named_la_vetus() -> None:
    """Test loading the traditional Latin style."""
    style = RefStyle.named("la-vetus")
    assert style.identifier == "la-vetus"
    assert style.names["MAT"] == "Matth."
    assert style.names["1KI"] == "III Reg."
    assert style.chapter_number_style == "roman"
    # Variant spellings are recognized for parsing
    assert style.recognized_names["Joan."] == "JHN"
    assert style.recognized_names["Ioan."] == "JHN"
    assert style.recognized_names["Ps."] == "PSA"
    assert style.recognized_names["Isaias"] == "ISA"


def test_named_en_douay_rheims() -> None:
    """Test loading the Douay-Rheims style."""
    style = RefStyle.named("en-douay-rheims")
    assert style.identifier == "en-douay-rheims"
    assert style.names["JOS"] == "Jos."
    assert style.names["REV"] == "Apoc."
    # The books of Kings go unabbreviated, as the Douay editions leave them
    assert style.names["1KI"] == "3 Kings"
    # The full Douay-Rheims names are recognized for parsing
    assert style.recognized_names["Josue"] == "JOS"
    assert style.recognized_names["Apocalypse"] == "REV"
    # Douay-Rheims names win over the SBL names where the two disagree
    assert style.recognized_names["1 Kings"] == "1SA"
    assert style.recognized_names["4 Kings"] == "2KI"
    assert style.recognized_names["1 Esdras"] == "EZR"
    # Modern names are recognized too
    assert style.recognized_names["Song of Songs"] == "SNG"
    assert style.recognized_names["Nehemiah"] == "NEH"
    # Variant abbreviations attested in the Douay editions and their era
    assert style.recognized_names["Psal."] == "PSA"
    assert style.recognized_names["Eccli."] == "SIR"
    assert style.recognized_names["Ezec."] == "EZK"
    assert style.recognized_names["1 Mac."] == "1MA"
    # Numbered books are recognized with Roman numerals, as that era wrote them
    assert style.recognized_names["III Kings"] == "1KI"
    assert style.recognized_names["I Cor."] == "1CO"
    assert style.recognized_names["IV Esd."] == "2ES"


def test_invalid_chapter_number_style() -> None:
    """Test that an invalid chapter_number_style raises ValueError."""
    with pytest.raises(ValueError, match="chapter_number_style"):
        RefStyle(names={"GEN": "Gen"}, chapter_number_style="Roman")


def test_format_chapter() -> None:
    """Test rendering chapter numbers in all three styles."""
    arabic = RefStyle(names={"GEN": "Gen"})
    roman = RefStyle(names={"GEN": "Gen"}, chapter_number_style="roman")
    lower = RefStyle(names={"GEN": "Gen"}, chapter_number_style="roman-lower")
    assert arabic.format_chapter(44) == "44"
    assert roman.format_chapter(44) == "XLIV"
    assert lower.format_chapter(44) == "xliv"


def test_available_standard_names_latin() -> None:
    """Test that the Latin book name sets are discoverable."""
    latin = available_standard_names("la-*")
    assert "la-cce_abbreviationes" in latin
    assert "la-vetus_abbreviationes" in latin
    assert "la-nomina" in latin


def test_esther_and_greek_esther_may_share_a_name() -> None:
    """A name shared by EST and ESG is recognized as EST, whichever comes first."""
    assert RefStyle(names={"EST": "Esth", "ESG": "Esth"}).recognized_names == {
        "Esth": "EST"
    }
    assert RefStyle(names={"ESG": "Esth", "EST": "Esth"}).recognized_names == {
        "Esth": "EST"
    }


def test_given_recognized_names_are_kept() -> None:
    """Recognized names passed to the constructor are not derived from names."""
    style = RefStyle(names={"GEN": "Gn"}, recognized_names={"Genesis": "GEN"})
    assert style.recognized_names == {"Genesis": "GEN"}


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ('["GEN"]', "not a dictionary"),
        ('{"GEN": 1}', "all keys and values must be strings"),
    ],
)
def test_standard_names_rejects_malformed_data(
    monkeypatch: pytest.MonkeyPatch, content: str, message: str
) -> None:
    """standard_names() rejects a file that is not a dict of strings."""
    monkeypatch.setattr(Path, "read_text", lambda self, *args, **kwargs: content)
    with pytest.raises(ValueError, match=message):
        standard_names("en-sbl_names")
