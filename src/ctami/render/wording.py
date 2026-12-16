"""Every wording rule on the flyer. Sentences are fixed; only these choices vary."""

from decimal import Decimal

from ctami.numbers import round_to

MONTH_NAMES = {
    "Jan": "January", "Feb": "February", "Mar": "March", "Apr": "April", "May": "May",
    "Jun": "June", "Jul": "July", "Aug": "August", "Sep": "September", "Oct": "October",
    "Nov": "November", "Dec": "December",
}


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


def partial_year_note(town: str, year: int, months: str) -> str:
    """Jan-Sep -> "January through September"; "Oct only"; or "7 months"."""
    if "-" in months:
        first, last = months.split("-")
        covered = f"from {MONTH_NAMES[first]} through {MONTH_NAMES[last]} only"
    elif months.endswith(" only"):
        covered = f"from {MONTH_NAMES[months.split()[0]]} only"
    else:
        covered = f"from only {months}"
    return f"The state’s {year} data for {town} has usable sales {covered}."


def pooled_note(year: int) -> str:
    return f"Fewer than 20 usable sales in {year}, so this combines {year - 1} through {year + 1}."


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
