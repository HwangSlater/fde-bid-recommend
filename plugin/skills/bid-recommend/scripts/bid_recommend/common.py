"""판정 결과 모양과 날짜·등급 같은 공통 도구.

판정 하나는 {id, 판정, 근거, 자료} 네 칸이다(기준 A P-2).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

PASS, CHECK, FAIL = "PASS", "CHECK", "FAIL"
UNKNOWN = "미확인"


@dataclass
class Verdict:
    """Hard Gate 한 항목의 판정."""

    item_id: str
    result: str
    reason: str
    asset_ids: list[str] = field(default_factory=list)
    kind: str = ""   # 판정의 갈래(예: H-08 「near」 = 인접 실적까지 넣어야 충족). 대표 확인 조건이 쓴다

    def as_row(self) -> dict:
        return {
            "id": self.item_id,
            "판정": self.result,
            "근거": self.reason,
            "자료": ", ".join(self.asset_ids),
        }


@dataclass
class Score:
    """Soft Gate 한 항목의 판정(상 1.0 / 중 0.5 / 하 0, 보류 0.5)."""

    item_id: str
    level: str
    value: float
    reason: str


def parse_date(text) -> date | None:
    """「2026-11-02」 「2026-11-02 10:00」 「2026.11.02」 「2026. 11. 2.」 「2026/11/02」 「2026-11」 「202611」 「20261102」을
    날짜로 바꾼다(월만 있으면 1일). 못 읽으면 None."""
    if text in (None, "", UNKNOWN):
        return None
    if isinstance(text, date):
        return text if not isinstance(text, datetime) else text.date()
    raw = str(text).strip()
    m = re.match(r"(\d{4})\D+(\d{1,2})(?:\D+(\d{1,2}))?", raw) or re.fullmatch(r"(\d{4})(\d{2})(\d{2})?(?:\D.*)?", raw)
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3) or 1))
    except ValueError:
        return None


def to_num(value) -> float | None:
    """숫자나 「50,000,000」 같은 글자를 숫자로. 「미확인」 · 빈칸 · 못 읽는 값은 None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value
    text = str(value or "").replace(",", "").strip()
    try:
        return float(text) if text else None
    except ValueError:
        return None


KRW_UNITS = {"조": 10**12, "억": 10**8, "천만": 10**7, "백만": 10**6, "만": 10**4, "천": 10**3}
_KRW_PART = re.compile(r"(\d+(?:\.\d+)?)(조|억|천만|백만|만|천)?")


def to_krw(value) -> float | None:
    """금액 글자를 원 단위 숫자로. 「50,000,000」 「금50,000,000원」 「1억 5천만원」 「약 8억원(부가세 포함)」 「4,720만원」.

    공고에 적힌 「약」은 그대로 받는다(문서에 적힌 값이라 짐작이 아님). 못 읽으면 None(→ 미확인).
    """
    num = to_num(value)
    if num is not None or not isinstance(value, str):
        return num
    text = re.sub(r"\(.*?\)", "", value)                       # (부가세 포함) 같은 덧붙임
    text = re.sub(r"[\s,]", "", text)
    text = re.sub(r"^(약|금|총|일금)+", "", text)
    text = re.sub(r"원정?$", "", text)
    if not text or not re.fullmatch(r"(?:\d+(?:\.\d+)?(?:조|억|천만|백만|만|천)?)+", text):
        return None
    return float(sum(float(n) * KRW_UNITS.get(u, 1) for n, u in _KRW_PART.findall(text)))


def months_between(start: date, end: date) -> int:
    return (end.year - start.year) * 12 + (end.month - start.month)


# 국내 기업 신용등급, 높은 순. 「B0」처럼 0이 붙은 표기는 부호 없는 등급으로 본다.
CREDIT_SCALE = [
    "AAA", "AA+", "AA", "AA-", "A+", "A", "A-",
    "BBB+", "BBB", "BBB-", "BB+", "BB", "BB-",
    "B+", "B", "B-", "CCC+", "CCC", "CCC-", "CC", "C", "D",
]


def credit_rank(grade) -> int | None:
    """등급이 높을수록 작은 수. 모르는 표기는 None."""
    if not grade or grade == UNKNOWN:
        return None
    g = str(grade).strip().upper().replace("0", "")
    return CREDIT_SCALE.index(g) if g in CREDIT_SCALE else None


def josa(word, with_batchim: str, without: str) -> str:
    """단어 끝 받침에 맞는 조사(을/를, 은/는, 이/가). 한글이 아니면 받침 없음으로 본다."""
    last = str(word or "").strip()[-1:]
    has = "가" <= last <= "힣" and (ord(last) - 0xAC00) % 28 != 0
    return f"{word}{with_batchim if has else without}"


def is_unknown(value) -> bool:
    return value is None or value == "" or value == UNKNOWN


def said_unknown(value) -> bool:
    """공고에서 못 뽑았다고 적은 값(「미확인」). None · [] 은 「요구 없음」이라 여기에 들지 않는다."""
    return value == UNKNOWN


# 시 · 도 이름. 지역 제한(H-10)을 비교할 때 「충청남도」 「충남」 「충남도」를 같은 곳으로 본다.
REGIONS = {
    "서울": ("서울특별시", "서울시", "서울"), "부산": ("부산광역시", "부산시", "부산"), "대구": ("대구광역시", "대구시", "대구"),
    "인천": ("인천광역시", "인천시", "인천"), "광주": ("광주광역시", "광주시", "광주"), "대전": ("대전광역시", "대전시", "대전"),
    "울산": ("울산광역시", "울산시", "울산"), "세종": ("세종특별자치시", "세종시", "세종"),
    "경기": ("경기도", "경기"), "강원": ("강원특별자치도", "강원도", "강원"),
    "충북": ("충청북도", "충북"), "충남": ("충청남도", "충남"),
    "전북": ("전북특별자치도", "전라북도", "전북"), "전남": ("전라남도", "전남"),
    "경북": ("경상북도", "경북"), "경남": ("경상남도", "경남"), "제주": ("제주특별자치도", "제주도", "제주"),
}


def region_of(text) -> str | None:
    """주소나 지역 이름에서 시 · 도를 찾는다. 긴 이름부터 맞춰 「광주시」(경기)와 「광주광역시」를 헷갈리지 않게 한다."""
    t = "".join(str(text or "").split())
    names = sorted(((n, key) for key, ns in REGIONS.items() for n in ns), key=lambda x: -len(x[0]))
    return next((key for n, key in names if t.startswith(n)), None)


def regions_in(text) -> set[str]:
    """글 안의 시 · 도를 모두(「충청남도 · 대전광역시 · 세종특별자치시」 → 충남 · 대전 · 세종). 긴 이름부터 지워 가며 찾는다."""
    t = "".join(str(text or "").split())
    found = set()
    for n, key in sorted(((n, key) for key, ns in REGIONS.items() for n in ns), key=lambda x: -len(x[0])):
        if n in t:
            found.add(key)
            t = t.replace(n, " ")
    return found


DEFAULT_SETTINGS = Path(__file__).resolve().parents[2] / "config" / "settings.default.json"


def merge(base: dict, override: dict) -> dict:
    """설정 시트 값이 기본값보다 우선한다. 하위 묶음(roi 등)은 칸 단위로 덮는다."""
    out = dict(base)
    for key, value in override.items():
        out[key] = merge(out[key], value) if isinstance(value, dict) and isinstance(out.get(key), dict) else value
    return out


def read_json(path: Path):
    """JSON 파일을 읽는다. 깨졌으면 어디가 깨졌는지 알리고 멈춘다(오류 흔적 대신)."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as e:
        raise SystemExit(f"{path}: JSON 형식이 깨졌습니다({e.lineno}줄 {e.colno}칸). 파일을 다시 저장해 주세요.") from None
    except UnicodeDecodeError:
        raise SystemExit(f"{path}: UTF-8로 저장된 파일이 아닙니다. UTF-8로 다시 저장해 주세요.") from None


# 숫자여야 하는 설정 칸. 설정 시트에서 글자가 들어오면 판정 도중 멈추므로 시작할 때 막는다
_NUMERIC_SETTINGS = ("weights", "grade_bands", "candidate_min_score", "recommend_count", "size_bands_krw",
                     "hard_gate", "quant_loss_alert")


def check_settings(settings: dict) -> dict:
    bad = []
    for key in _NUMERIC_SETTINGS:
        value = settings.get(key)
        items = value.items() if isinstance(value, dict) else [("", value)]
        bad += [f"{key}{'.' + k if k else ''}={v!r}" for k, v in items if isinstance(v, bool) or not isinstance(v, (int, float))]
    edges = settings.get("budget_band_edges_krw")
    if not (isinstance(edges, list) and edges and all(isinstance(e, int) and not isinstance(e, bool) and e > 0 for e in edges)
            and edges == sorted(set(edges))):
        bad.append(f"budget_band_edges_krw={edges!r}(커지는 순서의 원 단위 숫자 목록)")
    if bad:
        raise SystemExit("설정 값은 숫자여야 합니다: " + ", ".join(bad))
    return settings


def load_settings(override: Path | None = None) -> dict:
    """기본 설정 + (있으면) 설정 시트를 내보낸 JSON."""
    settings = read_json(DEFAULT_SETTINGS)
    if override:
        if not override.exists():
            raise SystemExit(f"설정 파일이 없습니다: {override}")
        settings = merge(settings, read_json(override))
    return check_settings(settings)


def canon_types(rec: dict, settings: dict) -> dict:
    """고객 · 사업 유형을 기준 C-2 값으로 맞춘 사본. 실적 Master의 큰 분류와 비교할 _client_group도 붙인다(12/2 E2E)."""
    if not isinstance(rec, dict):
        return rec
    out = dict(rec)
    aliases = settings.get("type_aliases", {})
    for key in ("client_type", "project_type"):
        v = out.get(key)
        if isinstance(v, str) and v.strip():
            table = aliases.get(key, {})
            out[key] = table.get(v.strip()) or table.get("".join(v.split())) or v.strip()
    ct = out.get("client_type")
    if isinstance(ct, str) and ct:
        out["_client_group"] = settings.get("client_type_groups", {}).get(ct, ct)
    return out
