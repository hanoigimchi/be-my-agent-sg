"""요리 기준표.

순서와 전체 시간은 농림수산식품교육문화정보원 「레시피 기본정보」(공공데이터포털 15057205)와
「레시피 과정정보」(15056535, 둘 다 이용허락범위 제한 없음)를 바탕으로 했다. 과정은 다섯 번째 단계까지 대조했다. 공공 레시피에는 단계마다 몇 분인지가 적혀 있지 않아서 단계별 분은
전체 시간에 맞춰 우리가 나눈 기준값이다. 재우기·담그기처럼 손이 안 가는 시간은 따로 적었다.

uses: h 손, b 화구, o 오븐, r 밥솥. 빈 글이면 그냥 두는 시간.
tied: 앞 단계가 끝나자마자 해야 하는 단계. 데친 나물 헹구기, 달걀물 입힌 전 부치기가 그렇다.
serve: now 다 되자마자 먹어야 하는 것, warm 뚜껑을 덮거나 밥솥에 두면 되는 것, cool 식어도 되는 것.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Step:
    do: str
    minutes: int
    uses: str = ""
    after: tuple[int, ...] | None = None  # 먼저 끝나야 하는 단계 번호(1부터). None이면 바로 앞 단계
    tied: bool = False


@dataclass(frozen=True)
class Dish:
    key: str
    name: str
    steps: tuple[Step, ...]
    serve: str = "warm"
    official_id: int | None = None
    official_min: int | None = None
    servings: int | None = None
    words: tuple[str, ...] = field(default=())

    @property
    def hot(self) -> bool:
        return self.serve != "cool"

    def linked(self, i: int) -> bool:
        """i번째(0부터) 단계를 바로 앞 단계에 붙여 해야 하는가. 불에 올린 채 이어지는 것도 붙인다"""
        if not i or i - 1 not in self.before(i):
            return False
        return self.steps[i].tied or ("b" in self.steps[i].uses and "b" in self.steps[i - 1].uses)

    def before(self, i: int) -> tuple[int, ...]:
        """i번째(0부터) 단계보다 먼저 끝나야 하는 단계들(0부터)"""
        a = self.steps[i].after
        if a is None:
            return (i - 1,) if i else ()
        return tuple(x - 1 for x in a)


S = Step
DISHES = [
    Dish("bap", "밥", (S("쌀 씻어 밥솥에 넣기", 5, "h"), S("밥솥으로 밥 짓기", 35, "r"), S("뜸 들이기", 5, "r", tied=True)), words=("쌀밥", "흰밥", "공깃밥")),
    Dish("doenjang", "된장찌개", (
        S("멸치·다시마로 육수 끓이기", 10, "b", ()),
        S("애호박과 두부 썰기", 5, "h", ()),
        S("고추와 대파 썰기", 3, "h"),
        S("육수에 된장 풀기", 2, "hb", (1, 3)),
        S("애호박 넣고 끓이기", 6, "b"),
        S("두부·고추·대파 넣기", 1, "hb"),
        S("한소끔 더 끓이기", 3, "b"),
    ), official_id=445, official_min=30, servings=2, words=("된장국",)),
    Dish("kimchi", "김치찌개", (
        S("고춧가루에 마늘·생강 섞어 양념 만들기", 3, "h", ()),
        S("양념 재워 두기", 30, ""),
        S("김치와 돼지고기 썰기", 8, "h", ()),
        S("파 썰고 떡 씻기", 4, "h"),
        S("김치·고기·양념 안치고 육수 붓기", 3, "hb", (2, 4)),
        S("푹 끓이기", 20, "b"),
        S("떡 넣고 간 보기", 2, "hb"),
    ), official_id=56, official_min=40, servings=4),
    Dish("sundubu", "순두부찌개", (
        S("해감한 바지락 삶기", 5, "b", ()),
        S("돼지고기·김치·양파·파 썰기", 7, "h", ()),
        S("고기와 김치 볶기", 4, "hb", (1, 2)),
        S("조갯국물 붓고 끓이기", 5, "b"),
        S("순두부 넣기", 1, "hb"),
        S("한소끔 더 끓이기", 3, "b"),
    ), official_id=54, official_min=25, servings=4),
    Dish("miyeok", "미역국", (
        S("미역을 찬물에 담그기", 1, "h", ()),
        S("미역 불리기", 15, ""),
        S("쇠고기 다져 양념하기", 5, "h", ()),
        S("미역 씻어 자르기", 3, "h", (2,)),
        S("고기와 미역 볶기", 5, "hb", (3, 4)),
        S("물 붓고 끓이기", 14, "b"),
        S("마늘 넣고 간 보기", 2, "hb"),
    ), official_id=21, official_min=30, servings=4, words=("소고기미역국", "쇠고기미역국")),
    Dish("muguk", "쇠고기무국", (
        S("양지머리를 찬물에 담그기", 1, "h", ()),
        S("핏물 빼기", 30, ""),
        S("무와 파 썰기", 6, "h", ()),
        S("고기·파·마늘 넣고 끓이기", 18, "b", (2, 3)),
        S("무 넣기", 1, "hb"),
        S("불 줄여 끓이며 거품 걷기", 13, "b"),
        S("간 보기", 1, "hb"),
    ), official_id=202, official_min=40, servings=2, words=("소고기무국", "소고기뭇국", "쇠고기뭇국", "무국", "뭇국")),
    Dish("tteokguk", "떡국", (
        S("육수 끓이기", 12, "b", ()),
        S("떡 썰어 씻고 파 썰기", 4, "h", ()),
        S("달걀 지단 부치기", 4, "hb"),
        S("고기 양념해 볶기", 4, "hb"),
        S("육수에 간하고 떡 넣기", 1, "hb", (1, 4)),
        S("떡이 떠오를 때까지 끓이기", 5, "b"),
    ), serve="now", official_id=169, official_min=30, servings=2),
    Dish("japchae", "잡채", (
        S("쇠고기 채 썰어 양념하기", 4, "h", ()),
        S("버섯·오이·당근·양파 채 썰기", 6, "h"),
        S("당면 삶기", 6, "b", ()),
        S("당면 헹궈 무치기", 2, "h", tied=True),
        S("채소와 고기 볶기", 6, "hb", (2,)),
        S("모두 넣고 버무리기", 2, "h", (4, 5)),
    ), serve="cool", official_id=157, official_min=25, servings=4),
    Dish("bulgogi", "불고기", (
        S("고기에 칼집 넣기", 5, "h", ()),
        S("양념장 만들어 버무리기", 6, "h"),
        S("재워 두기", 30, ""),
        S("굽기", 8, "hb"),
    ), serve="now", official_id=107, official_min=20, servings=4, words=("소불고기",)),
    Dish("galbijjim", "갈비찜", (
        S("갈비를 찬물에 담그기", 2, "h", ()),
        S("핏물 빼기", 30, ""),
        S("갈비 삶기", 20, "b"),
        S("칼집 넣기", 5, "h"),
        S("당근·무·밤 손질하기", 8, "h", ()),
        S("은행 볶고 지단 부치기", 5, "hb"),
        S("배 갈아 양념 만들기", 5, "h"),
        S("갈비와 양념 넣고 끓이기", 2, "hb", (4, 7)),
        S("약한 불에 조리기", 25, "b"),
        S("채소 넣고 윤기 내기", 8, "hb"),
    ), official_id=50, official_min=80, servings=4, words=("소갈비찜",)),
    Dish("dwaejigalbi", "돼지갈비찜", (
        S("갈비 손질해 찬물에 담그기", 5, "h", ()),
        S("핏물 빼기", 30, ""),
        S("감자·당근·무 썰기", 7, "h", ()),
        S("양념장에 갈비 재우기", 4, "h", (2, 3)),
        S("고추기름에 갈비 지지기", 8, "hb"),
        S("채소 넣고 끓이기", 28, "b"),
        S("고추장 넣고 조리기", 6, "hb"),
    ), official_id=240, official_min=60, servings=4),
    Dish("godeungeo", "고등어조림", (
        S("고등어 손질해 자르기", 4, "h", ()),
        S("무와 채소 썰기", 4, "h"),
        S("양념장 만들어 안치기", 4, "h"),
        S("중약불에 끓이기", 17, "b"),
        S("고추·버섯 올리기", 1, "hb"),
    ), official_id=429, official_min=30, servings=2),
    Dish("hobakjeon", "호박전", (
        S("애호박 썰어 소금 뿌리기", 5, "h", ()),
        S("절이기", 10, "", tied=True),
        S("물기 닦고 달걀 풀기", 5, "h", tied=True),
        S("밀가루와 달걀물 입히기", 5, "h", tied=True),
        S("노릇하게 부치기", 14, "hb", tied=True),
    ), serve="now", official_id=104, official_min=30, servings=4, words=("애호박전", "전")),
    Dish("sigeumchi", "시금치나물", (
        S("물 끓이기", 6, "b", ()),
        S("시금치 데치기", 2, "hb"),
        S("헹궈서 물기 짜기", 3, "h", tied=True),
        S("대파와 고추 채 썰기", 4, "h", ()),
        S("무치기", 3, "h", (3, 4)),
    ), serve="cool", official_id=455, official_min=20, servings=2, words=("시금치무침", "시금치")),
    Dish("kongnamul", "콩나물무침", (
        S("콩나물 다듬어 씻기", 7, "h", ()),
        S("뚜껑 덮고 데치기", 7, "b"),
        S("물기 빼기", 2, "", tied=True),
        S("무치기", 4, "h"),
    ), serve="cool", official_id=35, official_min=20, servings=4, words=("콩나물", "콩나물나물")),
    Dish("gamja", "감자조림", (
        S("감자 껍질 벗겨 썰기", 8, "h", ()),
        S("찬물에 담그기", 10, ""),
        S("멸치 손질하기", 3, "h", ()),
        S("감자 볶기", 4, "hb", (2, 3)),
        S("간장 양념 넣고 끓이기", 14, "b"),
        S("멸치 넣고 조리기", 8, "hb"),
    ), serve="cool", official_id=101, official_min=40, servings=4),
    Dish("myeolchi", "멸치볶음", (
        S("멸치 털고 당근·고추 썰기", 8, "h", ()),
        S("조림장 섞기", 2, "h"),
        S("센 불에 볶기", 5, "hb"),
        S("조림장 넣고 볶기", 3, "hb"),
    ), serve="cool", official_id=38, official_min=20, servings=4),
    Dish("steak", "안심스테이크", (
        S("안심 밑간하기", 4, "h", ()),
        S("재워 두기", 20, ""),
        S("가니쉬 채소 썰기", 6, "h", ()),
        S("소스 만들기", 10, "hb"),
        S("가니쉬 볶기", 6, "hb"),
        S("안심 굽기", 10, "hb", (2, 5)),
    ), serve="now", official_id=346, official_min=40, servings=2, words=("스테이크",)),
    Dish("tteokbokki", "떡볶이", (
        S("떡·소시지·채소 썰기", 10, "h", ()),
        S("물 끓이기", 5, "b", ()),
        S("떡과 양념 넣고 조리기", 10, "hb", (1, 2)),
        S("채소 넣고 조리기", 4, "hb"),
    ), serve="now", official_id=241, official_min=30, servings=4),
    Dish("dakgalbi", "닭갈비", (
        S("닭 썰어 양념에 버무리기", 7, "h", ()),
        S("양배추·고구마·양파 썰기", 7, "h"),
        S("볶기", 10, "hb"),
        S("깻잎 넣고 마무리", 1, "hb"),
    ), serve="now", official_id=297, official_min=25, servings=2),
]
BY_KEY = {d.key: d for d in DISHES}


def squash(t: str) -> str:
    return "".join(t.split()).lower()


def find(name: str) -> Dish | None:
    q = squash(name)
    for d in DISHES:
        if q in (squash(d.name), d.key) or q in map(squash, d.words):
            return d
    return None


def search(q: str) -> list[Dish]:
    q = squash(q)
    if not q:
        return list(DISHES)
    out = []
    for d in DISHES:
        names = [squash(d.name), *map(squash, d.words)]
        if any(q in n or (len(n) > 1 and n in q) for n in names):
            out.append(d)
    return out
