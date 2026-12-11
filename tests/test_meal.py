"""계획을 만드는 코드를 쓰지 않고 1분 칸으로 다시 세어 확인한다."""
import itertools
import random
import time

import pytest

from bapsang import service
from bapsang.dishes import BY_KEY, DISHES
from bapsang.planner import PLATING, Doing, Kitchen, PlanError, plan, replan

KEYS = [d.key for d in DISHES]


def audit(ds, k, p, skip=frozenset()):
    seen = {(x.dish, x.step): x for x in p.placed}
    assert len(seen) == sum(len(d.steps) for d in ds) - len(skip)
    use = {}
    for (d, i), x in seen.items():
        s = ds[d].steps[i]
        assert x.end <= 0
        for t in range(x.start, x.end):
            for r in s.uses:
                use[(r, t)] = use.get((r, t), 0) + 1
        for b in ds[d].before(i):
            if (d, b) in seen:
                assert seen[(d, b)].end <= x.start, (ds[d].name, b, i)
        other = any(b != i - 1 and (d, b) in seen for b in ds[d].before(i))  # 중간부터 짤 때는 다른 앞일을 기다려야 할 수 있다
        if ds[d].linked(i) and (d, i - 1) in seen and not (skip and other):
            assert seen[(d, i - 1)].end == x.start, ("붙여야 하는 단계가 떨어졌다", ds[d].name, i)
    for (r, t), n in use.items():
        assert n <= k.cap(r), (r, t, n)


def some_meals(n, seed):
    r = random.Random(seed)
    for _ in range(n):
        yield tuple(BY_KEY[x] for x in r.sample(KEYS, r.randint(1, 6))), Kitchen(r.randint(1, 3), r.randint(1, 2))


def test_plans_never_break_the_kitchen():
    worst = 0
    for ds, k in some_meals(120, 3):
        t = time.perf_counter()
        p = plan(ds, k)
        worst = max(worst, time.perf_counter() - t)
        audit(ds, k, p)
        assert p.span >= max(_critical(d) for d in ds) + PLATING
    print("가장 오래 걸린 계산", round(worst, 2), "초")


def _critical(d):
    end = []
    for i, s in enumerate(d.steps):
        end.append(s.minutes + max((end[b] for b in d.before(i)), default=0))
    return max(end)


def test_replan_from_the_middle():
    r = random.Random(11)
    for ds, k in some_meals(60, 5):
        p = plan(ds, k)
        now = r.randint(-p.span + 1, -5)
        done = frozenset((x.dish, x.step) for x in p.placed if x.end <= now)
        doing = tuple(Doing(x.dish, x.step, x.end - now) for x in p.placed if x.start < now < x.end)
        q, late = replan(ds, k, -now, doing, done)
        assert late == 0, "계획대로 하고 있으면 늦어지지 않아야 한다"
        audit(ds, k, q, done)
        q2, late2 = replan(ds, k, max(0, -now - 10), doing, done)  # 10분 늦었을 때
        audit(ds, k, q2, done)
        assert 0 <= late2 <= 12


def test_small_meals_match_brute_force():
    """요리 두 개짜리는 모든 순서를 다 따져 본 가장 짧은 시간과 견준다."""
    k = Kitchen(1, 1)
    for a, b in itertools.islice(itertools.combinations(["sigeumchi", "myeolchi", "kongnamul", "dakgalbi", "bulgogi"], 2), 8):
        ds = (BY_KEY[a], BY_KEY[b])
        _, late = replan(ds, k, 0, (), frozenset())
        assert late <= _brute(ds) + 2, (a, b, late, _brute(ds))


def _brute(ds):
    jobs = [(d, i) for d in range(len(ds)) for i in range(len(ds[d].steps))]
    best = [10**6]

    def go(left, end, free):
        if not left:
            best[0] = min(best[0], max(end.values()))
            return
        for d, i in left:
            pre = ds[d].before(i)
            if any((d, p) in left for p in pre):
                continue
            s = ds[d].steps[i]
            t = max([end[(d, p)] for p in pre] + [free[r] for r in s.uses] + [0])
            if t + s.minutes >= best[0]:
                continue
            go(left - {(d, i)}, {**end, (d, i): t + s.minutes}, {**free, **{r: t + s.minutes for r in s.uses}})

    go(frozenset(jobs), {}, {"h": 0, "b": 0, "r": 0, "o": 0})
    return best[0]


def test_same_input_same_text():
    a = (["밥", "된장찌개", "호박전", "불고기"], "19:00")
    first = service.plan_meal(*a)[1]
    plan.cache_clear()
    assert service.plan_meal(*a)[1] == first
    assert service.plan_meal(a[0][::-1], a[1])[1] == first


def test_official_minutes_kept():
    for d in DISHES:
        if d.official_min:
            assert abs(sum(s.minutes for s in d.steps if s.uses) - d.official_min) <= 5, d.name


def test_words_for_people():
    _, t = service.what_fits(["밥", "갈비찜", "잡채", "호박전"], "19:00", "18:00")
    assert "다 하기는 어려워요" in t and "갈비찜" in t
    v, _ = service.replan_meal(["밥", "된장찌개"], "19:00", "18:30", [{"dish": "밥", "doing": 2, "minutes_left": 20}])
    assert v["eat_at"] == "19:00" and v["late"] == 0
    with pytest.raises(PlanError, match="custom_dishes"):
        service.plan_meal(["마라탕"], "19:00")
    v, _ = service.plan_meal(["밥"], "저녁 7시 반", None, [{"name": "카레", "steps": [{"do": "썰기", "minutes": 10, "uses": ["hands"]}, {"do": "끓이기", "minutes": 20, "uses": ["burner"]}]}])
    assert v["eat_at"] == "19:30" and len(v["dishes"]) == 2
    with pytest.raises(PlanError, match="오븐"):
        service.plan_meal([], "19:00", None, [{"name": "빵", "steps": [{"do": "굽기", "minutes": 20, "uses": ["oven"]}]}])


# 독립 검수에서 나온 이상한 입력
MENU = ["밥", "된장찌개", "호박전", "불고기", "시금치나물"]
HALF = [{"dish": "밥", "done": [1]}, {"dish": "불고기", "done": [1, 2], "doing": 3, "minutes_left": 25}, {"dish": "호박전", "done": [1, 2]}]


def test_steps_that_must_follow_at_once():
    """데친 나물은 바로 헹구고 달걀물 입힌 전은 바로 부친다"""
    for name, pairs in {"시금치나물": [(1, 2), (2, 3)], "콩나물무침": [(2, 3)], "잡채": [(3, 4)], "호박전": [(1, 2), (2, 3), (3, 4), (4, 5)], "밥": [(2, 3)]}.items():
        d = next(x for x in DISHES if x.name == name)
        assert all(d.linked(b - 1) for _, b in pairs), name
    # 데치기를 막 끝냈다면 다음 일은 헹구기다
    v, _ = service.replan_meal(MENU, "19:00", "18:00", [{"dish": "시금치나물", "done": [1, 2]}, {"dish": "불고기", "done": [1, 2, 3]}])
    assert next(t for t in v["todo"] if t["dish"] == "시금치나물" and t["step"] == 3)["at"] == "18:00"
    v, _ = service.replan_meal(MENU, "19:00", "18:00", [{"dish": "시금치나물", "doing": 2, "minutes_left": 2}])
    assert next(t for t in v["todo"] if t["dish"] == "시금치나물" and t["step"] == 3)["at"] == "18:02"


def test_food_that_cools_finishes_last():
    v, t = service.plan_meal(MENU, "19:00")
    wait = {d["dish"]: d["wait"] for d in v["dishes"]}
    assert wait["불고기"] == PLATING and wait["호박전"] == PLATING + 8  # 손이 하나라 불고기 굽는 8분은 겹칠 수 없다
    for ds, k in some_meals(60, 21):
        p = plan(ds, k)
        now = [i for i, d in enumerate(ds) if d.serve == "now"]
        if len(now) == 1:
            assert p.waits[now[0]] <= PLATING + 8, [d.name for d in ds]


def test_finished_dish_and_what_to_drop():
    done = [{"dish": "시금치나물", "done": [5]}, {"dish": "호박전", "done": [5]}]
    v, t = service.replan_meal(MENU, "19:00", "18:20", done)
    assert "- 시금치나물: 이미 다 됐어요." in t and "- 호박전: 이미 다 됐어요. 상에 올리기 전에 한 번 데우세요" in t
    v, t = service.replan_meal(MENU, "19:00", "18:10", HALF)
    assert v["late"] and v["drop"] and "what_fits" not in t
    touched = {"밥", "불고기", "호박전"}
    for o in v["drop"]:
        assert o["drop"] not in touched
        v2, _ = service.replan_meal([d for d in MENU if d != o["drop"]], "19:00", "18:10", HALF)
        assert v2["late"] == o["late"]


def test_waiting_starts_now_when_everything_before_is_done():
    v, _ = service.replan_meal(MENU, "19:00", "17:40", [{"dish": "불고기", "done": [1, 2]}])
    assert next(t for t in v["todo"] if t["do"] == "재워 두기")["at"] == "17:40"


@pytest.mark.parametrize("text,want", [("19:00", "19:00"), ("저녁 7시 반", "19:30"), ("밤 9시", "21:00"), ("오후 일곱 시에", "19:00"), ("오전 12시", "00:00"), ("24:00", "00:00"), ("밤 12시", "00:00"), ("낮 12시", "12:00"), ("점심 1시", "13:00"), ("12시", "12:00"), ("새벽 5시", "05:00"), ("7:00", "07:00"), ("19시 30분", "19:30")])
def test_reads_time(text, want):
    assert service.plan_meal(["멸치볶음"], text)[0]["eat_at"] == want


@pytest.mark.parametrize("text,why", [("7시", "아침 07:00인지 저녁 19:00인지"), ("25:00", "없는 시각"), ("24:30", "없는 시각"), ("오전 14시", "없는 시각"), ("곧", "「곧」을 읽지"), ("", "읽지 못했어요"), ("19:75", "없는 시각")])
def test_asks_when_time_is_unclear(text, why):
    with pytest.raises(PlanError, match=why):
        service.plan_meal(["밥"], text)


def test_now_and_eating_time():
    with pytest.raises(PlanError, match="30분이 지났어요"):
        service.what_fits(["밥"], "19:00", "19:30")
    with pytest.raises(PlanError, match="지났어요"):
        service.plan_meal(["밥"], "19:00", "19:30")
    with pytest.raises(PlanError, match="같아요"):
        service.what_fits(["밥"], "19:00", "19:00")
    assert service.what_fits(["밥"], "7시", "18:00")[0]["fits"]  # 저녁 여섯 시에 물으면 저녁 일곱 시다
    assert service.what_fits(["밥"], "00:30", "23:20")[0]["minutes"] == 70
    v, t = service.plan_meal(MENU, "19:00", "18:30")  # 시작할 시각이 지났으면 지금부터
    assert v["todo"][0]["at"] >= "18:30" and v["late"] > 0
    assert service.plan_meal(MENU, "19:00", "15:00")[0]["start_at"] == service.plan_meal(MENU, "19:00")[0]["start_at"]
    v, _ = service.replan_meal(MENU, "19:00", "19:20", HALF)  # 요리하다 먹을 시각을 넘겼을 때
    assert v["late"] > 20 and v["eat_at"] > "19:20"


def test_custom_dish_note_and_korean_messages():
    soup = {"name": "부대찌개", "steps": [{"do": "썰기", "minutes": 10}, {"do": "끓이기", "minutes": 20, "uses": ["burner"]}], "serve": "keep_warm"}
    t = service.plan_meal([], "19:00", None, [soup])[1]
    assert "부대찌개는 공공 레시피가 아니라" in t and "기준값" not in t
    assert "기준값" in service.plan_meal(["밥"], "19:00", None, [soup])[1]
    for f, why in [(lambda: service.plan_meal(["부대찌개"], "19:00"), "「부대찌개」가 없어요"), (lambda: service.plan_meal(["마라탕"], "19:00"), "「마라탕」이 없어요"),
                   (lambda: service.plan_meal(["밥"], "19:00", burners=0), "화구는 1개에서"), (lambda: service.plan_meal(["밥"], "19:00", cooks=9), "사람은 1명에서"),
                   (lambda: service.plan_meal([d.name for d in DISHES[:8]], "19:00"), "일곱 가지까지"), (lambda: service.plan_meal([" "], "19:00"), "이름이 빈"), (lambda: service.plan_meal([], "19:00"), "한 가지 이상"),
                   (lambda: service.plan_meal(["밥", "쌀밥"], "19:00"), "밥이 두 번"), (lambda: service.replan_meal(["밥"], "19:00", "18:30", [{"dish": "떡국", "done": [1]}]), "「떡국」은 이번 상에"),
                   (lambda: service.replan_meal(["밥"], "19:00", "18:30", [{"dish": "밥", "done": [9]}]), "1부터 3까지"), (lambda: service.plan_meal([], "19:00", None, [{"name": "죽", "steps": [{"do": "끓이기", "minutes": 0}]}]), "0분으로 들어왔어요")]:
        with pytest.raises(PlanError, match=why):
            f()


BIG = ["순두부찌개", "밥", "돼지갈비찜", "갈비찜", "콩나물무침", "김치찌개", "고등어조림"]


def test_일곱_가지도_빨리_다시_짜고_답이_같다():
    from bapsang import planner

    texts = set()
    for _ in range(2):
        for c in (planner.plan, planner.replan, planner.lateness, planner.fastest):
            c.cache_clear()
        t = time.process_time()
        texts.add(service.replan_meal(BIG, "19:00", "17:33", [], burners=2)[1])
        assert time.process_time() - t < 2
    assert len(texts) == 1


def test_늦는_분만_구한_값은_다시_짠_값과_같다():
    from bapsang.planner import lateness

    for names in (BIG, BIG[:4], ["밥", "된장찌개", "불고기"]):
        ds = service.load_dishes(names)
        for room in (20, 60, 120):
            assert lateness(ds, Kitchen(), room, (), frozenset()) == replan(ds, Kitchen(), room, (), frozenset())[1]


def _ask(tool, **a):
    import asyncio

    from bapsang import server

    r = asyncio.run(server.mcp.call_tool(tool, a))
    return r.is_error, r.content[0].text


def test_틀린_값은_한국어로_되묻는다():
    b = {"dishes": ["밥", "된장찌개"], "eat_at": "19:00"}
    step = {"do": "볶기", "minutes": 5}
    for tool, a, want in [
        ("table_timeline", {**b, "custom_dishes": [{"name": "카레", "steps": [step, {"do": "끓이기", "minutes": 2.5}]}]}, "2번 단계의 걸리는 분은 소수나 글자 없이"),
        ("table_timeline", {**b, "custom_dishes": [{"name": "카레", "steps": [{**step, "uses": ["microwave"]}]}]}, "손(hands), 화구(burner)"),
        ("table_timeline", {**b, "burners": 2.5}, "화구 수는 소수나 글자 없이"),
        ("table_timeline", {"dishes": ["밥"]}, "먹을 시각이 빠졌어요"),
        ("table_timeline", {"dishes": ["밥"], "eat_at": "저녁" * 30}, "먹을 시각이 너무 길어요"),
        ("table_timeline", {"dishes": ["밥"], "eat_at": "손님 오시는 저녁때쯤"}, "읽지 못했어요. 19:00처럼"),
        ("catch_up", {**b, "now": "18:30", "progress": [{"dish": "밥", "doing": 1, "minutes_left": 2.5}]}, "남은 분은 소수나 글자 없이"),
        ("make_dinner", {}, "라는 도구는 없어요"),
        ("table_timeline", {**b, "just_check": True}, "지금 시각이 있어야"),
        ("catch_up", {**b, "now": "18:30", "progress": [{"dish": "된장찌개", "doing": "튀기기"}]}, "된장찌개 단계: 1. 멸치·다시마로 육수 끓이기"),
    ]:
        bad, text = _ask(tool, **a)
        assert bad and want in text, text
        assert "validation" not in text and "pydantic" not in text


def test_말로_적은_긴_시각을_읽는다():
    from bapsang.clock import eating

    for t, m in {"저녁 일곱 시 삼십 분쯤": 1170, "저녁 일곱 시 십오 분 정도": 1155, "밤 아홉 시 오 분에": 1265, "오후 여섯 시 이십오 분까지": 1105, "저녁 7시 반쯤에": 1170}.items():
        assert eating(t) == m, t
    assert "19:00에서 30분이 지났어요" in pytest.raises(service.PlanError, service.what_fits, ["밥"], "19:00", "19:30").value.args[0]


def test_글꼴_라이선스를_함께_내보낸다():
    from starlette.testclient import TestClient

    from bapsang import server

    c = TestClient(server.mcp.streamable_http_app())
    page = c.get("/").text
    for f, word in (("MaruBuri-LICENSE.txt", "SIL OPEN FONT LICENSE"), ("Pretendard-LICENSE.txt", "SIL OPEN FONT LICENSE")):
        assert f"/web/{f}" in page
        r = c.get(f"/web/{f}")
        assert r.status_code == 200 and word in r.text and r.headers["content-type"].startswith("text/plain")


def test_단계를_이름으로_말해도_번호와_같은_답():
    menu = ["밥", "된장찌개", "호박전", "불고기", "시금치나물"]
    by_no = service.replan_meal(menu, "19:00", "18:10", [{"dish": "밥", "done": [1]}, {"dish": "불고기", "done": [1, 2], "doing": 3, "minutes_left": 25}, {"dish": "호박전", "done": [1, 2]}])
    by_name = service.replan_meal(menu, "19:00", "18:10", [{"dish": "쌀밥", "done": ["쌀 씻기"]}, {"dish": "불고기", "doing": "재우기", "minutes_in": 5}, {"dish": "호박전", "done": ["절이기까지"]}])
    assert by_no == by_name and by_name[0]["eat_at"] == "19:09"
    loose = service.replan_meal(menu, "19:00", "18:10", [{"dish": "밥", "done": ["1"]}, {"dish": "불고기", "doing": "불고기 재워 두기", "minutes_left": 25}, {"dish": "호박전", "done": ["호박전 절이기"]}])
    assert loose == by_no


def test_도구는_세_개이고_말이_다르다():
    import asyncio

    from bapsang import server

    tools = asyncio.run(server.mcp.list_tools())
    assert [t.name for t in tools] == ["table_timeline", "catch_up", "dish_steps"]
    for t in tools:
        assert "\n" not in t.description and "요" in t.description
    assert asyncio.run(server.mcp.call_tool("table_timeline", {"dishes": ["밥", "갈비찜", "잡채", "호박전"], "eat_at": "19:00", "now": "17:30", "just_check": True})).content[0].text.startswith("## 1시간 30분 안에 다 하기는 어려워요")
