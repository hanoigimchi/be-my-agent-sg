"""부엌 도구 세 개가 실제로 하는 일. 요리 목록을 읽어 시간표를 짜고, 사람이 읽을 글과 화면용 자료를 함께 만든다."""
from __future__ import annotations

import os
from itertools import combinations
from urllib.parse import urlencode

from .clock import dur, eating, hm, josa, pair
from .dishes import BY_KEY, DISHES, Dish, Step, find, search, squash
from .planner import PLATING, Doing, Kitchen, Plan, PlanError, fastest, lateness, plan, replan

USES = {"hands": "h", "burner": "b", "oven": "o", "rice_cooker": "r", "wait": ""}
SERVE = {"right_away": "now", "keep_warm": "warm", "cool_ok": "cool"}
NOTE = "단계별 시간은 공공 레시피의 전체 시간에 맞춘 기준값이에요. 우리 집 불과 손 빠르기에 맞게 바꿔 말해 주세요."


def _note(dishes) -> str:
    own = [d.name for d in dishes if d.key not in BY_KEY]
    if not own:
        return NOTE
    mine = f"{josa(', '.join(own), '은', '는')} 공공 레시피가 아니라 말씀해 주신 요리법을 단계로 나눈 거예요. 요리법에 없는 시간은 어림한 값이니 다르면 고쳐 주세요."
    return mine if len(own) == len(dishes) else f"{NOTE} {mine}"


def _kitchen(burners: int, cooks: int, oven: bool) -> Kitchen:
    if not 1 <= burners <= 6:
        raise PlanError(f"화구는 1개에서 6개까지 넣을 수 있어요. 지금 {burners}개로 들어왔어요.")
    if not 1 <= cooks <= 4:
        raise PlanError(f"요리하는 사람은 1명에서 4명까지 넣을 수 있어요. 지금 {cooks}명으로 들어왔어요.")
    return Kitchen(burners, cooks, oven)


def load_dishes(names: list[str], custom: list[dict] | None = None) -> tuple[Dish, ...]:
    out: list[Dish] = []
    for n in names:
        if not n.strip():
            raise PlanError("이름이 빈 요리가 있어요. 요리 이름을 알려 주세요.")
        d = find(n)
        if d is None:
            near = [x.name for x in search(n)][:4]
            hint = f" 비슷한 요리: {', '.join(near)}." if near else ""
            raise PlanError(f"기준표에 {josa(f'「{n}」', '이', '가')} 없어요.{hint} 요리법을 단계와 분으로 나눠 custom_dishes에 넣어 주시면 같이 짜 드릴게요.")
        out.append(d)
    out.sort(key=DISHES.index)  # 말한 차례가 달라도 같은 순서가 나오게 한다
    for k, c in enumerate(custom or []):
        if not c["name"].strip() or not 1 <= len(c["steps"]) <= 15:
            raise PlanError("custom_dishes에는 요리 이름과 단계 1개에서 15개를 넣어 주세요.")
        steps = []
        for i, s in enumerate(c["steps"], 1):
            if not 1 <= s["minutes"] <= 300:
                raise PlanError(f"{c['name']} {i}번 단계가 {s['minutes']}분으로 들어왔어요. 1분에서 300분 사이로 알려 주세요.")
            uses = "".join(dict.fromkeys(USES[u] for u in s.get("uses") or ["hands"]))
            after = s.get("after")
            if after is not None and any(a >= i or a < 1 for a in after):
                raise PlanError(f"{c['name']} {i}번 단계의 after에는 앞 단계 번호만 적을 수 있어요.")
            steps.append(Step(s["do"], int(s["minutes"]), uses, tuple(after) if after is not None else None, bool(s.get("right_after"))))
        out.append(Dish(f"c{k}", c["name"].strip(), tuple(steps), SERVE[c.get("serve") or "right_away"]))
    seen = [d.name for d in out]
    twice = next((n for n in seen if seen.count(n) > 1), None)
    if twice:
        raise PlanError(f"{josa(twice, '이', '가')} 두 번 들어 있어요. 양을 늘리려면 한 번만 넣고 시간을 바꿔 주세요.")
    return tuple(out)


def _share(dishes, kitchen: Kitchen, eat: int) -> str | None:
    base = os.environ.get("PUBLIC_URL", "").rstrip("/")
    if not base or any(d.key not in BY_KEY for d in dishes):
        return None
    q = {"m": ",".join(d.key for d in dishes), "at": hm(eat).replace(":", ""), "b": kitchen.burners}
    if kitchen.cooks > 1:
        q["c"] = kitchen.cooks
    return f"{base}/t?{urlencode(q, safe=',')}"


def view(dishes: tuple[Dish, ...], p: Plan, eat: int, kitchen: Kitchen, doing: tuple[Doing, ...] = ()) -> dict:
    table = eat - PLATING
    todo = []
    for x in p.placed:
        s = dishes[x.dish].steps[x.step]
        going = any((g.dish, g.step) == (x.dish, x.step) for g in doing)
        todo.append({
            "at": hm(table + x.start), "until": hm(table + x.end), "start": x.start - PLATING, "end": x.end - PLATING,
            "dish": dishes[x.dish].name, "step": x.step + 1, "do": s.do, "minutes": x.end - x.start,
            "need": x.end - x.start if going else s.minutes,
            "uses": [k for k, v in USES.items() if v and v in s.uses], "going": going,
        })
    busy = {x.dish for x in p.placed}
    done = [{"dish": d.name, "ready": hm(eat - w) if i in busy else None, "wait": w if i in busy else 0, "serve": d.serve, "finished": i not in busy} for i, (d, w) in enumerate(zip(dishes, p.waits))]
    return {
        "eat_at": hm(eat), "start_at": hm(eat - p.span), "total": p.span, "todo": todo, "dishes": done,
        "plating": {"at": hm(table), "minutes": PLATING}, "burners": kitchen.burners, "cooks": kitchen.cooks, "link": _share(dishes, kitchen, eat),
    }


def _list(v: dict) -> str:
    rows = []
    for t in v["todo"]:
        uses = t["uses"]
        if t["going"]:
            how = "하던 일"
        elif "hands" in uses:
            how = "불 앞에서" if "burner" in uses else "손으로"
        elif uses:
            how = {"burner": "불에 올려 두기", "rice_cooker": "밥솥", "oven": "오븐"}[uses[0]]
        else:
            how = "두기"
        rows.append(f"- {t['at']} [{t['dish']} {t['step']}] {t['do']} ({t['minutes']}분, {how})")
    rows.append(f"- {v['plating']['at']} 상 차리기 ({v['plating']['minutes']}분)")
    return "\n".join(rows)


def _ready(v: dict) -> str:
    rows = []
    for d in v["dishes"]:
        if d["finished"]:
            rows.append(f"- {d['dish']}: 이미 다 됐어요." + {"now": " 상에 올리기 전에 한 번 데우세요", "warm": " 뚜껑을 덮어 두세요", "cool": ""}[d["serve"]])
        elif d["wait"] <= PLATING:
            rows.append(f"- {d['dish']}: {d['ready']}에 완성. 바로 상에 올려요")
        elif d["serve"] == "cool":
            rows.append(f"- {d['dish']}: {d['ready']}에 완성. 식어도 되는 요리예요")
        elif d["serve"] == "warm":
            rows.append(f"- {d['dish']}: {d['ready']}에 완성. " + ("밥솥에 그대로 두세요" if d["dish"] == "밥" else "뚜껑을 덮어 두고, 식었으면 상에 올리기 전에 데우세요"))
        else:
            rows.append(f"- {d['dish']}: {d['ready']}에 완성. 먹을 때까지 {d['wait']}분이에요")
    return "\n".join(rows)


def find_dishes(query: str = "") -> tuple[dict, str]:
    got = search(query)
    if not got:
        return {"dishes": []}, f"기준표에 「{query}」에 맞는 요리가 없어요. 요리법을 단계와 분으로 나눠 table_timeline의 custom_dishes에 넣어 주세요."
    data, rows = [], []
    for d in got:
        wait = sum(s.minutes for s in d.steps if not s.uses)
        act = sum(s.minutes for s in d.steps if s.uses)
        extra = f", 재우기·담그기 같은 기다리는 시간 {wait}분" if wait else ""
        off = f" 공공 레시피 {d.official_min}분·{d.servings}인분" if d.official_min else ""
        rows.append(f"- {d.name}: 일하는 시간 {act}분{extra}.{off}")
        data.append({"name": d.name, "work_min": act, "wait_min": wait, "official_min": d.official_min, "servings": d.servings, "serve": d.serve,
                     "steps": [{"step": i, "do": s.do, "minutes": s.minutes, "uses": [k for k, v in USES.items() if v and v in s.uses]} for i, s in enumerate(d.steps, 1)]})
    detail = ""
    if len(got) == 1:
        detail = "\n\n단계\n" + "\n".join(f"{i}. {s.do} ({s.minutes}분)" for i, s in enumerate(got[0].steps, 1))
    return {"dishes": data}, "\n".join(rows) + detail + "\n\n출처: 농림수산식품교육문화정보원 레시피 기본정보·과정정보(공공데이터포털). " + NOTE


def plan_meal(dishes: list[str], eat_at: str, now: str | None = None, custom: list[dict] | None = None, burners: int = 2, cooks: int = 1, oven: bool = False) -> tuple[dict, str]:
    ds, k = load_dishes(dishes, custom), _kitchen(burners, cooks, oven)
    p = plan(ds, k)
    if now:
        eat, t = _coming(eat_at, now)
        if p.span > eat - t:  # 시작할 시각이 벌써 지났으면 지금부터 짠다
            return replan_meal(dishes, eat_at, now, [], custom, burners, cooks, oven)
    else:
        eat = eating(eat_at)
    v = view(ds, p, eat, k)
    link = f"\n\n부엌에서 볼 화면: {v['link']}" if v["link"] else ""
    text = f"## {v['eat_at']}에 먹으려면 {v['start_at']}에 시작하세요\n\n모두 {dur(v['total'])} 걸려요. 화구 {burners}개, 요리하는 사람 {cooks}명으로 짰어요.\n\n{_list(v)}\n\n### 다 되는 시각\n{_ready(v)}{link}\n\n{_note(ds)} 하다가 늦어지면 catch_up에 지금 시각과 어디까지 했는지 알려 주세요."
    return v, text


def _coming(eat_at: str, now: str) -> tuple[int, int]:
    eat, t = pair(eat_at, now)
    if eat <= t:
        raise PlanError(f"먹을 시각 {hm(eat)}에서 {josa(dur(t - eat), '이', '가')} 지났어요. 몇 시에 먹을지 다시 알려 주세요." if eat < t else "먹을 시각과 지금 시각이 같아요. 몇 시에 먹을지 다시 알려 주세요.")
    return eat, t


def _syllables(t: str) -> set[str]:
    return {c for c in squash(t) if "가" <= c <= "힣"}


def step_no(dish: Dish, said: int | str) -> int:
    """단계를 번호(1부터)나 이름(「재우기」, 「불고기 재우기」, 「2」)으로 받아 번호로 바꾼다."""
    n = len(dish.steps)
    if isinstance(said, str):
        t = squash(said)
        for w in (dish.name, *dish.words):
            t = t.replace(squash(w), "")
        for tail in ("까지", "끝", "했어요", "했음", "중"):
            t = t[: -len(tail)] if t.endswith(tail) and len(t) > len(tail) else t
        if t.isdigit():
            said = int(t)
        else:
            names = [squash(s.do) for s in dish.steps]
            hit = [i for i, x in enumerate(names) if x == t] or [i for i, x in enumerate(names) if t and (t in x or x in t)]
            if not hit and t:
                score = [len(_syllables(t) & _syllables(x) - {"기"}) for x in names]
                best = max(score)
                hit = [i for i, v in enumerate(score) if v == best and v > 0]
            if len(hit) != 1:
                steps = ", ".join(f"{i}. {s.do}" for i, s in enumerate(dish.steps, 1))
                raise PlanError(f"{dish.name}에서 「{str(said)[:20]}」{'이 어느 단계인지 헷갈려요' if hit else '에 맞는 단계를 못 찾았어요'}. {dish.name} 단계: {steps}. 번호나 이 이름으로 알려 주세요.")
            return hit[0] + 1
    if not 1 <= said <= n:
        raise PlanError(f"{dish.name}의 단계 번호는 1부터 {n}까지예요.")
    return said


def _progress(ds: tuple[Dish, ...], progress: list[dict]):
    done, doing = set(), []
    for g in progress:
        idx = next((i for i, d in enumerate(ds) if squash(d.name) == squash(g["dish"]) or find(g["dish"]) is d), None)
        if idx is None:
            raise PlanError(f"{josa('「' + g['dish'] + '」', '은', '는')} 이번 상에 없는 요리예요. 이번 상: {', '.join(d.name for d in ds)}")
        finished = [step_no(ds[idx], x) for x in g.get("done") or []]
        now_on = step_no(ds[idx], g["doing"]) if g.get("doing") not in (None, "", 0) else None
        done |= {(idx, x - 1) for x in finished}
        if now_on:
            i = now_on - 1
            left, gone = g.get("minutes_left"), g.get("minutes_in")
            if left is None and gone is not None:
                left = ds[idx].steps[i].minutes - gone  # 「재운 지 5분」은 남은 분으로 바꾼다
            if left is not None and left > 300:
                raise PlanError(f"{ds[idx].name}에 {left}분이 남았다고 들어왔어요. 300분 안쪽으로 다시 알려 주세요.")
            doing.append(Doing(idx, i, max(1, int(left if left is not None else ds[idx].steps[i].minutes))))
    # 뒤 단계를 끝냈으면 앞 단계도 끝낸 것이다
    stack = [*done, *((x.dish, x.step) for x in doing)]
    while stack:
        d, i = stack.pop()
        for b in ds[d].before(i):
            if (d, b) not in done:
                done.add((d, b))
                stack.append((d, b))
    doing = [x for x in doing if (x.dish, x.step) not in done]
    return frozenset(done), tuple(sorted(doing, key=lambda x: (x.dish, x.step)))


def _without(ds: tuple[Dish, ...], k: Kitchen, room: int, doing: tuple[Doing, ...], done: frozenset[tuple[int, int]]) -> list[dict]:
    """아직 손대지 않은 요리를 하나 빼면 얼마나 늦는지. 늦지 않는 것이 있으면 그것만, 없으면 가장 덜 늦는 것 하나"""
    touched = {d for d, _ in done} | {x.dish for x in doing}
    out = []
    for i, dish in enumerate(ds):
        if i in touched or len(ds) == 1:
            continue
        at = {o: n for n, o in enumerate(o for o in range(len(ds)) if o != i)}
        late = lateness(tuple(d for n, d in enumerate(ds) if n != i), k, room, tuple(Doing(at[x.dish], x.step, x.left) for x in doing), frozenset((at[d], s) for d, s in done))
        out.append({"drop": dish.name, "late": late})
    out.sort(key=lambda o: (o["late"], o["drop"] == "밥"))
    return [o for o in out if not o["late"]] or out[:1]


def replan_meal(dishes: list[str], eat_at: str, now: str, progress: list[dict], custom: list[dict] | None = None, burners: int = 2, cooks: int = 1, oven: bool = False) -> tuple[dict, str]:
    ds, k = load_dishes(dishes, custom), _kitchen(burners, cooks, oven)
    eat, t = pair(eat_at, now)
    done, doing = _progress(ds, progress)
    if sum(len(d.steps) for d in ds) == len(done):
        real = max(eat, t + PLATING)
        v = {"eat_at": hm(real), "late": 0, "todo": [], "dishes": [], "start_at": hm(t), "total": PLATING, "plating": {"at": hm(real - PLATING), "minutes": PLATING}, "burners": burners, "cooks": cooks, "link": None, "drop": []}
        return v, "요리가 모두 끝났어요. 상을 차리세요."
    if not doing and eat - t > 600:
        raise PlanError("먹을 시각까지 열 시간 넘게 남았어요. 시각을 다시 확인해 주세요.")
    room = eat - PLATING - t
    p, _ = replan(ds, k, room, doing, done)
    real = max(eat, t + p.span) if doing or p.span > eat - t else eat
    late = real - eat
    v = view(ds, p, real, k, doing)
    v["late"], v["drop"] = late, _without(ds, k, max(0, room), doing, done) if late and room > 0 else []
    head = f"## {hm(real)}에 먹을 수 있어요. 정한 시각보다 {late}분 늦어요" if late else f"## 그대로 {hm(eat)}에 먹을 수 있어요"
    first = next((x for x in v["todo"] if not x["going"] and x["uses"]), None)
    nxt = f"지금 할 일: {first['dish']}, {first['do']}" if first and first["at"] == hm(t) else f"다음 일은 {first['at']}에 시작해요: {first['dish']}, {first['do']}" if first else "하던 일이 끝나면 상을 차리세요"
    tail = "".join(f"\n- {josa(o['drop'], '을', '를')} 빼거나 사 오면 " + (f"{hm(eat + o['late'])}에 먹을 수 있어요({o['late']}분 늦음)" if o["late"] else f"{hm(eat)}에 먹을 수 있어요") for o in v["drop"])
    return v, f"{head}\n\n{nxt}\n\n{_list(v)}\n\n### 다 되는 시각\n{_ready(v)}" + (f"\n\n### 더 일찍 먹고 싶다면{tail}" if tail else "") + f"\n\n{_note(ds)}"


def what_fits(dishes: list[str], eat_at: str, now: str, custom: list[dict] | None = None, burners: int = 2, cooks: int = 1, oven: bool = False) -> tuple[dict, str]:
    ds, k = load_dishes(dishes, custom), _kitchen(burners, cooks, oven)
    eat, t = _coming(eat_at, now)
    room = eat - t
    p, late = replan(ds, k, room - PLATING, (), frozenset())
    if not late:
        return {"fits": True, "minutes": room, "start_at": hm(eat - p.span), "options": []}, f"{dur(room)} 안에 모두 할 수 있어요. {hm(eat - p.span)}에 시작하면 돼요. 순서는 just_check 없이 다시 물으면 짜 드려요."
    opts = []
    for out in range(1, len(ds)):
        for drop in combinations(range(len(ds)), out):
            keep = tuple(d for i, d in enumerate(ds) if i not in drop)
            need = fastest(keep, k, room - PLATING) + PLATING
            if need <= room:
                opts.append({"drop": [ds[i].name for i in drop], "keep": [d.name for d in keep], "total": need, "spare": room - need})
        if opts:
            break
    opts.sort(key=lambda o: ("밥" in o["drop"], o["spare"], o["drop"]))
    opts = opts[:4]
    rows = [f"- {josa(', '.join(o['drop']), '을', '를')} 사 오거나 다음에 하면 나머지를 {dur(o['total'])} 만에 끝내요" for o in opts]
    body = "\n".join(rows) if rows else "- 어느 걸 빼도 시간이 모자라요. 먹을 시각을 늦추는 게 좋겠어요"
    return {"fits": False, "minutes": room, "late": late, "possible_at": hm(eat + late), "options": opts}, f"## {dur(room)} 안에 다 하기는 어려워요\n\n모두 하면 {hm(eat + late)}에 먹을 수 있어요({late}분 늦음). {hm(eat)}에 먹으려면:\n{body}"


def defaults() -> list[dict]:
    return [{"key": d.key, "name": d.name, "work": sum(s.minutes for s in d.steps if s.uses), "wait": sum(s.minutes for s in d.steps if not s.uses)} for d in DISHES]
