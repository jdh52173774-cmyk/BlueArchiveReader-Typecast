"""User-supplied speaker routing. Exact normalized names only, no fuzzy guesses."""
from dataclasses import dataclass
import re
from character_voices import CHARACTER_VOICES

DEFAULT_VOICE_ID = "tc_676cda78bde49be9d17f38e0"


@dataclass(frozen=True)
class VoiceRule:
    voice_id: str
    label: str
    slower_by: float = 1.0
    pitch: int = 0
    tempo_override: float | None = None

    def tempo(self, base=1.15):
        return (self.tempo_override if self.tempo_override is not None
                else round(base / self.slower_by, 6))


def normalize_speaker(text):
    first = next((line.strip() for line in text.splitlines() if line.strip()), "")
    # Cosmetic variant suffixes don't change a character's assigned voice.
    first = re.sub(r"\s*[\(（\[【][^\)）\]】]*[\)）\]】]\s*$", "", first)
    # Preserve OCR-inserted spaces inside an exact registered name/alias.
    # Otherwise discard affiliation or other text after the first whitespace.
    compact = re.sub(r"\s+", "", first)
    if compact in VOICE_RULES or compact in ALIASES:
        first = compact
    else:
        parts = first.split()
        first = parts[0] if parts else ""
    return first.strip(" :：\"'“”‘’")[:40]


def build_voice_rules(settings):
    """Build independent immutable rules; no group/default tuning inheritance."""
    rules = {}
    for name, (voice_id, tempo, pitch) in settings.items():
        if not re.fullmatch(r"tc_[a-f0-9]{24}", voice_id):
            raise ValueError(f"Invalid voice ID for {name}")
        if type(pitch) is not int or not -12 <= pitch <= 12:
            raise ValueError(f"Invalid pitch for {name}")
        if type(tempo) not in (int, float) or not .5 <= tempo <= 2:
            raise ValueError(f"Invalid tempo for {name}")
        rules[name] = VoiceRule(voice_id, name, pitch=pitch, tempo_override=tempo)
    return rules


VOICE_RULES = build_voice_rules(CHARACTER_VOICES)

# Explicit, unambiguous expanded speaker labels; no partial/fuzzy name matching.
ALIASES = {
    "검은양복": "검은", "히죽히죽교수": "히죽히죽", "pmc": "PMC",
    "하나": "히나",  # User-confirmed OCR confusion; exact label only.
    "사기": "사키",  # Speaker labels only; never rewrite dialogue.
    "제리노": "체리노",  # User-confirmed name OCR confusion.
    "이부기": "이부키",  # User-confirmed name OCR confusion.
    "하마리": "히마리",  # Speaker labels only.
    "토기": "토키",  # Speaker labels only.
    "고큦트": "골공트",  # Speaker labels only.
    "게혠나": "게헨나",
    "게헌!나": "게헨나",
}
# User-approved name-only ㅊ→ㅈ OCR aliases for every registered ㅊ name.
# Keep vowels/final consonants unchanged; never override an actual registered
# name or an existing explicit alias.
for _name in VOICE_RULES:
    _first = ord(_name[0]) - 0xAC00
    if 0 <= _first < 11172 and _first // 588 == 14:
        _misread = chr(ord(_name[0]) - 2 * 588) + _name[1:]
        if _misread not in VOICE_RULES:
            ALIASES.setdefault(_misread, _name)

DEFAULT_RULE = VoiceRule(DEFAULT_VOICE_ID, "기본 · 고급스러운 목소리")

# Raw OCR sometimes joins the blue affiliation label to the white name.
# Remove only a complete known affiliation, never arbitrary text after a name.
AFFILIATIONS = {
    "미식연구회", "게임개발부", "총학생회", "선도부", "급양부", "세미나",
    "흥신소68", "대책위원회", "보충수업부", "만마전", "정의실현부",
    "시스터후드", "구호기사단", "도서부", "방과후디저트부", "인술연구부",
    "음양부", "수행부", "매화원", "미화부", "백화요란분쟁조정위원회",
}


def canonical_speaker(text):
    name = normalize_speaker(text)
    name = ALIASES.get(name, name)
    if name in VOICE_RULES:
        return name
    for candidate in sorted(set(VOICE_RULES) | set(ALIASES), key=len, reverse=True):
        if name.startswith(candidate):
            suffix = name[len(candidate):].lstrip("|｜·ㆍ:：/-")
            if suffix in AFFILIATIONS:
                return ALIASES.get(candidate, candidate)
    return name


def voice_for(text):
    return VOICE_RULES.get(canonical_speaker(text), DEFAULT_RULE)


def known_speaker(text):
    return canonical_speaker(text) in VOICE_RULES


class PageSpeaker:
    """Keep a confirmed known speaker stable only within one page epoch."""
    def __init__(self):
        self.epoch = None
        self.confirmed = None

    def resolve(self, epoch, text):
        if epoch != self.epoch:
            self.epoch = epoch
            self.confirmed = None
        return self.confirmed if self.confirmed is not None else canonical_speaker(text)

    def confirm(self, epoch, text):
        name = self.resolve(epoch, text)
        if known_speaker(name):
            self.confirmed = name
