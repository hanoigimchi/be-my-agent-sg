"""기획서에 실은 부엌 장면을 서버에 그대로 물어봐요: uv run python tests/kitchen_walkthrough.py http://127.0.0.1:8792/mcp"""
import asyncio, sys
from mcp import Client

MENU = ["밥", "된장찌개", "호박전", "불고기", "시금치나물"]
CALLS = [
    ("1. 다섯 가지를 일곱 시에", "table_timeline", {"dishes": MENU, "eat_at": "19:00", "burners": 2}),
    ("2. 여섯 시 십 분, 밑손질만 했어요", "catch_up", {"dishes": MENU, "eat_at": "19:00", "now": "18:10", "progress": [{"dish": "밥", "done": ["쌀 씻기"]}, {"dish": "불고기", "doing": "재우기", "minutes_in": 5}, {"dish": "호박전", "done": ["절이기"]}]}),
    ("3. 다섯 시 반, 갈비찜까지 될까요", "table_timeline", {"dishes": ["밥", "갈비찜", "잡채", "호박전"], "eat_at": "19:00", "now": "17:30", "just_check": True}),
    ("4. 기준표에 없는 카레", "table_timeline", {"dishes": ["밥"], "eat_at": "19:00", "custom_dishes": [{"name": "카레", "steps": [{"do": "채소와 고기 썰기", "minutes": 12}, {"do": "볶기", "minutes": 5, "uses": ["hands", "burner"]}, {"do": "끓이기", "minutes": 20, "uses": ["burner"]}]}]}),
    ("5. 불고기 단계", "dish_steps", {"query": "불고기"}),
]


async def main(url):
    async with Client(url) as c:
        for title, name, args in CALLS:
            r = await c.call_tool(name, args)
            print(f"\n===== {title} ({name})\n{r.content[0].text}")


asyncio.run(main(sys.argv[1]))
