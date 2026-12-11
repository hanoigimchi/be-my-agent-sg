"""켜 둔 서버에 MCP로 붙어 같은 질문을 스무 번씩 물어봐요: uv run python tests/mcp_smoke.py http://127.0.0.1:8792/mcp"""
import asyncio, statistics, sys, time
from mcp import Client

MENU = ["밥", "된장찌개", "호박전", "불고기", "시금치나물"]
CALLS = [
    ("dish_steps", {"query": "찌개"}),
    ("table_timeline", {"dishes": MENU, "eat_at": "19:00"}),
    ("table_timeline", {"dishes": ["밥"], "eat_at": "19:00", "custom_dishes": [{"name": "카레", "steps": [{"do": "채소 썰기", "minutes": 12}, {"do": "볶기", "minutes": 5, "uses": ["hands", "burner"]}, {"do": "끓이기", "minutes": 20, "uses": ["burner"]}]}]}),
    ("catch_up", {"dishes": MENU, "eat_at": "19:00", "now": "18:20", "progress": [{"dish": "밥", "doing": 2, "minutes_left": 30}, {"dish": "불고기", "done": [1, 2], "doing": 3, "minutes_left": 20}]}),
    ("catch_up", {"dishes": MENU, "eat_at": "19:00", "now": "18:10", "progress": [{"dish": "밥", "done": ["쌀 씻기"]}, {"dish": "불고기", "doing": "재우기", "minutes_in": 5}, {"dish": "호박전", "done": ["절이기"]}]}),
    ("table_timeline", {"dishes": ["밥", "갈비찜", "잡채", "호박전"], "eat_at": "19:00", "now": "17:30", "just_check": True}),
    ("table_timeline", {"dishes": ["마라탕"], "eat_at": "19:00"}),
]


async def main(url):
    async with Client(url) as c:
        for t in (await c.list_tools()).tools:
            print(t.name, "설명", len(t.description), "자", t.annotations.model_dump(exclude_none=True, by_alias=True))
        for name, args in CALLS:
            out, ms = set(), []
            for _ in range(20):
                s = time.perf_counter()
                r = await c.call_tool(name, args)
                ms.append((time.perf_counter() - s) * 1000)
                out.add(r.content[0].text)
            print(name, "서로 다른 답", len(out), "| 길이", len(r.content[0].text), "| 중앙", round(statistics.median(ms), 1), "ms 최대", round(max(ms), 1), "ms", "| 오류 안내: " + r.content[0].text if r.is_error else "")


asyncio.run(main(sys.argv[1]))
