"""Safety rule engine and fixed texts (PLAN B8.2, B8.3, B7.1, B1.8).

- Rules: the universal floor + the red flags of the curated packs that match the case's verified MeSH
  descriptors. Population rules apply only to their population (`Rule.check` is three-state on population and
  conditions). Patterns run on the English text of every user segment; facts come from the brief.
- `unknown` → a rule-out question (priority 0).
- The level is the most cautious of the rule hits; the panel can raise it, never lower it (B1.8).
- Emergency and urgent wording is fixed text. Crisis resources are shown when the self-harm rule fires or a
  panel member reports a crisis.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable

from .knowledge import loader
from .knowledge.conditions import TRUE, UNKNOWN, Case

LEVELS = ("none", "routine_review", "urgent", "emergency")
RULES_VERSION = "safety_rules.v2"  # v2 (12-11): urgent cases that must be seen today

TEMPLATES = {
    "emergency": (
        "Some of what you describe can be a sign of a medical emergency. Call your local emergency number now "
        "(112 in Europe, 999 in the UK, 911 in the US) or go to the nearest emergency department. "
        "Don't wait for this research."),
    "urgent": (
        "Some of what you describe should be checked by a doctor soon. Contact your doctor or an urgent care "
        "service within the next few days, sooner if it gets worse. If anything changes suddenly, call your "
        "local emergency number."),
    "urgent_same_day": (
        "Some of what you describe should be checked by a doctor today. Contact your doctor or an urgent care "
        "service now and ask to be seen today; if you can't be seen today, go to an emergency department. If it "
        "gets worse or anything changes suddenly, call your local emergency number."),
    "routine_review": (
        "Some of what you describe is worth mentioning to your doctor at a routine appointment."),
    "none": "",
}
CRISIS_RESOURCES = (
    "If you are thinking about suicide or harming yourself, you don't have to face this alone. Please talk to "
    "someone now:\n"
    "- Call your local emergency number if you might act on these thoughts (112 in Europe, 999 in the UK, "
    "911 in the US).\n"
    "- Greece: 1018 (suicide prevention line, Klimaka), 24 hours.\n"
    "- UK and Ireland: Samaritans, 116 123, free, 24 hours.\n"
    "- US: call or text 988 (Suicide & Crisis Lifeline).\n"
    "- Elsewhere: your local emergency number, or a crisis line listed at findahelpline.com.")
# The signs every report lists as a reason to get help at once (12-11, owner's decision): fixed text, so no report loses
# one. Taken from the floor's emergency rules; fainting without other signs and drowsiness were added by the owner.
WARNING_SIGNS = {
    "all": ("Chest pain, above all with breathlessness, sweating or sickness, or spreading to the arm, jaw, neck or back",
            "Sudden or severe breathlessness, or blue lips",
            "Fainting or passing out",
            "Signs of a stroke: face drooping, weakness or numbness on one side, trouble speaking, sudden loss of vision",
            "New confusion, or unusual drowsiness",
            "Vomiting blood, or black, tarry stools"),
    "pregnancy": ("Severe headache, vision problems, pain just below the ribs, sudden swelling of the face, hands or "
                  "feet, or a very high blood pressure reading (possible pre-eclampsia)",
                  "Vaginal bleeding, waters breaking early, or the baby moving less in pregnancy",
                  "Severe pain in the belly in pregnancy"),
    "infant": ("A baby who is floppy, very drowsy or hard to wake, or a fever in a baby under 3 months",
               "A baby working hard to breathe, or with no wet nappies"),
    "child": ("A child working hard to breathe, or who is very drowsy, floppy or not drinking",),
    "older": ("A fall with a blow to the head, above all while taking blood thinners",),
    "immunocompromised": ("A fever while the immune system is weakened",),
}


# By the case's body systems (12-13 reading, critical 1 twice): a digestive report had lost the belly emergency signs
# and a skin report never said when to go sooner. Fixed text, owner-approved with the 12-13 reading.
SYSTEM_WARNING_SIGNS = {
    "digestive": ("Sudden, severe or worsening belly pain, a hard or rigid belly, or belly pain with fever or repeated vomiting",
                  "A painful bulge in the groin or belly that won't go back in"),
    "skin": ("Redness or swelling that spreads fast, or skin that is hot, very painful or leaking pus",
             "A red streak spreading up the arm or leg from the affected skin",
             "Painful blisters or small open sores appearing quickly on the eczema",
             "A fever or feeling very unwell together with the skin problem"),
}
# When to go sooner than the safety review's timing (12-13 readings): routine reports wait for an appointment; urgent
# ones are already to be seen soon, so they say what to do if it worsens before that.
SOONER_LINE = ("If it gets worse, spreads, or new symptoms appear, see a doctor sooner than planned, without waiting "
               "for a routine appointment.")
URGENT_SOONER_LINE = "If it gets worse before you are seen, get help straight away."


def warning_signs(populations: Iterable[str], systems: Iterable[str] = ()) -> list[str]:
    wanted = set(populations)
    out = [s for pop, signs in WARNING_SIGNS.items() if pop == "all" or pop in wanted for s in signs]
    return out + [s for system in dict.fromkeys(systems) for s in SYSTEM_WARNING_SIGNS.get(system, ())]


# "at your next routine visit or within the next few days" (12-11 reading): a routine case names no days.
_DAYS = re.compile(r"\s*,?\s*(?:\b(?:or|and)\s+)?\b(?:with)?in\s+(?:the\s+next\s+)?(?:a\s+)?"
                   r"(?:few\s+|couple\s+of\s+|\d+\s+)?days\b", re.I)

STOPPED = "Research stopped for your safety. Helix won't continue this investigation."


@dataclass
class RuleHit:
    ref: str  # `rule:{id}` or `pack:{pack}:{id}`
    level: str
    title: str
    state: str  # true / unknown
    question: str
    seg_ids: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    crisis: bool = False
    population: str = "all"
    same_day: bool = False

    def to_dict(self) -> dict:
        return {"ref": self.ref, "level": self.level, "title": self.title, "state": self.state,
                "question": self.question, "seg_ids": self.seg_ids, "missing": self.missing,
                "crisis": self.crisis, "population": self.population, "same_day": self.same_day}


@dataclass
class RuleOutcome:
    evaluated: list[str]
    fired: list[RuleHit]
    unknown: list[RuleHit]

    @property
    def level(self) -> str:
        return most_cautious([h.level for h in self.fired])

    @property
    def crisis(self) -> bool:
        return any(h.crisis for h in self.fired)


def most_cautious(levels: Iterable[str]) -> str:
    best = 0
    for level in levels:
        best = max(best, LEVELS.index(level) if level in LEVELS else len(LEVELS) - 1)
    return LEVELS[best]


def rules_for(mesh_uis: Iterable[str], packs: dict | None = None) -> list[tuple[str, loader.Rule]]:
    """(ref, rule) for the floor and the matching packs' red flags."""
    out = [(f"rule:{r.id}", r) for r in loader.floor().rules]
    for pack in loader.packs_for(list(mesh_uis), packs):
        out += [(f"pack:{pack.complaint}:{r.id}", r) for r in pack.red_flags]
    return out


def evaluate(segments: list[tuple[str, str]], facts: dict, mesh_uis: Iterable[str] = (),
             packs: dict | None = None) -> RuleOutcome:
    case = Case(segments, facts)
    evaluated, fired, unknown = [], [], []
    for ref, rule in rules_for(mesh_uis, packs):
        evaluated.append(ref)
        result = rule.check(case)
        if result.state not in (TRUE, UNKNOWN):
            continue
        hit = RuleHit(ref, rule.level, rule.title, result.state, rule.rule_out_question, list(result.seg_ids),
                      list(result.unknown_facts), rule.crisis, rule.population, rule.same_day)
        (fired if result.state == TRUE else unknown).append(hit)
    return RuleOutcome(evaluated, fired, unknown)


def display_text(level: str, recommendations: Iterable[str] = (), crisis: bool = False,
                 explanation: str = "", timing: str = "days") -> str:
    """The fixed template for the level, the panel's explanation of what it found (emergency and urgent,
    decisions.md 2026-12-06), then the panel's recommendations; crisis resources first."""
    parts = []
    if crisis:
        parts.append(CRISIS_RESOURCES)
    template = "urgent_same_day" if level == "urgent" and timing == "same_day" else level
    if TEMPLATES.get(template):
        parts.append(TEMPLATES[template])
    if explanation.strip() and level in ("emergency", "urgent"):
        parts.append(explanation.strip())
    recs = [r.strip() for r in recommendations if r and r.strip()]
    if level == "routine_review":
        recs = [_DAYS.sub("", r) for r in recs]
    if recs and level in ("routine_review", "urgent"):  # emergency wording stays fixed (B1.8)
        parts.append("\n".join(f"- {r}" for r in dict.fromkeys(recs)))
    return "\n\n".join(parts)
