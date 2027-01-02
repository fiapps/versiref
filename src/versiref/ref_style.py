"""RefStyle definitions for Bible reference formatting and parsing.

This module provides the RefStyle class which defines how Bible references
are converted to and from strings.
"""

import fnmatch
import json
import warnings
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from importlib import resources
from typing import cast

from versiref.roman import int_to_roman

_CHAPTER_NUMBER_STYLES = ("arabic", "roman", "roman-lower")


def _is_str_dict(value: object) -> bool:
    return isinstance(value, dict) and all(
        isinstance(k, str) and isinstance(v, str) for k, v in value.items()
    )


def _is_str(value: object) -> bool:
    return isinstance(value, str)


_SEPARATOR_KEYS = (
    "chapter_verse_separator",
    "range_separator",
    "following_verse",
    "following_verses",
    "verse_range_separator",
    "chapter_separator",
)

_FIELD_KEYS = (*_SEPARATOR_KEYS, "chapter_number_style")

# Each key RefStyle.from_dict accepts, with a test of its value and the
# description of the expected type that an error message gives.
_STYLE_KEYS: dict[str, tuple[Callable[[object], bool], str]] = {
    **dict.fromkeys(_SEPARATOR_KEYS, (_is_str, "a string")),
    "chapter_number_style": (
        lambda v: v in _CHAPTER_NUMBER_STYLES,
        f"one of {', '.join(_CHAPTER_NUMBER_STYLES)}",
    ),
    "names": (
        lambda v: isinstance(v, str) or _is_str_dict(v),
        "a string or a dict of strings",
    ),
    "base": (_is_str, "a string"),
    "override_names": (_is_str_dict, "a dict of strings"),
    "also_recognize": (
        lambda v: (
            isinstance(v, list)
            and all(isinstance(e, str) or _is_str_dict(e) for e in v)
        ),
        "a list of strings and dicts of strings",
    ),
    "versification_identifiers": (_is_str_dict, "a dict of strings"),
    "chapter_letters": (lambda v: True, "anything"),
}


def _invert(d: dict[str, str]) -> dict[str, str]:
    """Invert an ID->name dictionary, resolving conflicts if possible.

    In the event of a PSA/PSAS conflict or a EST/ESG conflict, the former of the
    pair is preferred. Any other conflict will raise a ValueError.
    """
    inverted: dict[str, str] = {}
    for k, v in d.items():
        if v in inverted:
            if inverted[v] == "PSA" or inverted[v] == "PSAS":
                inverted[v] = "PSA"
            elif inverted[v] == "EST" or inverted[v] == "ESG":
                inverted[v] = "EST"
            else:
                raise ValueError(f"Both {inverted[v]} and {k} are abbreviated as {v}.")
        else:
            inverted[v] = k
    return inverted


@dataclass
class RefStyle:
    """Defines how a BibleRef is converted to and from strings.

    A RefStyle primarily holds data that specifies the formatting conventions
    for Bible references. Formatting and parsing is done by other classes
    that use a RefStyle as a specification.

    Attributes:
        names: Maps Bible book IDs to string abbreviations or full names.
            A PS2 entry is recognized when parsing (BibleWorks' "Psx 1:1"
            is Psalm 151:1) but never used for formatting, where Psalm 151
            takes the PSA name; it is moved out of names into
            recognized_names.
        chapter_verse_separator: Separates chapter number from verse ranges
        range_separator: Separates the ends of a range. Defaults to an en dash.
        following_verse: indicates the range ends at the verse following the start
        following_verses: indicates the range continues for an unspecified number of verses
        verse_range_separator: Separates ranges of verses in a single chapter
        chapter_separator: Separates ranges of verses in different chapters
        chapter_number_style: How chapter numbers are written: "arabic"
            (default), "roman" (uppercase Roman numerals, e.g. "XLIV"), or
            "roman-lower" (lowercase, e.g. "xliv"). Verse numbers are always
            Arabic.
        recognized_names: Maps abbreviations/names to Bible book IDs for parsing.
            The first name given for a book that is missing from names is also
            used to format it.
        versification_identifiers: Maps a trailing designator (e.g. "Vulg.",
            "(LXX)") to a versification id string (e.g. "vulgata", "lxx"). A
            parser uses these to recognize a designator at the end of a reference
            and apply the named versification to it.
        identifier: optional name for the style

    """

    names: dict[str, str]
    chapter_verse_separator: str = ":"
    range_separator: str = "–"
    following_verse: str = "f"
    following_verses: str = "ff"
    verse_range_separator: str = ", "
    chapter_separator: str = "; "
    chapter_number_style: str = "arabic"
    recognized_names: dict[str, str] = field(default_factory=dict)
    versification_identifiers: dict[str, str] = field(default_factory=dict)
    identifier: str | None = None

    def __post_init__(self) -> None:
        """Initialize recognized_names if not provided.

        By default, recognized_names is the inverse of names, allowing
        parsing of the same abbreviations used for formatting.

        Raises:
            ValueError: If chapter_number_style is not one of the allowed
                values.

        """
        if self.chapter_number_style not in _CHAPTER_NUMBER_STYLES:
            raise ValueError(
                f"Invalid chapter_number_style: {self.chapter_number_style!r} "
                f"(expected one of {', '.join(_CHAPTER_NUMBER_STYLES)})"
            )
        separate_psalm = self.names.get("PS2")
        if separate_psalm is not None:
            self.names = {
                book: name for book, name in self.names.items() if book != "PS2"
            }
        if not self.recognized_names:
            self.recognized_names = _invert(self.names)
            if separate_psalm is not None:
                # Another book's claim to the name comes first.
                self.recognized_names.setdefault(separate_psalm, "PS2")

    def __str__(self) -> str:
        """Return a string representation of this style.

        If an identifier is set, returns a concise form: RefStyle.named("identifier")
        Otherwise, returns the default representation.

        Returns:
            A string representation of this style

        """
        if self.identifier:
            return f'RefStyle.named("{self.identifier}")'
        return object.__str__(self)

    def book_name(self, book_id: str, plural: bool = False) -> str:
        """Return the name used to format a book.

        A book missing from names takes the first of the recognized_names
        that stands for it.

        Args:
            book_id: The book to name.
            plural: If True, name the Psalms in the plural ("Pss" rather than
                "Ps"), where the style has such a name under the key "PSAS".
                It has no effect on other books.

        Returns:
            The book's name in this style.

        Raises:
            ValueError: If the style neither names nor recognizes the book.

        """
        if book_id == "PS2":
            book_id = "PSA"
        if plural and book_id == "PSA" and "PSAS" in self.names:
            return self.names["PSAS"]
        if book_id in self.names:
            return self.names[book_id]
        for name, recognized_id in self.recognized_names.items():
            if recognized_id == book_id:
                return name
        raise ValueError(f"Unknown book ID: {book_id}")

    def format_chapter(self, chapter: int) -> str:
        """Render a chapter number according to the style's chapter_number_style.

        Args:
            chapter: The chapter number to render.

        Returns:
            The chapter number as a string.

        """
        if self.chapter_number_style == "roman":
            return int_to_roman(chapter)
        elif self.chapter_number_style == "roman-lower":
            return int_to_roman(chapter).lower()
        else:
            return str(chapter)

    def also_recognize(self, names: dict[str, str] | str) -> None:
        """Add a set of book names to the recognized_names mapping.

        In the event of a conflict, the existing name will be preferred. A book
        that the style has no name for is formatted with the first name it is
        recognized by (see :meth:`book_name`).

        Args:
            names: Either a dictionary mapping names or abbreviations to book IDs,
                or a string that names a standard set of names, e.g.,
                "en-sbl_abbreviations".

        """
        if isinstance(names, str):
            names = _invert(standard_names(names))
        self.recognized_names.update(
            {
                name: id
                for name, id in names.items()
                if name not in self.recognized_names
            }
        )

    def override_names(self, names: dict[str, str]) -> None:
        """Replace the names of some books.

        Each new name becomes the book's name for formatting and is recognized
        as that book when parsing, displacing any book that recognized it
        before. A book's previous name remains recognized. The overrides are
        applied together, so two books may swap names.

        Args:
            names: A dictionary mapping book IDs to their new names or
                abbreviations.

        A PS2 name is only recognized, since Psalm 151 is formatted under the
        PSA name.

        Raises:
            ValueError: If two books would then share a name, apart from
                PSA/PSAS and EST/ESG. The style is left unchanged.

        """
        separate_psalm = names.get("PS2")
        names = {book: name for book, name in names.items() if book != "PS2"}
        new_names = {**self.names, **names}
        inverted = _invert(new_names)
        if separate_psalm is not None and separate_psalm in inverted:
            raise ValueError(
                f"Both {inverted[separate_psalm]} and PS2 are abbreviated as "
                f"{separate_psalm}."
            )
        self.names = new_names
        for name in names.values():
            self.recognized_names[name] = inverted[name]
        if separate_psalm is not None:
            self.recognized_names[separate_psalm] = "PS2"

    def also_recognize_versifications(self, mapping: dict[str, str]) -> None:
        """Add designators to the versification_identifiers mapping.

        In the event of a conflict, the existing entry will be preferred. This
        lets a base style's designators win over a derived style's, mirroring
        :meth:`also_recognize`.

        Args:
            mapping: A dictionary mapping trailing designators (e.g. "Vulg.")
                to versification id strings (e.g. "vulgata").

        """
        self.versification_identifiers.update(
            {
                designator: id
                for designator, id in mapping.items()
                if designator not in self.versification_identifiers
            }
        )

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> "RefStyle":
        """Create an instance from a dictionary.

        Args:
            data: A dictionary with either a "names" key (string identifier or
                dict mapping book IDs to names) or a "base" key (identifier of a
                standard style to inherit from), but not both. Optional separator
                fields override the defaults (or the base style's values), an
                optional "override_names" dict maps book IDs to names that
                replace their existing ones (see :meth:`override_names`), an
                optional "also_recognize" list adds extra recognized names, which
                also serve to format books the style does not otherwise name
                (see :meth:`also_recognize`), and an
                optional "versification_identifiers" dict maps trailing
                designators to versification id strings (existing entries win, so
                a base style's designators are preserved).

                A "chapter_letters" key, which styles once used for the
                NABRE's lettered chapters of Esther, is ignored with a
                FutureWarning: the versification now supplies them.

        Raises:
            ValueError: If neither "names" nor "base" is present, if both are,
                if a key is not one of those above, if a value has the wrong
                type, or if "override_names" would give two books the same name.

        Returns:
            A newly constructed RefStyle

        """
        for key, value in data.items():
            if key not in _STYLE_KEYS:
                raise ValueError(f"Unknown key in RefStyle data: {key!r}")
            is_valid, expected = _STYLE_KEYS[key]
            if not is_valid(value):
                raise ValueError(f"RefStyle data {key!r} must be {expected}")

        if "names" in data and "base" in data:
            raise ValueError("RefStyle data must not include both 'names' and 'base'")
        if "base" in data:
            style = cls.named(cast(str, data["base"]))
            style.identifier = None
        else:
            if "names" not in data:
                raise ValueError("RefStyle data must include 'names' or 'base'")
            names_value = cast(str | dict[str, str], data["names"])
            names = (
                standard_names(names_value)
                if isinstance(names_value, str)
                else dict(names_value)
            )
            style = cls(names=names)
        for key in _FIELD_KEYS:
            if key in data:
                setattr(style, key, data[key])

        if "chapter_letters" in data:
            warnings.warn(
                'The "chapter_letters" key of a style definition is ignored and '
                "can be removed: lettered chapters now come from the "
                'versification (use "nabre" for the NABRE\'s Esther A–F).',
                FutureWarning,
                stacklevel=2,
            )

        if "override_names" in data:
            style.override_names(cast(dict[str, str], data["override_names"]))
        for entry in cast(list[str | dict[str, str]], data.get("also_recognize", [])):
            style.also_recognize(entry)
        if "versification_identifiers" in data:
            style.also_recognize_versifications(
                cast(dict[str, str], data["versification_identifiers"])
            )

        return style

    @classmethod
    def from_file(cls, file_path: str, identifier: str | None = None) -> "RefStyle":
        """Create an instance from a JSON file.

        Args:
            file_path: Path to a JSON file containing style data.
            identifier: Optional identifier to store in the constructed RefStyle.

        Raises:
            FileNotFoundError: If file_path does not exist.
            json.JSONDecodeError: If file_path is not well-formed JSON.
            ValueError: If the data is missing required fields.

        Returns:
            A newly constructed RefStyle

        """
        with open(file_path, encoding="utf-8") as f:
            data = json.load(f)
        style = cls.from_dict(data)
        style.identifier = identifier
        return style

    @classmethod
    def named(cls, identifier: str) -> "RefStyle":
        """Create an instance of a standard style.

        Constructs an instance by loading JSON data from the package's data
        directory.

        Args:
            identifier: Standard style identifier. Some common values:

                - "en-sbl" — SBL (Society of Biblical Literature)
                - "en-nabre" — SBL, also recognizing the CMOS names
                - "en-cmos_short" — Chicago Manual of Style, short abbreviations
                - "en-cmos_long" — Chicago Manual of Style, long abbreviations
                - "en-douay-rheims" — Douay-Rheims abbreviations (Jos.,
                  3 Kings, Apoc.), for use with the "douay-rheims" versification
                - "it-cei" — Italian CEI (Conferenza Episcopale Italiana)
                - "la-cce" — Latin, Catechismus Catholicae Ecclesiae abbreviations
                - "la-vetus" — Latin, traditional abbreviations with Roman-numeral
                  chapters (as in the Patrologia Latina and similar editions)

                Call :meth:`available_names` for the full list of bundled
                identifiers.

        Raises:
            FileNotFoundError: If the named style doesn't exist.
            json.JSONDecodeError: If the file contains invalid JSON.
            ValueError: If the JSON is not in the expected format.

        Returns:
            A newly constructed RefStyle

        """
        filename = f"{identifier}.json"
        path = resources.files("versiref").joinpath("data", "styles", filename)
        if path.is_file():
            return cls.from_file(str(path), identifier)
        else:
            raise FileNotFoundError(f"Unknown style identifier: {identifier}")

    @classmethod
    def available_names(cls, pattern: str = "*") -> list[str]:
        """Return the identifiers accepted by :meth:`named`.

        Discovered by listing the JSON files in the package's bundled
        style data directory.

        Args:
            pattern: Optional :mod:`fnmatch`-style glob applied to each
                identifier (the JSON filename without its extension).
                Defaults to ``"*"``, which matches every bundled style.
                Useful for restricting results by language prefix, e.g.
                ``"en-*"`` or ``"it-*"``.

        Returns:
            A sorted list of identifiers that can be passed to ``named()``.

        """
        directory = resources.files("versiref").joinpath("data", "styles")
        stems = (
            entry.name.removesuffix(".json")
            for entry in directory.iterdir()
            if entry.is_file() and entry.name.endswith(".json")
        )
        return sorted(s for s in stems if fnmatch.fnmatchcase(s, pattern))


def standard_names(identifier: str) -> dict[str, str]:
    """Load and return a standard set of book names.

    These can be passed to RefStyle(). Since the return value is freshly
    created, it can be modified to customize the abbreviations (e.g,
    names["SNG"] = "Cant") without fear of changing the set of names for other
    callers.

    Args:
        identifier: Identifier for the names file. Some common values:

            - "en-sbl_abbreviations" — SBL abbreviations (e.g., "Josh", "1 Kgs")
            - "en-sbl_names" — SBL full names (e.g., "Joshua", "1 Kings")
            - "en-cmos_short" — Chicago Manual of Style short forms (e.g., "Jo", "1 Kgs")
            - "en-cmos_long" — Chicago Manual of Style long forms (e.g., "Josh.", "1 Kings")
            - "en-douay-rheims_names" — Douay-Rheims names (e.g., "Josue", "3 Kings")
            - "en-douay-rheims_abbreviations" — Douay-Rheims abbreviations
              (e.g., "Jos.", "3 Kgs.")
            - "it-cei_abbreviazioni" — Italian CEI abbreviations (e.g., "Gs", "1Re")
            - "it-cei_nomi" — Italian CEI full names (e.g., "Giosuè", "1 Re")
            - "la-cce_abbreviationes" — Latin abbreviations of the Catechismus
              Catholicae Ecclesiae (e.g., "Ios", "1 Reg")
            - "la-vetus_abbreviationes" — traditional Latin abbreviations
              (e.g., "Judic.", "III Reg.")
            - "la-nomina" — full Latin book names (e.g., "Iosue", "Canticum
              Canticorum")

            Call :func:`available_standard_names` for the full list of
            bundled identifiers.

    Returns:
        A dictionary mapping book IDs to names or abbreviations.

    Raises:
        FileNotFoundError: If the names file doesn't exist
        json.JSONDecodeError: If the file contains invalid JSON
        ValueError: If the JSON is not in the expected format.
            The latter two represent internal errors in the package.

    """
    # Use importlib.resources to find the file
    data = json.loads(
        resources.files("versiref")
        .joinpath("data", "book_names", f"{identifier}.json")
        .read_text()
    )
    if not isinstance(data, dict):
        raise ValueError(f"Invalid format in {identifier}.json: not a dictionary")
    if not all(isinstance(k, str) and isinstance(v, str) for k, v in data.items()):
        raise ValueError(
            f"Invalid format in {identifier}.json: all keys and values must be strings"
        )
    return data


def available_standard_names(pattern: str = "*") -> list[str]:
    """Return the identifiers accepted by :func:`standard_names`.

    Discovered by listing the JSON files in the package's bundled book
    names data directory.

    Args:
        pattern: Optional :mod:`fnmatch`-style glob applied to each
            identifier (the JSON filename without its extension).
            Defaults to ``"*"``, which matches every bundled set.
            Useful for restricting results by language prefix, e.g.
            ``"en-*"`` or ``"it-*"``.

    Returns:
        A sorted list of identifiers that can be passed to ``standard_names()``.

    """
    directory = resources.files("versiref").joinpath("data", "book_names")
    stems = (
        entry.name.removesuffix(".json")
        for entry in directory.iterdir()
        if entry.is_file() and entry.name.endswith(".json")
    )
    return sorted(s for s in stems if fnmatch.fnmatchcase(s, pattern))
