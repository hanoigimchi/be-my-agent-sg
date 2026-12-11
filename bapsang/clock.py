"""「저녁 7시 반」「밤 9시」「19:00」을 분으로 읽는다. 오전·오후를 안 적은 「7시」는 다른 시각을 보고 정하고, 모르면 되묻는다."""
from __future__ import annotations

import re

from .planner import PlanError

DAY = 1440
HALF = "오전|아침|새벽|낮|점심|오후|저녁|밤"
WORDS = {w: n for n, w in enumerate(["한", "두", "세", "네", "다섯", "여섯", "일곱", "여덟", "아홉", "열", "열한", "열두"], 1)}

ONES = "_일이삼사오육칠팔구"
TENS = {"이": 2, "삼": 3, "사": 4, "오": 5}


def hm(m: int) -> str:
    return f"{m // 60 % 24:02d}:{m % 60:02d}"


def dur(m: int) -> str:
    h, r = divmod(m, 60)
    return f"{h}시간 {r}분" if h and r else f"{h}시간" if h else f"{r}분"


def josa(word: str, a: str, b: str) -> str:
    """받침이 있으면 a, 없으면 b를 붙인다. 낫표로 감싼 말은 안쪽 글자를 본다."""
    inner = word.rstrip("」")
    c = ord(inner[-1]) if inner else 0
    return word + (a if 0xAC00 <= c <= 0xD7A3 and (c - 0xAC00) % 28 else b)


def _cut(t: str) -> str:
    return t if len(t) <= 30 else t[:30] + "…"


def read(t: str, what: str) -> tuple[int, bool]:
    """(하루 안의 분, 오전인지 오후인지 모르는가)"""
    s = re.sub(r"\s+", "", t)
    if s in ("정오", "자정"):
        return (720 if s == "정오" else 0), False
    s = re.sub(r"(쯤|경|정도|까지)(에)?$", "", s)
    s = re.sub(r"([이삼사오])?십([일이삼사오육칠팔구])?분", lambda m: f"{TENS.get(m[1], 1) * 10 + (ONES.index(m[2]) if m[2] else 0)}분", s)
    s = re.sub(r"([일이삼사오육칠팔구])분", lambda m: f"{ONES.index(m[1])}분", s)
    s = re.sub(r"(열한|열두|다섯|여섯|일곱|여덟|아홉|한|두|세|네|열)(?=시)", lambda m: str(WORDS[m[1]]), s)
    m = re.fullmatch(rf"({HALF})?(\d{{1,2}})(?::(\d{{2}})|시(?:(\d{{1,2}})분|(반))?)(?:에)?", s)
    if not m:
        raise PlanError(f"{what} {josa(f'「{_cut(t)}」', '을', '를')} 읽지 못했어요. 19:00처럼 적어 주세요.")
    half, h, mi = m[1], int(m[2]), 30 if m[5] else int(m[3] or m[4] or 0)
    wrong = mi > 59 or h > 24 or (h == 24 and mi > 0)
    if half in ("오전", "아침", "새벽"):
        wrong, h = wrong or h > 12, h % 12
    elif half == "밤":
        h = 24 if h == 12 else h + 12 if 5 < h < 12 else h
    elif half == "저녁":
        h = h + 12 if h <= 12 else h
    elif half and h < 12 and not (half in ("낮", "점심") and h >= 10):
        h += 12
    if wrong:
        raise PlanError(f"{what} {josa(f'「{_cut(t)}」', '은', '는')} 없는 시각이에요. 다시 알려 주세요.")
    return (h * 60 + mi) % DAY, half is None and ":" not in s and 0 < h < 12


def eating(eat_at: str) -> int:
    m, unsure = read(eat_at, "먹을 시각")
    if unsure:
        raise PlanError(f"먹을 시각이 아침 {hm(m)}인지 저녁 {hm(m + 720)}인지 알려 주세요.")
    return m


def pair(eat_at: str, now: str) -> tuple[int, int]:
    """(먹을 시각, 지금 시각)을 같은 날의 분으로. 먹을 시각이 여섯 시간 안쪽으로 지났으면 지난 것으로 둔다."""
    eat, a = read(eat_at, "먹을 시각")
    t, b = read(now, "지금 시각")
    if a and b:
        raise PlanError("지금이 아침인지 저녁인지 알려 주세요. 18:10처럼 적어도 돼요.")
    if a and (eat - t) % DAY > 720:
        eat += 720
    if b and (eat - t) % DAY > 720:
        t += 720
    gap = (eat - t) % DAY
    return t + (gap - DAY if gap >= DAY - 360 else gap), t
