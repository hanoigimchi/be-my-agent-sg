"""기획서에 적은 테스트 시나리오를 그대로 부른다: uv run python tests/scenario.py http://127.0.0.1:8792/mcp"""
import asyncio, sys
from mcp import Client

MENU = ["밥", "된장찌개", "호박전", "불고기", "시금치나물"]
CALLS = [
    ("1. 다섯 가지를 일곱 시에", "plan_meal", {"dishes": MENU, "eat_at": "19:00", "burners": 2}),
    ("2. 여섯 시인데 밑손질만 했다", "replan_meal", {"dishes": MENU, "eat_at": "19:00", "now": "18:10", "progress": [{"dish": "밥", "done": [1]}, {"dish": "불고기", "done": [1, 2], "doing": 3, "minutes_left": 25}, {"dish": "호박전", "done": [1, 2]}]}),
    ("3. 다섯 시 반에 갈비찜까지 하고 싶다", "what_fits", {"dishes": ["밥", "갈비찜", "잡채", "호박전"], "eat_at": "19:00", "now": "17:30"}),
    ("4. 기준표에 없는 카레를 넣는다", "plan_meal", {"dishes": ["밥"], "eat_at": "19:00", "custom_dishes": [{"name": "카레", "steps": [{"do": "채소와 고기 썰기", "minutes": 12}, {"do": "볶기", "minutes": 5, "uses": ["hands", "burner"]}, {"do": "끓이기", "minutes": 20, "uses": ["burner"]}]}]}),
    ("5. 불고기 단계 보기", "find_dishes", {"query": "불고기"}),
]


async def main(url):
    async with Client(url) as c:
        for title, name, args in CALLS:
            r = await c.call_tool(name, args)
            print(f"\n===== {title} ({name})\n{r.content[0].text}")


asyncio.run(main(sys.argv[1]))
