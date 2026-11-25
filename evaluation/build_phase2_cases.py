"""Generate fictional reference identities and labelled test pairs from fixed design groups."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SEED = ROOT.parent / "src/screener/fixtures/demo.jsonl"
FAMILIES = [
    ("Camara/Kamara", "Camara", "Kamara"),
    ("Traoré/Traore", "Traoré", "Traore"),
    ("Diarra", "Diarra", "Diara"),
    ("Keïta/Keita", "Keïta", "Keita"),
    ("Coulibaly/Kulibali", "Coulibaly", "Kulibali"),
    ("Diallo/Jallow", "Diallo", "Jallow"),
    ("Touré/Toure", "Touré", "Toure"),
]
GIVEN = ["Nafissa", "Boubacar", "Aminata", "Issouf"]
STEMS = ["Marven", "Sildren", "Velrane", "Corvay"]


def read(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def write(path, items):
    path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in items),
        encoding="utf-8",
    )


def imo(base):
    return base + str(sum(int(x) * w for x, w in zip(base, range(7, 1, -1))) % 10)


def main():
    records = read(SEED)
    legacy = read(ROOT / "cases.jsonl")
    cases = [
        {**r, "group": "legacy", "split": "development", "family": "Phase 1 regression"}
        for r in legacy
    ]

    def add(family, idx, kind, name, props, positives, negatives):
        rid = f"FICT-{len(records) + 1:03d}"
        records.append(
            {
                "id": rid,
                "schema": kind,
                "caption": name,
                "datasets": ["fictional_evaluation"],
                "properties": {"name": [name], **props},
            }
        )
        for truth, examples in [(True, positives), (False, negatives)]:
            for query in examples:
                if isinstance(query, str):
                    query = {"name": query}
                cases.append(
                    {
                        "group": rid,
                        "candidate": rid,
                        "family": family,
                        "split": "test" if idx % 2 else "development",
                        "expected": truth,
                        "query": {"kind": kind, **query},
                    }
                )

    for family, canonical, variant in FAMILIES:
        for i, first in enumerate(GIVEN):
            name = f"{first} {canonical}"
            dob = f"198{i}-03-1{i}"
            add(
                family,
                i,
                "Person",
                name,
                {"birthDate": [dob], "nationality": ["ml"]},
                [
                    f"{first} {variant}",
                    f"{canonical} {first}",
                    {"name": f"{first[0]}. {variant}", "dob": dob},
                ],
                [
                    f"{first[:-2]}li {canonical}",
                    {"name": name, "dob": "1954-10-21"},
                    f"{first} {canonical[:2]}ndari",
                ],
            )

    for i, stem in enumerate(STEMS):
        particle = ["Ag", "Ould", "Ben", "Ibn"][i]
        alt = ["Ag", "Wuld", "Ibn", "Bin"][i]
        other = ["Ould", "Ag", "Ag", "Ould"][i]
        first = ["Moussa", "Idriss", "Yusuf", "Ahmed"][i]
        name = f"{first} {particle} {stem}"
        add(
            "Lineage particles",
            i,
            "Person",
            name,
            {},
            [
                f"{stem} {first} {alt}",
                f"{first} {alt} {stem}",
                f"{first[0]}. {particle} {stem}",
            ],
            [
                f"{first} {other} {stem}",
                f"Nasser {particle} {stem}",
                f"{first} {particle} {stem}ri",
            ],
        )

        ar, latin, short = [
            ("محمد ولد الحسن", "Mohamed Ould Al Hassan", "M. Ould Al Hassan"),
            ("يوسف بن النوري", "Yusuf Ibn Al Nouri", "Y. Ben El Nouri"),
            ("أحمد بن دارواني", "Ahmed Ben Darwani", "A. Bin Darwani"),
            ("موسى ولد الرحيم", "Moussa Ould Al Rahim", "M. Ould El Rahim"),
        ][i]
        add(
            "Arabic script and transliteration",
            i,
            "Person",
            latin,
            {"birthDate": [f"197{i}"]},
            [ar, short, " ".join(reversed(latin.split()))],
            [
                ar.replace("ولد", "بن") if "ولد" in ar else ar.replace("بن", "ولد"),
                {"name": latin, "dob": "1951"},
                latin + " Faridi",
            ],
        )

        surname = ["Kamara", "Diarra", "Toumani", "Sidibé"][i]
        name = f"Mohamed {stem} {surname}"
        add(
            "Common Mohamed surnames",
            i,
            "Person",
            name,
            {"birthDate": [f"197{i}"]},
            [
                f"{surname} Mohammad {stem}",
                f"M. {stem} {surname}",
                {"name": f"Mohamed {surname}", "dob": f"197{i}"},
            ],
            [
                f"Mohamed {surname}",
                f"Mohamed {stem[:-2]}lo {surname}",
                {"name": name, "dob": "1951"},
            ],
        )

        for family, industry, suffix, equivalent, other in [
            ("English legal suffixes", "Freight", "Limited", "Ltd", "Logistics"),
            ("French legal suffixes", "Négoce", "SARL", "S.A.R.L.", "Nautique"),
            (
                "Arabic legal suffixes",
                "للنقل",
                "ذ.م.م",
                "ذات مسؤولية محدودة",
                "للتعدين",
            ),
        ]:
            prefix = (
                stem
                if family[0] != "A"
                else ["ميرفان", "سيلدران", "فيلران", "كورفاي"][i]
            )
            core = f"{prefix} {industry}"
            reg = f"FICT-{industry}-{i}"
            add(
                family,
                i,
                "Organization",
                f"{core} {suffix}",
                {"registrationNumber": [reg]},
                [
                    core,
                    f"{core} {equivalent}",
                    {
                        "name": f"{prefix[0]} {industry}",
                        "id_kind": "registration",
                        "id_value": reg,
                    },
                ],
                [
                    f"{prefix} {other} {suffix}",
                    {
                        "name": f"{core} {suffix}",
                        "id_kind": "registration",
                        "id_value": reg + "9",
                    },
                    f"{prefix} Nord {industry}",
                ],
            )

        name = f"{stem} Sound"
        former = f"{stem} Light"
        identifier = imo(f"7790{i}1")
        add(
            "Vessel former names and IMO",
            i,
            "Vessel",
            name,
            {"previousName": [former], "imoNumber": [identifier]},
            [
                former,
                {"name": "Voyage " + stem, "id_kind": "imo", "id_value": identifier},
                f"{stem} Sond",
            ],
            [
                f"{stem} Coastal",
                {"name": former, "id_kind": "imo", "id_value": imo(f"7790{i}2")},
                f"{stem[:-1]}n Sound",
            ],
        )

    write(ROOT / "phase2_targets.jsonl", records)
    write(ROOT / "phase2_pairs.jsonl", cases)


if __name__ == "__main__":
    main()
