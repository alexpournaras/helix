"""Report PDF: the Markdown parsed into cover callouts, sections, explanation cards and footnotes; a valid PDF out."""
import re

from tests.research_testkit import ResearchTestCase

from app.research import report_pdf as P

REPORT = """# Research report

> **Emergency.** Some of what you describe can be a sign of a medical emergency. Call now.
>
> The safety review rated this case an emergency; you chose to continue the research.

**This is an automated research synthesis of published literature, not a medical diagnosis or medical advice.**

> Outcome: findings. The searched literature gave enough evidence.
> Safety: the safety review rated this case emergency; see Needs medical attention first.
> Readiness for neurology: untested.
> Readiness for mouth_dental: untested.
> Readiness for general: validated.
> Research cut by the token budget: some planned searching was not done.

## In plain words
- A synthetic person reports brief one-sided tingling.[^1][^2]
- A statement was removed here because the study it cited did not support it.

## Possible explanations

### 1. Focal sensory seizures
- Fit to your case: good
- What the literature says: mixed
- Certainty of that evidence: very low
- Brief spells could fit, with very low certainty.[^2]

### 2. Something contradicted
- Fit to your case: unknown
- What the literature says: contradicted
- Certainty of that evidence: low

## Evidence for and against
For:
- One **strong** point with a [link](https://example.org/a?b=1&c=2).

Against:
- A <weak> point & more.

## Bibliography
1. Author A (2024). Title one. doi:10/x
2. Author B (2025). Title two.

## Footnotes
[^1]: Paper 1: "quote one"
[^2]: Paper 2: "quote two – with ünïcödé, ελληνικά"
"""

META = P.Meta(title="Synthetic tingling", investigation_id=7, version=2, date="4 December 2026",
              outcome="findings", level="compact", safety_level="emergency", synthetic=True, profile="budget",
              papers_read=4, tokens=719_000, max_tokens=1_000_000, rounds=1, cost=1.62)


class ParseTests(ResearchTestCase):
    def setUp(self):
        super().setUp()
        self.p = P.parse(REPORT)

    def test_cover_emergency_callouts_and_disclaimer(self):
        self.assertEqual(self.p.kicker, "Research report")
        self.assertEqual(len(self.p.emergency), 2)
        self.assertTrue(self.p.emergency[0].startswith("Some of what you describe"))
        self.assertIn("you chose to continue", self.p.emergency[1])
        self.assertIn("not a medical diagnosis", self.p.disclaimer)
        texts = [c.text for c in self.p.callouts]
        tones = [c.tone for c in self.p.callouts]
        # readiness lines merged by state, in order; the status lines keep their tones
        self.assertEqual(texts[2], "Readiness for neurology, mouth dental: untested.")
        self.assertEqual(texts[3], "Readiness for general: validated.")
        self.assertEqual(tones, ["ok", "bad", "", "", "warn"])

    def test_blocks_footnotes_and_inline_markup(self):
        kinds = [b[0] for b in self.p.blocks]
        self.assertEqual([b[1] for b in self.p.blocks if b[0] == "h2"],
                         ["In plain words", "Possible explanations", "Evidence for and against", "Bibliography"])
        self.assertEqual(kinds.count("h3"), 2)
        self.assertEqual([n for n, _ in self.p.footnotes], ["1", "2"])
        first = self.p.blocks[1][1][0]
        self.assertIn('<super><font color="#e879f9" size="7.5">1,2</font></super>', first)  # adjacent refs joined
        evidence = [b for b in self.p.blocks if b[0] == "ul"][-2:]
        self.assertIn("<b>strong</b>", evidence[0][1][0])
        self.assertIn('<link href="https://example.org/a?b=1&amp;c=2"', evidence[0][1][0])
        self.assertIn("&lt;weak&gt; point &amp; more", evidence[1][1][0])  # escaped, never markup
        ol = next(b for b in self.p.blocks if b[0] == "ol")
        self.assertEqual((len(ol[1]), ol[2]), (2, 1))
        self.assertNotIn("## Footnotes", REPORT.split("## Footnotes")[1])  # the defs are taken out of the body

    def test_value_tones(self):
        self.assertEqual([P.value_tone(v) for v in ("good", "Mixed", "very low", "contradicted", "high")],
                         ["ok", "warn", "", "bad", "ok"])

    def test_no_emergency_and_no_preamble(self):
        p = P.parse("# Research report\n\n## Case summary\n- Only a line.\n")
        self.assertEqual((p.emergency, p.callouts, p.disclaimer), ([], [], ""))
        self.assertEqual(p.blocks[0], ("h2", "Case summary"))


class RenderTests(ResearchTestCase):
    def test_renders_a_pdf_with_pages(self):
        pdf = P.render(REPORT, META)
        self.assertTrue(pdf.startswith(b"%PDF"))
        self.assertGreaterEqual(len(re.findall(rb"/Type /Page\b", pdf)), 1)

    def test_long_report_and_long_card_split_over_pages(self):
        long_card = "\n".join(f"- Point {n} " + "word " * 40 for n in range(80))
        md = REPORT.replace("### 2. Something contradicted", f"### 2. A very long one\n{long_card}\n\n### 3. Next")
        pdf = P.render(md, META)
        self.assertGreater(len(re.findall(rb"/Type /Page\b", pdf)), 3)

    def test_minimal_meta_and_safety_report(self):
        pdf = P.render("# Safety report\n\nWhy it stopped: emergency.\n\n## Safety\n- Level: emergency.\n",
                       P.Meta(title="x" * 300, investigation_id=1, version=1))
        self.assertTrue(pdf.startswith(b"%PDF"))

    def test_nice_date(self):
        self.assertEqual(P.nice_date("2026-12-04T10:10:18Z"), "4 December 2026")
        self.assertEqual(P.nice_date(None), "")
