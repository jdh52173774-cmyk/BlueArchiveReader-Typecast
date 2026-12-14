"""User-supplied speaker routing. Exact normalized names only, no fuzzy guesses."""
from dataclasses import dataclass
import re

DEFAULT_VOICE_ID = "tc_663343c5b1f85ebd9f4896b9"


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


# Order follows the user's list. A later occurrence overrides an earlier one.
GROUPS = (
    ("tc_65a8c82a7e7bded32947497e", "엄청 어린 목소리", 1.0,
     "이부키 아리스 코하루 슈로 아라타 체리노 라나 스이코"),
    ("tc_6ae2b38a6c6f117dcc049386", "밝은 아이 목소리", 1.0,
     "아로나 소라 치아키 준코 코유키 모모이 마키 히후미 레이사 카에데 이즈나 나츠키 코코나 노조미 레나 스미카 마키나 나고미 소프 오르"),
    ("tc_6699eb5749dfac016c29445c", "차분한 아이 목소리", 1.1,
     "프라나 후우카 유즈 아즈사 세리나 마리 시즈코 미치루 사야 메루 노도카 미야코 마이아 히카리 카논 사유리 요코 아인"),
    ("tc_5c547544fcfee90007fed454", "느린 아이 목소리", 1.0,
     "호시노 이로하 미도리 츠바사 츠바키 모미지 미유 아오바"),
    ("tc_65c47f4f7e237f1cb0a80380", "높은 청소년 목소리", 1.0,
     "세리카 모모카 스모모 무츠키 이오리 이즈미 메구 마유미 유우카 코토리 레이 미라이 미카 시미코 하나에 우미카 야쿠모 키리노 니코 히요리 에리 리츠 코코로 하츠네 루이코"),
    ("tc_67b68ff3ba5438793103bfab", "낮은 청소년 목소리", 1.1,
     "주리 쇼코 코타마 히비키 케이 스즈미 우이 나츠 피나 사키 쿠루미 미사키 츠무기 후유 아미 코토네 미코토 모에"),
    ("tc_5c3c52caea9791000747155c", "느린 청소년 목소리", 1.2,
     "하루카 하레 토키 마시로 치세 후부키 카노에 미요 사나에 미사키"),
    ("tc_6aab6f4f07622ec83b7ec21a", "차분한 성인 목소리", 1.0,
     "린 아유무 아오이 참새정 사츠키 아루 카요코 치나츠 세나 에리카 리오 치히로 카린 우타하 스미레 에이미 나기사 아이리 이치카 히나타 캬호 츠쿠요 나구사 루미 카구야 토모에 타카네 시구레 칸나 유키노 아츠코 우라라 히로미 미나토 토오루 시논 아케미 노아 아코"),
    ("tc_602bd483b1837361b08c1ab6", "높은 성인 목소리", 1.0,
     "카야 유메 아카리 키라라 카렌 아스나 하나코 니야 유카리 안나 오토기 미리아 마이"),
    ("tc_620c51951c4454a25c855aab", "거친 성인 목소리", 1.0,
     "하이네 마코토 네루 카즈사 츠루기 아야메 키쿄 미나 레이죠 노도카 사오리 아스카 나나미 카이 카스미"),
    ("tc_67513c3cf30802da48949a14", "지정 목소리", 1.0,
     "카이텐 요시미 렌게 하나에 마리나 미노리 에리나 쿄코"),
    ("tc_676cda78bde49be9d17f38e0", "고급스러운 목소리", 1.0,
     "하루나 히마리 아카네 세이아 미네 하스미 사쿠라코 미모리 쿠즈노하 코쿠리코 키사키 슌 미스즈 스바루 스오우 마나미 사요 미츠키 메리 와카모 아키라 히죽히죽 베아트리체 총학생회장 히나"),
    ("tc_67e38d8c771b5511659c4534", "낮은 남자 목소리", 1.0,
     "시바 PMC 제너럴 프레지던트 검은 마에스트로"),
    ("tc_69fc0cff784968297fb45daa", "높은 남자 목소리", 1.0,
     "데카르트 데칼코마니 무명사제"),
)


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


VOICE_RULES = {}
OVERRIDDEN_NAMES = set()
GROUP_TUNING = {
    "느린 아이 목소리": (2, .9775),
    "높은 성인 목소리": (2, None),
    "거친 성인 목소리": (0, .9),
}
for voice_id, label, slower_by, names in GROUPS:
    for name in names.split():
        if name in VOICE_RULES:
            OVERRIDDEN_NAMES.add(name)
        pitch, tempo_override = GROUP_TUNING.get(label, (0, None))
        VOICE_RULES[name] = VoiceRule(
            voice_id, label, slower_by, pitch=pitch, tempo_override=tempo_override)

# Character-specific tuning; keep the rest of the group unchanged.
_saki = VOICE_RULES["사키"]
VOICE_RULES["사키"] = VoiceRule(
    _saki.voice_id, _saki.label, _saki.slower_by,
    pitch=-2, tempo_override=_saki.tempo_override)

# Explicit, unambiguous expanded speaker labels; no partial/fuzzy name matching.
ALIASES = {
    "검은양복": "검은", "히죽히죽교수": "히죽히죽", "pmc": "PMC",
    "하나": "히나",  # User-confirmed OCR confusion; exact label only.
    "사기": "사키",  # Speaker labels only; never rewrite dialogue.
    "제리노": "체리노",  # User-confirmed name OCR confusion.
    "이부기": "이부키",  # User-confirmed name OCR confusion.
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

DEFAULT_RULE = VoiceRule(DEFAULT_VOICE_ID, "기본 목소리")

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
