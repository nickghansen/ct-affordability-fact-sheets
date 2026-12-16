"""Every wording rule on the flyer. Sentences are fixed; only these choices vary."""

from decimal import Decimal

from ctami.config import Ladder
from ctami.numbers import round_to


def possessive(name: str) -> str:
    """Branford's, but Windsor Locks' for names ending in s."""
    return f"{name}’" if name.endswith("s") else f"{name}’s"


def whole_percent(value: Decimal) -> str:
    """Nearest whole percent of the value in town_metrics.csv, half up: 50.5 -> 51%."""
    return f"{round_to(value, 1)}%"


def price_headline(town: str, base: str, base_year: int, latest: str, latest_year: int,
                   change: Decimal) -> str:
    """has risen from / has fallen from, or stayed at when the change is exactly 0.0%."""
    subject = f"{possessive(town)} median recorded residential sale price"
    if change == 0:
        return f"{subject} was about the same in {latest_year} ({latest}) as in {base_year} ({base})."
    verb = "risen" if change > 0 else "fallen"
    return f"{subject} has {verb} from {base} in {base_year} to {latest} in {latest_year}."


def price_fact(base_year: int, latest_year: int, change: Decimal) -> str:
    """increased / decreased by approximately N%, or changed by less than 1%."""
    subject = "The median recorded residential sale price"
    size = round_to(abs(change), 1)
    if size == 0:
        return f"{subject} changed by less than 1% between {base_year} and {latest_year}."
    verb = "increased" if change > 0 else "decreased"
    return f"{subject} {verb} approximately {size}% between {base_year} and {latest_year}."


def sale_years_note(town: str, base_year: int, latest_year: int, usual: tuple[int, int]) -> str:
    """Says what the years mean and, if they are not the usual pair, why not."""
    text = (
        f"Years run October through September: {base_year} is October {base_year - 1} through "
        f"September {base_year}, and {latest_year} is October {latest_year - 1} through "
        f"September {latest_year}."
    )
    if (base_year, latest_year) != tuple(usual):
        text += (
            f" Most towns compare {usual[0]} and {usual[1]}, but the state’s data for {town} is "
            "incomplete for that comparison."
        )
    return text


def ladder_method(ladder: Ladder) -> str:
    """How the 1-person median is worked out, for the method set in build.yaml."""
    if ladder.method == "published_50_limit_doubled":
        return "twice HUD’s published 1-person very low income (50%) limit"
    return f"{whole_percent(ladder.one_person_factor * 100)} of HUD’s published 4-person median"


def area_name(hud_name: str) -> str:
    """"New Haven, CT MSA" -> "the New Haven, CT metropolitan area"; planning regions keep their name."""
    if hud_name.endswith(" MSA"):
        return f"the {hud_name.removesuffix(' MSA')} metropolitan area"
    return f"the {hud_name.removesuffix(', CT')}"


def area_sentence(town: str, area: str, others: list[str], limits_differ: bool) -> str:
    """List the other towns alphabetically; warn if their limits are not all the same."""
    text = (
        f"HUD sets income limits by area. {town} is in {area_name(area)}, which also includes: "
        f"{', '.join(sorted(others))}."
    )
    if limits_differ:
        text += " HUD’s income limits are not the same for every town in this area."
    return text
