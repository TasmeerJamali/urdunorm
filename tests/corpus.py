"""A small corpus of real Urdu used by the property tests.

Real sentences, not synthetic strings. Synthetic input passes character rules
that break on actual text, because actual text mixes scripts, punctuation, and
numerals in the same line.

Nothing here is generated. If you add a line, it must be Urdu you would defend
to a native speaker.
"""

from __future__ import annotations

#: Plain declarative Urdu.
SENTENCES: tuple[str, ...] = (
    "پاکستان جنوبی ایشیا کا ایک ملک ہے۔",
    "میں کل لاہور جا رہا ہوں۔",
    "اس کا گھر یہاں سے بہت دور ہے۔",
    "کیا آپ نے کھانا کھا لیا؟",
    "ہاں، میں نے کھا لیا ہے۔",
    "بھائی نے دودھ اور پھول خریدے۔",
    "لڑکا ٹماٹر لے کر گھر آیا۔",
    "ڈاکٹر صاحب نے دوا لکھ دی۔",
    "یہ کتاب بہت اچھی ہے، اسے پڑھیے۔",
    "اردو زبان کی اپنی ایک تہذیب ہے۔",
    "آج موسم بہت خوشگوار ہے۔",
    "ہمیں اپنے حقوق کے لیے آواز اٹھانی چاہیے۔",
    "دونوں ملکوں کے درمیان بات چیت ہوئی۔",
    "کہاں جا رہے ہیں آپ؟",
    "نہیں، مجھے کچھ نہیں چاہیے۔",
)

#: Sentences carrying the spelling variants the lexicon exists to fix.
VARIANT_SENTENCES: tuple[str, ...] = (
    "یہ کتاب بچوں کیلئے ہے۔",
    "اسلئے ہم نے فیصلہ بدل دیا۔",
    "اسکا نام احمد ہے۔",
    "انکو یہ بات پسند نہیں آئی۔",
    "جسکی وجہ سے دیر ہو گئی۔",
    "کیوں کہ وقت کم تھا۔",
    "جب کہ دوسری جانب صورتحال مختلف تھی۔",
    "ہمیں اسکے بارے میں کچھ نہیں معلوم۔",
)

#: Code-switched Urdu, which is most spoken Urdu.
CODE_SWITCHED: tuple[str, ...] = (
    "میں نے Computer Science میں admission لیا ہے۔",
    "Cricket match کل شام شروع ہوگا۔",
    "اس کا mobile number مجھے نہیں پتہ۔",
    "Doctor نے کہا کہ rest کرو۔",
    "میں office سے directly آ رہا ہوں۔",
)

#: Numerals in all three systems, and dates.
NUMERIC: tuple[str, ...] = (
    "۱۹۹۸ میں پاکستان نے ایٹمی تجربہ کیا۔",
    "قیمت 2500 روپے ہے۔",
    "١٥ فیصد اضافہ ہوا۔",
    "شرح نمو 3.5 فیصد رہی۔",
    "آبادی 22 کروڑ سے زیادہ ہے۔",
)

#: Text that has been through a bad pipeline: Arabic keyboard characters,
#: presentation forms, zero-width junk, tatweel, stray diacritics.
DIRTY: tuple[str, ...] = (
    "كتاب علي كي دكان مين هي",  # typed on an Arabic keyboard throughout
    "ﻻہور ﺍﻳﮏ ﺑﮍﺍ ﺷﮩﺮ ﮨﮯ",  # presentation forms
    "کــتاب کــا صــفحہ",  # tatweel
    "مُحَمَّد صَاحِب",  # fully vocalized
    "یہ​ایک‌جملہ‍ہے",  # zero-width junk
    "لہٰذا ہمیں محتاط رہنا چاہیے",  # superscript alef
    "مکتبة القاہرة",  # teh marbuta
    "﻿پہلی سطر",  # BOM
)

#: Adversarial: strings that a careless normalizer empties, splits, or crashes on.
EDGE_CASES: tuple[str, ...] = (
    "ا",
    "۔",
    "؟؟؟",
    "،،،",
    "   ",
    "\t\n",
    "123",
    "۱۲۳",
    "!!!",
    "a",
    "ھ",
    "ں",
    "آ",
    "ئ",
    "ؤ",
    "ے",
    "کوئی",
    "جاؤ",
    "بھ",
    "بہ",
)

#: Every non-empty Urdu string in the corpus, for the "no mode empties this" test.
ALL_URDU: tuple[str, ...] = (
    SENTENCES + VARIANT_SENTENCES + CODE_SWITCHED + NUMERIC + DIRTY
)

#: Everything, including the edge cases that are allowed to normalize to empty.
EVERYTHING: tuple[str, ...] = ALL_URDU + EDGE_CASES
