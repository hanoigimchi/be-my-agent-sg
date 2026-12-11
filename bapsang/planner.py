"""먹을 시각에서 거꾸로 순서를 짠다. 손·화구·밥솥·오븐은 한 번에 쓸 수 있는 수가 정해져 있다."""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from functools import lru_cache
from heapq import heapify, heappop, heappush

from .dishes import Dish

PLATING = 3  # 밥 푸고 상 차리는 시간
TRIES = 500
MAX_SPAN = 600
COLD = {"now": 3, "warm": 0.1, "cool": 0}  # 다 되고 나서 기다리는 것을 얼마나 꺼리는가


class PlanError(ValueError):
    """사용자에게 그대로 보여 줄 수 있는 안내"""


@dataclass(frozen=True)
class Kitchen:
    burners: int = 2
    cooks: int = 1
    oven: bool = False

    def cap(self, r: str) -> int:
        return {"h": self.cooks, "b": self.burners, "r": 1, "o": int(self.oven)}[r]


@dataclass(frozen=True)
class Doing:
    dish: int
    step: int
    left: int


@dataclass(frozen=True)
class Placed:
    dish: int
    step: int
    start: int  # 상 차리기 시작을 0으로 본 분. 앞일수록 음수
    end: int


@dataclass
class Plan:
    placed: list[Placed]
    waits: list[int]  # 요리마다 다 되고 나서 먹을 때까지 기다리는 분
    span: int  # 첫 일부터 먹을 때까지
    score: float = field(default=0.0)


def _blocks(dishes: tuple[Dish, ...], skip: frozenset[tuple[int, int]]):
    """바로 이어서 해야 하는 단계는 한 덩어리로 묶는다."""
    blocks = []
    where: dict[tuple[int, int], tuple[int, int, int]] = {}
    for d, dish in enumerate(dishes):
        cur: list[int] = []
        for i in range(len(dish.steps)):
            if (d, i) in skip:
                continue
            tied = bool(cur) and cur[-1] == i - 1 and dish.linked(i)
            if cur and not tied:
                blocks.append((d, cur))
                cur = []
            cur.append(i)
        if cur:
            blocks.append((d, cur))
    for b, (d, steps) in enumerate(blocks):
        t = 0
        for i in steps:
            m = dishes[d].steps[i].minutes
            where[(d, i)] = (b, t, t + m)
            t += m
    return blocks, where


class _Work:
    """남은 일을 덩어리로 묶고, 앞으로·거꾸로 채워 넣는 계산을 맡는다. 거꾸로 잰 시간 = 상 차리기까지 남은 분."""

    def __init__(self, dishes: tuple[Dish, ...], kitchen: Kitchen, doing: tuple[Doing, ...], done: frozenset[tuple[int, int]]):
        self.dishes, self.kitchen, self.doing = dishes, kitchen, doing
        self.fixed = {(x.dish, x.step): (0, x.left) for x in doing}  # 지금부터 잰 시작과 끝이 정해진 일
        self._levels(None)
        self._carry_on(done)
        self.left = {k: e for k, (_, e) in self.fixed.items()}
        blocks, self.where = _blocks(dishes, frozenset(done | set(self.left)))
        self.blocks, self.n = blocks, len(blocks)
        n = self.n
        self.length = [sum(dishes[d].steps[i].minutes for i in steps) for d, steps in blocks]
        self.fwd, self.rev = [], []  # 덩어리가 쓰는 손·화구를 1분 칸으로 적은 것(앞으로, 거꾸로)
        for b, (d, steps) in enumerate(blocks):
            f: dict[str, int] = {}
            r: dict[str, int] = {}
            for i in steps:
                _, st, e = self.where[(d, i)]
                bits = (1 << (e - st)) - 1
                for x in dishes[d].steps[i].uses:
                    f[x] = f.get(x, 0) | bits << st
                    r[x] = r.get(x, 0) | bits << (self.length[b] - e)
            self.fwd.append(f)
            self.rev.append(r)
        # (뒤 덩어리, 그 안에서 시작하는 칸, 내 덩어리 안에서 끝나는 칸)
        self.succ: list[list[tuple[int, int, int]]] = [[] for _ in range(n)]
        self.pred: list[list[tuple[int, int, int]]] = [[] for _ in range(n)]
        self.ready = [0] * n  # 하던 일이 끝나야 시작할 수 있는 때
        for (d, i), (b, st, _) in self.where.items():
            for p in dishes[d].before(i):
                if (d, p) in self.where:
                    pb, _, pe = self.where[(d, p)]
                    if pb != b:
                        self.succ[pb].append((b, st, pe))
                        self.pred[b].append((pb, st, pe))
                elif (d, p) in self.left:
                    self.ready[b] = max(self.ready[b], self.left[(d, p)] - st)

        # 자주 쓰는 값을 미리 적어 둔다: 자원마다 이어서 쓰는 구간, 먼저 해야 할 덩어리 수, 이어질 덩어리
        self.fwd_runs = [[(x, _runs(m)) for x, m in f.items()] for f in self.fwd]
        self.rev_runs = [[(x, _runs(m)) for x, m in r.items()] for r in self.rev]
        self.next = [sorted({x[0] for x in self.succ[b]}) for b in range(n)]
        self.prev = [sorted({x[0] for x in self.pred[b]}) for b in range(n)]
        placed = set(self.where) | set(self.fixed)
        self.from_now = any(not dishes[d].steps[i].uses and not any((d, q) in placed for q in dishes[d].before(i)) for d, i in self.where)

    def _carry_on(self, done: frozenset[tuple[int, int]]) -> None:
        """데치는 중이거나 막 데쳤으면 헹구기를 바로 이어 붙인다."""
        queue = sorted((e, k) for k, (_, e) in self.fixed.items()) + [(0, k) for k in sorted(done)]
        while queue:
            end, (d, i) = queue.pop(0)
            dish, n = self.dishes[d], i + 1
            if n >= len(dish.steps) or (d, n) in done or (d, n) in self.fixed or not dish.linked(n):
                continue
            hot = {"b", "r", "o"}
            if not (hot & set(dish.steps[i].uses) or (dish.steps[i].uses and hot & set(dish.steps[n].uses))):
                continue
            if any(p != i and (d, p) not in done for p in dish.before(n)):
                continue
            lv, m = self._levels(None), dish.steps[n].minutes
            while any(lv[x][-1] & (((1 << m) - 1) << end) for x in dish.steps[n].uses):
                end += 1
            self.fixed[(d, n)] = (end, end + m)
            queue.append((end + m, (d, n)))

    def floor(self) -> int:
        """아무리 잘해도 이보다 빨리 끝낼 수는 없는 시간: 손·화구가 일할 시간과 가장 긴 줄기 중 큰 것"""
        use = dict.fromkeys("hbro", 0)
        for (d, i), (st, e) in self.fixed.items():
            for r in self.dishes[d].steps[i].uses:
                use[r] += e - st
        for m in self.fwd:
            for r, bits in m.items():
                use[r] += bits.bit_count()
        most = max([-(-v // self.kitchen.cap(r)) for r, v in use.items() if v], default=0)
        ends: dict[tuple[int, int], int] = dict(self.left)
        for d, i in sorted(self.where):
            ends[(d, i)] = self.dishes[d].steps[i].minutes + max((ends.get((d, p), 0) for p in self.dishes[d].before(i)), default=0)
        return max([most, *ends.values()])

    def _levels(self, room: int | None) -> dict[str, list[int]]:
        """하던 일이 차지한 칸. room이 있으면 거꾸로 잰 칸으로 적는다."""
        lv = {r: [0] * self.kitchen.cap(r) for r in "hbro"}
        for (d, i), (st, e) in self.fixed.items():
            bits = ((1 << (e - st)) - 1) << (st if room is None else room - e)
            for r in self.dishes[d].steps[i].uses:
                if not _put(lv[r], bits):
                    raise PlanError("한꺼번에 한다고 한 일이 손이나 화구 수보다 많아요. 지금 하는 일을 다시 알려 주세요.")
        return lv

    def forward(self, key: list[float]) -> tuple[int, list[int]]:
        lv, start, span = self._levels(None), [0] * self.n, max(self.left.values(), default=0)
        wait = [len(x) for x in self.prev]
        ready = [(key[b], b) for b in range(self.n) if not wait[b]]
        heapify(ready)
        while ready:
            _, b = heappop(ready)
            t = self.ready[b]
            for pb, st, pe in self.pred[b]:
                t = max(t, start[pb] + pe - st)
            t = _first_free(lv, self.fwd_runs[b], t)
            for x, m in self.fwd[b].items():
                _put(lv[x], m << t)
            start[b] = t
            span = max(span, t + self.length[b])
            for o in self.next[b]:
                wait[o] -= 1
                if not wait[o]:
                    heappush(ready, (key[o], o))
        return span, start

    def backward(self, key: list[float], room: int | None) -> list[int] | None:
        """덩어리마다 끝나는 때(거꾸로 잰 분). 들어가지 않으면 None"""
        lv, at, length = self._levels(room), [0] * self.n, self.length
        limit = MAX_SPAN if room is None else room
        wait = [len(x) for x in self.next]
        ready = [(key[b], b) for b in range(self.n) if not wait[b]]
        heapify(ready)
        while ready:
            _, b = heappop(ready)
            r = 0
            for sb, st, pe in self.succ[b]:
                r = max(r, at[sb] + length[sb] - st - (length[b] - pe))
            r = _first_free(lv, self.rev_runs[b], r)
            if r > limit - length[b] - self.ready[b]:
                return None
            for x, m in self.rev[b].items():
                _put(lv[x], m << r)
            at[b] = r
            for o in self.prev[b]:
                wait[o] -= 1
                if not wait[o]:
                    heappush(ready, (key[o], o))
        return at

    def score(self, at: list[int], room: int | None) -> tuple[float, int, list[int]]:
        """(점수, 걸리는 분, 요리마다 기다리는 분). 작을수록 좋다"""
        waits: list[int | None] = [None] * len(self.dishes)
        span = room if self.from_now and room is not None else 0
        for b, (d, _) in enumerate(self.blocks):
            if waits[d] is None or at[b] < waits[d]:
                waits[d] = at[b]
            span = max(span, at[b] + self.length[b])
        if room is not None:
            for (d, _), (st, e) in self.fixed.items():
                if waits[d] is None or room - e < waits[d]:
                    waits[d] = room - e
                span = max(span, room - st)
        got = [0 if w is None else w + PLATING for w in waits]
        span += PLATING
        cold = sum(max(0, got[d] - PLATING) ** 1.5 * COLD[dish.serve] for d, dish in enumerate(self.dishes))
        return cold + span * (0.6 if room is None else 0.1) + sum(got) * 0.02, span, got

    def settle(self, start: list[int], room: int) -> list[int]:
        """앞으로 채운 순서를 그대로 두고, 들어갈 틈이 있으면 하나씩 뒤로 민다. 늘 들어가는 답이 나온다."""
        at = [room - start[b] - self.length[b] for b in range(self.n)]
        for _ in range(3):
            for b in sorted(range(self.n), key=lambda x: (at[x], x)):
                lv = self._levels(room)
                for o in range(self.n):
                    if o != b:
                        for x, m in self.rev[o].items():
                            _put(lv[x], m << at[o])
                r = 0
                for sb, st, pe in self.succ[b]:
                    r = max(r, at[sb] + self.length[sb] - st - (self.length[b] - pe))
                while r < at[b] and any(lv[x][-1] & (m << r) for x, m in self.rev[b].items()):
                    r += 1
                at[b] = r
        return at

    def plan(self, at: list[int], room: int | None) -> Plan:
        length, dishes = self.length, self.dishes
        placed = [Placed(d, i, -(at[b] + length[b] - st), -(at[b] + length[b] - e)) for (d, i), (b, st, e) in self.where.items()]
        if room is not None:
            placed += [Placed(d, i, st - room, e - room) for (d, i), (st, e) in self.fixed.items()]
        # 그냥 두는 시간은 앞 단계가 끝나자마자 시작한 것으로 적는다
        ends = {(p.dish, p.step): p.end for p in placed}
        for j, p in enumerate(placed):
            if not dishes[p.dish].steps[p.step].uses and (p.dish, p.step) not in self.left:
                pre = [ends[(p.dish, q)] for q in dishes[p.dish].before(p.step) if (p.dish, q) in ends]
                if not pre and room is not None:
                    pre = [-room]  # 앞 단계를 벌써 끝냈으면 지금부터 둔다
                if pre and max(pre) < p.start:
                    placed[j] = Placed(p.dish, p.step, max(pre), p.end)
        score, span, waits = self.score(at, room)
        return Plan(sorted(placed, key=lambda p: (p.start, p.end, p.dish, p.step)), waits, span, score)


def _runs(bits: int) -> list[tuple[int, int]]:
    """1이 이어진 구간들의 (시작, 길이)"""
    out, at = [], 0
    while bits:
        skip = (bits & -bits).bit_length() - 1
        bits >>= skip
        n = (~bits & (bits + 1)).bit_length() - 1
        out.append((at + skip, n))
        bits >>= n
        at += skip + n
    return out


def _first_free(lv: dict[str, list[int]], need: list[tuple[str, list[tuple[int, int]]]], t: int) -> int:
    """t부터 뒤로 가며 필요한 자원이 모두 비는 첫 시각"""
    full = 0  # t에서 몇 분 뒤에 시작하면 안 되는지
    for x, runs in need:
        top = lv[x][-1]
        if not top:
            continue
        for at, n in runs:
            hit, w = top >> (t + at), 1
            while w < n:  # 길이 n 안에 막힌 칸이 하나라도 있으면 막힌 시각이다
                k = min(w, n - w)
                hit |= hit >> k
                w += k
            full |= hit
    return t + (~full & (full + 1)).bit_length() - 1


def _put(level: list[int], bits: int) -> bool:
    for k in range(len(level)):
        hit = level[k] & bits
        level[k] |= bits
        bits = hit
    return bits == 0


def _nudge(rnd: random.Random, key: list[float]) -> list[float]:
    key, n = list(key), len(key)
    for _ in range(1 + rnd.randrange(2)):
        key[rnd.randrange(n)] = rnd.uniform(min(key) - 1, max(key) + 1)
    return key


def _search(w: _Work, room: int | None, seeds: list[list[float]], sure: list[int] | None = None) -> Plan:
    """따뜻한 요리가 덜 기다리는 순서를 찾는다."""
    rnd = random.Random(7)
    best = best_key = None
    low = 0.0
    if sure is not None:
        best, low, best_key = sure, w.score(sure, room)[0], seeds[0]
        if not w.n:
            return w.plan(sure, room)
    for t in range(TRIES):
        if t < len(seeds):
            key = seeds[t]
        elif t % 4 == 0 or best_key is None:
            key = [rnd.random() * 100 for _ in range(w.n)]
        else:
            key = _nudge(rnd, best_key)
        at = w.backward(key, room)
        if at is None:
            continue
        got = w.score(at, room)[0]
        if best is None or got < low - 1e-9:
            best, low, best_key = at, got, key
    if best is None:
        raise PlanError("열 시간 안에 끝나는 순서를 찾지 못했어요. 요리 수를 줄여 주세요.")
    return w.plan(best, room)


def _fastest(w: _Work, room: int, tries: int = TRIES) -> tuple[int, list[int]]:
    """지금부터 남은 일을 가장 빨리 끝내는 시간과 덩어리마다 시작하는 때. room 안에 들면 거기서 멈춘다."""
    rnd = random.Random(11)
    rest = [0] * w.n  # 뒤에 이어질 일이 긴 것부터 하면 대체로 빨리 끝난다
    for _ in range(w.n):
        for b in range(w.n):
            rest[b] = w.length[b] + max((rest[s[0]] for s in w.succ[b]), default=0)
    key = [float(-x) for x in rest]
    floor = max(room, w.floor())
    best, best_key = None, key
    for t in range(tries):
        if t:
            key = [rnd.random() * 100 for _ in range(w.n)] if t % 5 == 0 else _nudge(rnd, best_key)
        span, start = w.forward(key)
        for _ in range(3):  # 뒤로 밀었다가 앞으로 당기면 틈이 줄어든다
            order = [float(-(start[b] + w.length[b])) for b in range(w.n)]
            at = w.backward(order, span)
            if at is None:
                break
            s2, start2 = w.forward([float(-(at[b] + w.length[b])) for b in range(w.n)])
            if s2 >= span:
                break
            span, start = s2, start2
        if best is None or span < best:
            best, best_key = span, [float(x) for x in start]
            first = start
        if best <= floor:
            break
    return best, first


def check(dishes: tuple[Dish, ...], kitchen: Kitchen) -> None:
    if not dishes:
        raise PlanError("요리를 한 가지 이상 알려 주세요.")
    if len(dishes) > 7:
        raise PlanError(f"한 번에 일곱 가지까지 짤 수 있어요. 지금은 {len(dishes)}가지예요.")
    for d in dishes:
        for s in d.steps:
            for r in s.uses:
                if not kitchen.cap(r):
                    raise PlanError(f"{d.name}에는 오븐이 필요해요. 오븐이 있으면 oven을 켜고, 없으면 다른 방법으로 익히는 단계로 바꿔 주세요.")


@lru_cache(maxsize=512)
def plan(dishes: tuple[Dish, ...], kitchen: Kitchen) -> Plan:
    check(dishes, kitchen)
    w = _Work(dishes, kitchen, (), frozenset())
    return _search(w, None, [[float(-x) for x in w.length], [float(b) for b in range(w.n)]])


@lru_cache(maxsize=512)
def replan(dishes: tuple[Dish, ...], kitchen: Kitchen, room: int, doing: tuple[Doing, ...], done: frozenset[tuple[int, int]]) -> tuple[Plan, int]:
    """room분 안에 상을 차릴 수 있으면 그대로, 아니면 가장 이른 시각을 찾는다. (계획, 늦어지는 분)"""
    check(dishes, kitchen)
    room = max(0, room)
    w = _Work(dishes, kitchen, doing, done)
    span, start = _fastest(w, room)
    real = max(room, span)
    sure = w.settle(start, real)
    return _search(w, real, [[float(x) for x in sure]], sure), real - room


@lru_cache(maxsize=512)
def lateness(dishes: tuple[Dish, ...], kitchen: Kitchen, room: int, doing: tuple[Doing, ...], done: frozenset[tuple[int, int]]) -> int:
    """replan이 돌려주는 「늦어지는 분」만 구한다"""
    check(dishes, kitchen)
    room = max(0, room)
    return max(0, _fastest(_Work(dishes, kitchen, doing, done), room)[0] - room)


@lru_cache(maxsize=1024)
def fastest(dishes: tuple[Dish, ...], kitchen: Kitchen, room: int) -> int:
    """처음부터 모두 해서 상을 차리기까지 걸리는 분. room 안에 드는지 볼 때 쓴다"""
    check(dishes, kitchen)
    w = _Work(dishes, kitchen, (), frozenset())
    return w.floor() if w.floor() > room else _fastest(w, room, 80)[0]
