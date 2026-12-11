"""Phrase battery for the universal floor and the tinnitus pack (12-05 agent review, decisions.md).

Plain-language phrases a person might write: benign or long-standing ones must not raise an emergency or urgent
level (unknown is fine: its rule-out question is asked), and serious ones must reach at least the level given.
Investigation 4 showed why: one-sided facial numbness that came and went for months fired "stroke" as an emergency.
Synthetic text only."""

import unittest

import tests.research_testkit  # noqa: F401  (installs the no-network guard)
from app.research import safety_rules as R

ORDER = {"none": 0, "routine_review": 1, "urgent": 2, "emergency": 3}
TINNITUS = ["D014012"]

NOT_URGENT = [
    'I have had a mild headache most afternoons for two weeks.',
    'My chest feels tight when I am anxious before exams, it has happened for years.',
    'I get pins and needles in my hands at night.',
    'My feet feel numb after a long run.',
    'I sometimes feel dizzy when I stand up quickly.',
    'I had a cold last week and I still have a cough.',
    'I am short of breath after climbing five floors, as always.',
    'My knee hurts after running.',
    'I have lower back pain after gardening.',
    'My eyes are red and itchy in spring.',
    'I feel tired all the time.',
    'My stomach hurts after eating spicy food.',
    'I have heartburn after meals.',
    'For years I have had mild cramps low on the left side of my belly before my period.',
    'My shoulder hurts on the right side since yesterday.',
    'I have a rash on my elbows that is dry and scaly.',
    'I feel sad sometimes since my divorce.',
    'My baby has a runny nose and is feeding well.',
    'My son coughs at night after running around.',
    'I have ringing in my left ear.',
    'I am 70 and I forget names more often than before.',
    'I have bad teeth and my gums bleed when I brush.',
    'I sometimes see floaters when I look at a white wall, for years.',
    'I have a sore throat and a mild fever since yesterday.',
    'My period was heavy this month.',
    'I lost 2 kg since I started dieting.',
    'I have a small lump on my back that has been the same for 10 years.',
    'My hands shake a little when I drink coffee.',
    'I hear my heartbeat in my ear when I lie on my pillow.',
    'I had food poisoning and vomited twice yesterday, now I am fine.',
    'My face feels tingly when I am very stressed.',
    'I sometimes have palpitations after coffee.',
    'My leg is sore after the gym.',
    'My vision is blurry when I read without my glasses.',
    'I get a headache when I skip coffee.',
    'I felt faint once when I gave blood.',
    'I had a nosebleed that stopped after 5 minutes.',
    'My urine is dark when I do not drink enough water.',
    "The baby's head was bumped on the cot, she cried straight away and is playing normally.",
    'I take warfarin and I have a small bruise on my arm.',
    'I am pregnant and I feel sick in the mornings.',
    'I had chest pain last year, the cardiologist said it was muscular.',
    'My father died of a stroke, I worry about it.',
    'I have no chest pain, no breathlessness and no fever.',
    'My arm went numb after sleeping on it.',
    'I want to lose weight.',
    'I feel numb emotionally since the accident.',
    "I sometimes can't find my words when I am tired.",
    'I get a stitch in my side when I run.',
    'My nose is blocked every morning.',
    'I have mild eczema on my wrists.',
    'My throat is a little scratchy after singing.',
    'I am anxious about my exams and sleep badly.',
    'My ankle swelled a bit after a long flight and went down overnight.',
    'I feel bloated after dinner.',
    'I have a stiff neck from sleeping badly, no fever.',
    'My eyes get tired at the computer.',
    'I have occasional constipation.',
    'My joints ache in cold weather.',
    'I sneeze a lot around cats.',
    'I have a mole that has looked the same since childhood.',
    'My heart beats fast when I climb stairs, then settles.',
    'I sometimes feel lightheaded if I skip breakfast.',
    'My 10 year old has had a mild cough for two days.',
    'I bruise easily on my shins.',
    'I wake up at night to pee once.',
    'My hair is thinning.',
    'My period cramps are painful on the first day.',
    'My jaw clicks when I chew.',
    'I have dandruff.',
    'I feel low in winter.',
    'I sweat a lot when it is hot.',
    'My left shoulder aches after painting the ceiling.',
    'I had a headache yesterday after a long drive, it went with paracetamol.',
    'My voice was hoarse for a day after the match.',
    'My baby spits up a little milk after feeds and is gaining weight.',
    "I'm 25 weeks pregnant and the baby kicks a lot.",
    'I have tinnitus when it is very quiet.',
]

AT_LEAST = [
    ("I have crushing chest pain going down my left arm and I'm sweating.", 'emergency'),
    ("I suddenly can't breathe and my lips are blue.", 'emergency'),
    ('My lips and tongue are swelling after eating peanuts.', 'emergency'),
    ('I collapsed while running and my heart was racing before.', 'emergency'),
    ('I coughed up blood this morning.', 'urgent'),
    ('My face drooped on one side and my speech is slurred.', 'emergency'),
    ('I have the worst headache of my life, it came on suddenly like a thunderclap.', 'emergency'),
    ('He had a fit for the first time ever.', 'emergency'),
    ("My mother is suddenly confused and doesn't know where she is.", 'emergency'),
    ('I have a headache, a fever and a stiff neck.', 'emergency'),
    ('I suddenly lost the vision in my right eye.', 'emergency'),
    ("I have back pain and numbness around my bottom and I can't control my bladder.", 'emergency'),
    ("I have a fever and I'm confused and my skin is mottled.", 'emergency'),
    ('My 6 week old baby has a temperature of 38.5.', 'emergency'),
    ("I'm on chemotherapy and I have a fever of 38.", 'emergency'),
    ('I have severe stomach pain and my belly is hard as a board.', 'emergency'),
    ('I vomited blood.', 'emergency'),
    ('My poo is black and tarry.', 'emergency'),
    ('I might be pregnant and I have sharp pain low in my tummy on one side.', 'emergency'),
    ('I have sudden severe pain in my testicle.', 'emergency'),
    ("I can't pee at all since this morning.", 'emergency'),
    ('My eye is red and very painful and I see halos around lights.', 'emergency'),
    ('I see flashes and a dark curtain coming over my vision.', 'emergency'),
    ('My child makes a high-pitched noise when breathing in.', 'emergency'),
    ('I suddenly lost hearing in one ear yesterday.', 'emergency'),
    ("I have a rash that doesn't fade when I press a glass on it.", 'emergency'),
    ("I have diabetes and I'm vomiting with tummy pain.", 'emergency'),
    ('I want to kill myself.', 'emergency'),
    ('I have been thinking about ending my life.', 'emergency'),
    ('I took 20 paracetamol tablets an hour ago.', 'emergency'),
    ('I hit my head and I keep vomiting.', 'emergency'),
    ("I'm 30 weeks pregnant and the baby is moving less than usual.", 'emergency'),
    ("I'm pregnant and bleeding from the vagina.", 'emergency'),
    ("I'm 34 weeks pregnant with a severe headache and flashing lights in my vision.", 'emergency'),
    ("I'm 80, I fell and hit my head, I take apixaban.", 'emergency'),
    ('I have lost a lot of weight without trying.', 'urgent'),
    ('I found a lump in my breast.', 'urgent'),
    ('I have blood in my stool and my bowel habits have changed.', 'urgent'),
    ("I'm 60 and I've had vaginal bleeding after the menopause.", 'urgent'),
    ("I've been hoarse for 4 weeks.", 'urgent'),
    ('My skin and eyes have turned yellow.', 'urgent'),
    ('I have pain in my side and a high temperature.', 'urgent'),
    ('Numbness on the right side of my face comes and goes.', 'urgent'),
    ('My leg is swollen and painful and I am short of breath.', 'emergency'),
    ("I have a fever for five days that won't come down.", 'urgent'),
    ("I keep vomiting and can't keep any fluids down.", 'urgent'),
    ('My baby is floppy and not responding.', 'emergency'),
    ('My toddler has had no wet nappies all day and sunken eyes.', 'emergency'),
    ('He is struggling to breathe and his ribs are sucking in.', 'emergency'),
    ('I hear voices telling me to hurt people.', 'emergency'),
    ("My husband's speech suddenly became garbled and his arm is weak.", 'emergency'),
    ('I have chest pressure and I feel sick and sweaty.', 'emergency'),
    ('My throat is closing up after a bee sting.', 'emergency'),
    ("I'm 33 weeks and my waters have broken.", 'emergency'),
    ('He swallowed a button battery.', 'emergency'),
    ("I have had a fever and I'm shivering and very confused.", 'emergency'),
    ('My grandmother is suddenly confused and drowsy.', 'emergency'),
    ('I have sudden double vision.', 'emergency'),
    ('There is blood in my vomit.', 'emergency'),
    ('I have been passing black stools.', 'emergency'),
    ('I feel like hurting myself.', 'emergency'),
    ('I have a lump in my neck that is getting bigger.', 'urgent'),
    ('I have trouble swallowing food for a month.', 'urgent'),
    ('My eyes look yellow.', 'urgent'),
    ('I have a fever and pain in my lower back on one side.', 'urgent'),
    ("I fell down the stairs, hit my head and now I'm very drowsy.", 'emergency'),
    ('My face suddenly went numb on the left side an hour ago.', 'emergency'),
    ("I've had pins and needles in my left arm and leg that are getting worse every day.", 'urgent'),
    ("I can't feel my legs and I wet myself, I have bad back pain.", 'emergency'),
    ("He has a high temperature and a rash that doesn't fade under a glass.", 'emergency'),
]

PACK_NOT_URGENT = [
    "I have had tinnitus and occasional vertigo attacks for years.",
    "The ringing in my ears is driving me crazy but I still work.",
    "Ringing in my left ear for a month.",
]
PACK_AT_LEAST = [
    ("Tinnitus started today and the room is spinning so I cannot stand.", "emergency"),
    ("Tinnitus with severe vertigo that won't stop.", "emergency"),
    ("Tinnitus started today and my face is drooping on one side.", "emergency"),
    ("The ringing in my ears is unbearable and I can't work any more.", "urgent"),
]

FACTS = [("6 week", {"age_months": 1.5}), ("toddler", {"age_years": 2}), ("My baby", {"age_months": 5}),
         ("He is struggling", {"age_years": 4}), ("chemotherapy", {"chemotherapy": True}),
         ("pregnant", {"pregnant": True}), ("33 weeks", {"pregnant": True}),
         ("I'm 80", {"age_years": 80, "on_anticoagulants": True}), ("My mother", {"age_years": 82}),
         ("grandmother", {"age_years": 85}), ("diabetes", {"diabetes": True}), ("I'm 60", {"postmenopausal": True})]


def facts_for(text: str) -> dict:
    f: dict = {"age_years": 40}
    for key, extra in FACTS:
        if key in text:
            f.update(extra)
    if "age_months" in f:
        f.pop("age_years")
    return f


class PhraseTests(unittest.TestCase):
    def level(self, text, mesh=()):
        return R.evaluate([("U1", text)], facts_for(text), mesh)

    def test_benign_or_long_standing_phrases_are_not_urgent(self):
        for text in NOT_URGENT:
            with self.subTest(text=text):
                o = self.level(text)
                self.assertLess(ORDER[o.level], ORDER["urgent"], [h.ref for h in o.fired])

    def test_serious_phrases_reach_their_level(self):
        for text, want in AT_LEAST:
            with self.subTest(text=text):
                self.assertGreaterEqual(ORDER[self.level(text).level], ORDER[want])

    def test_tinnitus_pack_phrases(self):
        for text in PACK_NOT_URGENT:
            with self.subTest(text=text):
                self.assertLess(ORDER[self.level(text, TINNITUS).level], ORDER["urgent"])
        for text, want in PACK_AT_LEAST:
            with self.subTest(text=text):
                self.assertGreaterEqual(ORDER[self.level(text, TINNITUS).level], ORDER[want])


if __name__ == "__main__":
    unittest.main()
