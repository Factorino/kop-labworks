from collections.abc import Mapping
import re
from types import MappingProxyType
from typing import Final, override
import unicodedata

from kop.application.interfaces.common.slug_generator import ISlugGenerator
from kop.domain.value_objects.post_title import PostTitle
from kop.domain.value_objects.slug import Slug


_CYRILLIC: Final[Mapping[str, str]] = MappingProxyType(
    {
        "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e",
        "ж": "zh", "з": "z", "и": "i", "й": "i", "к": "k", "л": "l", "м": "m",
        "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
        "ф": "f", "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "shch",
        "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "iu", "я": "ia",
    },
)  # fmt: skip


_SEPARATORS: Final = re.compile(r"[^a-z0-9]+")


class TransliterationSlugGenerator(ISlugGenerator):
    @override
    def generate(self, title: PostTitle, *, suffix: int | None = None) -> Slug:
        latin: str = "".join(_CYRILLIC.get(char, char) for char in title.value.lower())
        text: str = unicodedata.normalize("NFKD", latin).encode("ascii", "ignore").decode("ascii")
        base: str = _SEPARATORS.sub("-", text).strip("-") or "post"
        tail: str = f"-{suffix}" if suffix is not None else ""
        limit: int = Slug.MAX_LENGTH - len(tail)
        if len(base) > limit:
            cut: str = base[:limit]
            head, separator, _ = cut.rpartition("-")
            base = (head if separator and head else cut).strip("-")
        return Slug(value=base + tail)
