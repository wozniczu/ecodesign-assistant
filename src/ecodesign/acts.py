"""The regulations covered by the assistant."""

from dataclasses import dataclass
from typing import Literal

Lang = Literal["pl", "en"]
LANGS: tuple[Lang, ...] = ("pl", "en")


@dataclass(frozen=True)
class Act:
    number: str  # "2019/2021", as people cite it
    celex: str  # the exact version that is indexed
    topic: dict[Lang, str]


# Consolidated versions (celex starts with 0) include all amendments and corrections up to the date
# in the number. A correction can apply from an earlier date than its publication: 2023/1670 from
# 2025-06-20 already contains Regulation 2025/2006, published in December 2025.
ACTS = (
    Act(
        "2019/2021",
        "02019R2021-20210501",
        {
            "pl": "ekoprojekt wyświetlaczy elektronicznych (telewizory, monitory)",
            "en": "ecodesign of electronic displays (televisions, monitors)",
        },
    ),
    Act(
        "2019/2013",
        "02019R2013-20210501",
        {
            "pl": "etykiety energetyczne wyświetlaczy elektronicznych (telewizory, monitory)",
            "en": "energy labelling of electronic displays (televisions, monitors)",
        },
    ),
    Act(
        "2023/826",
        "02023R0826-20251124",
        {
            "pl": "ekoprojekt: zużycie energii w trybie czuwania, wyłączenia i czuwania sieciowego",
            "en": "ecodesign: energy use in standby, off mode and networked standby",
        },
    ),
    Act(
        "2023/1670",
        "02023R1670-20250620",
        {
            "pl": "ekoprojekt smartfonów, telefonów komórkowych i bezprzewodowych oraz tabletów",
            "en": "ecodesign of smartphones, mobile and cordless phones and tablets",
        },
    ),
    Act(
        "2023/1669",
        "02023R1669-20260510",
        {
            "pl": "etykiety energetyczne smartfonów i tabletów",
            "en": "energy labelling of smartphones and tablets",
        },
    ),
)


def act_url(celex: str, lang: Lang) -> str:
    return f"https://eur-lex.europa.eu/legal-content/{lang.upper()}/TXT/?uri=CELEX:{celex}"
