"""Avkahada Chakra naming syllables for the 27 nakshatras and four padas.

The mapping follows a commonly used North-Indian Vedic naming convention.
Regional traditions may use spelling/transliteration variants.
"""

NAKSHATRA_PADAS = (
    (("चू", "Chu"), ("चे", "Che"), ("चो", "Cho"), ("ला", "La")),
    (("ली", "Li"), ("लू", "Lu"), ("ले", "Le"), ("लो", "Lo")),
    (("अ", "A"), ("ई", "Ee"), ("उ", "U"), ("ए", "E")),
    (("ओ", "O"), ("वा", "Va"), ("वी", "Vi"), ("वू", "Vu")),
    (("वे", "Ve"), ("वो", "Vo"), ("का", "Ka"), ("की", "Ki")),
    (("कु", "Ku"), ("घ", "Gha"), ("ङ", "Nga"), ("छ", "Chha")),
    (("के", "Ke"), ("को", "Ko"), ("हा", "Ha"), ("ही", "Hi")),
    (("हू", "Hu"), ("हे", "He"), ("हो", "Ho"), ("डा", "Da")),
    (("डी", "Di"), ("डू", "Du"), ("डे", "De"), ("डो", "Do")),
    (("मा", "Ma"), ("मी", "Mi"), ("मू", "Mu"), ("मे", "Me")),
    (("मो", "Mo"), ("टा", "Ta"), ("टी", "Ti"), ("टू", "Tu")),
    (("ते", "Te"), ("तो", "To"), ("पा", "Pa"), ("पी", "Pi")),
    (("पू", "Pu"), ("ष", "Sha"), ("ण", "Na"), ("ठ", "Tha")),
    (("पे", "Pe"), ("पो", "Po"), ("रा", "Ra"), ("री", "Ri")),
    (("रू", "Ru"), ("रे", "Re"), ("रो", "Ro"), ("ता", "Ta")),
    (("ती", "Ti"), ("तू", "Tu"), ("ते", "Te"), ("तो", "To")),
    (("ना", "Na"), ("नी", "Ni"), ("नू", "Nu"), ("ने", "Ne")),
    (("नो", "No"), ("या", "Ya"), ("यी", "Yi"), ("यू", "Yu")),
    (("ये", "Ye"), ("यो", "Yo"), ("भा", "Bha"), ("भी", "Bhi")),
    (("भू", "Bhu"), ("धा", "Dha"), ("फा", "Pha"), ("ढा", "Dha")),
    (("भे", "Bhe"), ("भो", "Bho"), ("जा", "Ja"), ("जी", "Ji")),
    (("जू", "Ju"), ("जे", "Je"), ("जो", "Jo"), ("खी", "Khi")),
    (("गा", "Ga"), ("गी", "Gi"), ("गु", "Gu"), ("गे", "Ge")),
    (("गो", "Go"), ("सा", "Sa"), ("सी", "Si"), ("सू", "Su")),
    (("से", "Se"), ("सो", "So"), ("दा", "Da"), ("दी", "Di")),
    (("दू", "Du"), ("था", "Tha"), ("झा", "Jha"), ("ना", "Na")),
    (("दे", "De"), ("दो", "Do"), ("चा", "Cha"), ("ची", "Chi")),
)


def naming_syllable(nakshatra_number: int, pada: int) -> dict[str, object]:
    """Return the traditional Devanagari and Romanized naming syllable."""
    if not 1 <= nakshatra_number <= 27:
        raise ValueError("Nakshatra number must be between 1 and 27.")
    if not 1 <= pada <= 4:
        raise ValueError("Pada must be between 1 and 4.")
    devanagari, romanized = NAKSHATRA_PADAS[nakshatra_number - 1][pada - 1]
    return {
        "devanagari": devanagari,
        "romanized": romanized,
        "nakshatra_number": nakshatra_number,
        "pada": pada,
        "tradition_note": (
            "Common Avkahada Chakra naming syllable; regional and family "
            "traditions may use spelling variants."
        ),
    }
