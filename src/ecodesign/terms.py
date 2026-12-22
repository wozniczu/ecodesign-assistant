"""Words for keyword search.

PostgreSQL has no Polish dictionary, so inflected forms are matched by their first letters:
"telewizor", "telewizory" and "telewizorów" all become "telewi".
"""

import re
import unicodedata

_STEM = 6
_TOKEN = re.compile(r"\d+(?:[.,/]\d+)*|[^\W\d_]+")


def terms(text: str) -> list[str]:
    plain = unicodedata.normalize("NFKD", text.lower().replace("ł", "l"))
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    return [t.replace(",", ".") if t[0].isdigit() else t[:_STEM] for t in _TOKEN.findall(plain)]
