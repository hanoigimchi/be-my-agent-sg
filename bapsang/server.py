from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Annotated, Literal

import uvicorn
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult, TextContent, ToolAnnotations
from pydantic import BaseModel, Field, ValidationError
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, PlainTextResponse, Response

from . import service
from .clock import josa
from .planner import PlanError

WEB = Path(__file__).resolve().parent.parent / "web"
HEAD = {"content-security-policy": "default-src 'self'; frame-ancestors 'none'", "x-content-type-options": "nosniff", "referrer-policy": "no-referrer"}

# 값이 틀렸을 때 무엇을 다시 물어야 하는지 알려 줄 이름
FIELDS = {
    "dishes": "요리 이름", "dish": "요리 이름", "name": "요리 이름", "query": "찾을 요리 이름", "eat_at": "먹을 시각", "now": "지금 시각", "progress": "어디까지 했는지", "done": "끝낸 단계",
    "doing": "지금 하고 있는 단계", "minutes_in": "그 단계를 한 지 몇 분", "just_check": "되는지만 볼지", "minutes_left": "남은 분", "minutes": "걸리는 분", "custom_dishes": "직접 넣는 요리", "steps": "요리 단계", "do": "할 일", "uses": "쓰는 것", "after": "먼저 끝낼 단계 번호",
    "right_after": "바로 이어서 하는지", "serve": "다 된 뒤 두는 법", "burners": "화구 수", "cooks": "요리하는 사람 수", "oven": "오븐이 있는지",
}
CHOICES = {
    "uses": {"hands": "손", "burner": "화구", "oven": "오븐", "rice_cooker": "밥솥", "wait": "그냥 두기"},
    "serve": {"right_away": "바로 먹기", "keep_warm": "따뜻하게 두기", "cool_ok": "식어도 되기"},
}


def ask_again(e: ValidationError) -> str:
    """틀린 값마다 무엇을 어떻게 다시 알려 주면 되는지 한국어로 적는다."""
    rows = []
    for x in e.errors(include_url=False):
        key = next((k for k in reversed(x["loc"]) if k in FIELDS), None)
        what, kind, got = FIELDS.get(key, "넣은 값"), x["type"], x.get("input")
        step = next((f" {x['loc'][i + 1] + 1}번 단계의" for i, k in enumerate(x["loc"][:-1]) if k == "steps" and isinstance(x["loc"][i + 1], int)), "")
        said = f"(지금 {got})" if isinstance(got, (int, float)) and not isinstance(got, bool) else f"(지금 「{got[:20]}{'…' if len(got) > 20 else ''}」)" if isinstance(got, str) and got else ""
        if kind == "missing":
            how = f"{josa(what, '이', '가')} 빠졌어요. 알려 주세요."
        elif kind.startswith("int_"):
            how = f"{josa(what, '은', '는')} 소수나 글자 없이 1, 2, 3 같은 수로 알려 주세요{said}." + (" 1분보다 짧거나 2분 30초처럼 나뉘면 올려서 적어 주세요." if key in ("minutes", "minutes_left") else "")
        elif kind == "string_too_long":
            how = f"{josa(what, '이', '가')} 너무 길어요. {x['ctx']['max_length']}자 안으로 줄여 주세요{said}." + (" 19:00처럼 적으면 돼요." if key in ("eat_at", "now") else "")
        elif kind == "too_long":
            how = f"{josa(what, '이', '가')} 너무 많아요. {x['ctx']['max_length']}개까지 넣을 수 있어요."
        elif kind == "literal_error" and key in CHOICES:
            how = f"{josa(what, '은', '는')} {', '.join(f'{v}({k})' for k, v in CHOICES[key].items())} 가운데서 골라 주세요{said}."
        else:
            how = f"{josa(what, '을', '를')} 읽지 못했어요. 다시 알려 주세요{said}."
        if (step + " " + how).strip() not in rows:
            rows.append((step + " " + how).strip())
    return "\n".join(rows[:5])


class Server(MCPServer):
    async def call_tool(self, name, arguments, context=None):
        try:
            return await super().call_tool(name, arguments, context)
        except ToolError as e:
            if isinstance(e.__cause__, ValidationError):
                return CallToolResult(content=[TextContent(type="text", text=ask_again(e.__cause__))], isError=True)
            if str(e).startswith("Unknown tool"):
                names = ", ".join(t.name for t in await self.list_tools())
                return CallToolResult(content=[TextContent(type="text", text=f"「{name[:40]}」라는 도구는 없어요. 쓸 수 있는 도구: {names}")], isError=True)
            raise


mcp = Server(
    "dinner-at-seven", title="일곱 시에 한 상", version="0.2.0",
    instructions=(
        "집에서 여러 요리를 한 번에 내는 사람의 부엌 시간표예요. "
        "뭘 몇 시에 먹을지 들으면 table_timeline으로 시작 시각과 순서를 짜요. 「될까요?」처럼 되는지만 물으면 just_check를 켜요. "
        "요리하다 늦어지면 catch_up에 지금 시각과 어디까지 했는지를 넣어요. 단계는 「재우기」처럼 이름으로 넣어도 돼요. "
        "요리 하나가 궁금하면 dish_steps로 단계를 봐요. "
        "시간 계산은 여기서 끝내니까 답에 나온 시각을 그대로 전해 주세요. 아무것도 기억하지 않으니 부를 때마다 요리 목록을 다 넣어 주세요."
    ),
)


class CustomStep(BaseModel):
    do: Annotated[str, Field(max_length=60, description="할 일. 예: '당근 썰기'")]
    minutes: Annotated[int, Field(json_schema_extra={"minimum": 1, "maximum": 300}, description="몇 분 걸리는지")]
    uses: Annotated[list[Literal["hands", "burner", "oven", "rice_cooker", "wait"]], Field(description="뭘 쓰는지. 썰기는 ['hands'], 볶기는 ['hands','burner'], 뚜껑 덮고 끓이기는 ['burner'], 재우기·불리기는 ['wait']")] = ["hands"]
    after: Annotated[list[int] | None, Field(description="이 단계 전에 끝나야 하는 단계 번호. 비우면 바로 앞 단계, []면 아무 때나 시작해요")] = None
    right_after: Annotated[bool, Field(description="앞 단계 끝나자마자 바로 해야 하면 true. 데친 나물 헹구기, 달걀물 입혀 부치기 같은 거요")] = False


class CustomDish(BaseModel):
    name: Annotated[str, Field(max_length=30)]
    steps: Annotated[list[CustomStep], Field(json_schema_extra={"minItems": 1, "maxItems": 15})]
    serve: Annotated[Literal["right_away", "keep_warm", "cool_ok"], Field(description="다 된 뒤 어떻게 두는지. 전·구이처럼 식으면 맛없는 건 right_away, 국·찌개·찜은 keep_warm, 나물·무침·잡채처럼 식어도 괜찮은 건 cool_ok")] = "right_away"


Step = Annotated[str, Field(max_length=40)]


class Progress(BaseModel):
    dish: Annotated[str, Field(max_length=30, description="요리 이름. 예: '불고기'")]
    done: Annotated[list[Step], Field(max_length=15, description="끝낸 단계 이름. 예: '절이기'. 번호를 알면 '2'처럼 글자로 넣어도 돼요. 마지막으로 끝낸 단계 하나만 넣으면 그 앞은 다 끝난 걸로 봐요")] = []
    doing: Annotated[Step | None, Field(description="지금 하고 있는 단계 이름. 예: '재우기'. 번호면 '2'처럼 글자로")] = None
    minutes_in: Annotated[int | None, Field(description="그 단계를 시작한 지 몇 분 됐는지. '재운 지 5분'이면 5")] = None
    minutes_left: Annotated[int | None, Field(description="그 단계가 몇 분 남았는지. 알면 minutes_in 대신 넣어요")] = None


Names = Annotated[list[Annotated[str, Field(max_length=30)]], Field(json_schema_extra={"maxItems": 7}, description="상에 올릴 요리. 예: ['밥','된장찌개','불고기']")]
Custom = Annotated[list[CustomDish], Field(max_length=5, description="기준표에 없는 요리. 요리법을 단계와 분으로 나눠 넣어요")]
Eat = Annotated[str, Field(max_length=40, description="먹을 시각. 24시간제 '19:00'. 아침인지 저녁인지 모르면 먼저 물어봐요")]
Now = Annotated[str, Field(max_length=40, description="지금 시각. 24시간제 '18:20'")]
Burners = Annotated[int, Field(json_schema_extra={"minimum": 1, "maximum": 6}, description="쓸 수 있는 화구 수. 말이 없으면 2")]
Cooks = Annotated[int, Field(json_schema_extra={"minimum": 1, "maximum": 4}, description="같이 요리하는 사람 수")]
Oven = Annotated[bool, Field(description="오븐이 있으면 true")]


def hints(title: str) -> ToolAnnotations:
    return ToolAnnotations(title=title, readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)


def run(fn, *a, **kw) -> CallToolResult:
    try:
        data, text = fn(*a, **kw)
        return CallToolResult(content=[TextContent(type="text", text=text)], structuredContent=data)
    except PlanError as e:
        return CallToolResult(content=[TextContent(type="text", text=str(e))], isError=True)


def plain(items: list[BaseModel]) -> list[dict]:
    return [x.model_dump() for x in items]


@mcp.tool(title="한 상 시간표", annotations=hints("한 상 시간표"), structured_output=False, description=(
    "여러 요리를 먹을 시각에 맞춰 같이 끝내는 순서를 1분 단위로 짜요. "
    "몇 시에 불을 켜면 되는지, 언제 뭘 하는지, 요리마다 언제 다 되는지 알려 드려요. "
    "화구가 모자라거나 손이 두 군데로 가지 않게 맞춰요. 전·구이는 상에 올리기 직전에 끝나게 해요. "
    "데친 나물 헹구기처럼 바로 이어야 하는 일은 떼지 않아요. "
    "「일곱 시에 될까요?」처럼 시간 안에 되는지만 물으면 now를 넣고 just_check를 true로 해요. "
    "그러면 다 할 수 있는지, 모자라면 뭘 빼거나 사 오면 되는지 알려 드려요."
))
def table_timeline(dishes: Names, eat_at: Eat, now: Annotated[str | None, Field(max_length=40, description="지금 시각. 알면 넣어요. 시작할 시각이 벌써 지났으면 지금부터 짜요")] = None, just_check: Annotated[bool, Field(description="되는지만 볼 때 true. now가 꼭 있어야 해요")] = False, custom_dishes: Custom = [], burners: Burners = 2, cooks: Cooks = 1, oven: Oven = False) -> CallToolResult:
    if just_check:
        if not now:
            return CallToolResult(content=[TextContent(type="text", text="되는지 보려면 지금 시각이 있어야 해요. 지금 몇 시인지 알려 주세요.")], isError=True)
        return run(service.what_fits, dishes, eat_at, now, plain(custom_dishes), burners, cooks, oven)
    return run(service.plan_meal, dishes, eat_at, now, plain(custom_dishes), burners, cooks, oven)


@mcp.tool(title="늦었을 때 따라잡기", annotations=hints("늦었을 때 따라잡기"), structured_output=False, description=(
    "요리하다 늦어졌을 때 남은 일을 다시 짜요. "
    "지금 시각과 요리마다 어디까지 했는지를 넣어요. 단계는 「재우기」, 「절이기」처럼 이름으로 넣어도 되고 번호로 넣어도 돼요. "
    "「재운 지 5분」이면 doing에 '재우기', minutes_in에 5를 넣어요. 손대지 않은 요리는 progress에서 빼요. "
    "제시간에 되는지, 늦으면 몇 시에 먹을 수 있는지, 뭘 빼면 시간을 맞추는지 알려 드려요. 지금 바로 할 일이 맨 앞에 나와요."
))
def catch_up(dishes: Names, eat_at: Eat, now: Now, progress: Annotated[list[Progress], Field(max_length=7, description="요리마다 어디까지 했는지")], custom_dishes: Custom = [], burners: Burners = 2, cooks: Cooks = 1, oven: Oven = False) -> CallToolResult:
    return run(service.replan_meal, dishes, eat_at, now, plain(progress), plain(custom_dishes), burners, cooks, oven)


@mcp.tool(title="요리 단계 보기", annotations=hints("요리 단계 보기"), structured_output=False, description=(
    "기준표에 있는 집밥 20가지 가운데서 요리를 찾아요. "
    "손이 가는 시간과 재우기·불리기처럼 그냥 두는 시간을 나눠서 알려 드려요. 한 가지만 찾으면 단계 이름과 분도 보여 드려요. "
    "「불고기는 왜 오래 걸려요?」 같은 물음이나, catch_up에 넣을 단계 이름을 모를 때 써요. 비우면 전체 목록이 나와요."
))
def dish_steps(query: Annotated[str, Field(max_length=30, description="요리 이름 일부. 예: '찌개'")] = "") -> CallToolResult:
    return run(service.find_dishes, query)


@mcp.custom_route("/health", methods=["GET"])
async def health(_: Request) -> Response:
    return JSONResponse({"ok": True})


@mcp.custom_route("/", methods=["GET"])
@mcp.custom_route("/t", methods=["GET"])
async def page(_: Request) -> Response:
    return FileResponse(WEB / "index.html", headers=HEAD)


@mcp.custom_route("/web/{name}", methods=["GET"])
async def asset(req: Request) -> Response:
    name = req.path_params["name"]
    if not re.fullmatch(r"[\w-]+\.(js|css|woff2|svg|txt)", name) or not (WEB / name).is_file():
        return PlainTextResponse("없는 주소입니다.", 404)
    return FileResponse(WEB / name, headers=HEAD)


@mcp.custom_route("/api/dishes", methods=["GET"])
async def api_dishes(_: Request) -> Response:
    return JSONResponse(service.defaults())


class Ask(BaseModel):
    dishes: Names
    eat_at: Eat
    now: Now | None = None
    progress: Annotated[list[Progress], Field(max_length=7)] = []
    burners: Burners = 2
    cooks: Cooks = 1


@mcp.custom_route("/api/plan", methods=["POST"])
async def api_plan(req: Request) -> Response:
    try:
        a = Ask.model_validate_json(await req.body())
    except ValidationError as e:
        return JSONResponse({"error": ask_again(e)}, 422)
    try:
        if a.now and a.progress:
            data, _ = service.replan_meal(a.dishes, a.eat_at, a.now, plain(a.progress), None, a.burners, a.cooks)
        elif a.now:
            data, _ = service.what_fits(a.dishes, a.eat_at, a.now, None, a.burners, a.cooks)
        else:
            data, _ = service.plan_meal(a.dishes, a.eat_at, None, None, a.burners, a.cooks)
        return JSONResponse(data)
    except PlanError as e:
        return JSONResponse({"error": str(e)}, 400)


def main() -> None:
    host, port = os.environ.get("HOST", "127.0.0.1"), int(os.environ.get("PORT", "8000"))
    inner = mcp.streamable_http_app(json_response=True, stateless_http=True, max_request_body_size=200_000, host=host)
    web = os.environ.get("WEB") == "1"  # 빌더 안에서는 MCP만, 웹 화면은 WEB=1일 때만

    async def app(scope, receive, send):
        if scope["type"] == "http":
            path, method = scope["path"], scope["method"]
            if path == "/" and (not web or method != "GET"):
                scope = dict(scope, path="/mcp", raw_path=b"/mcp")
            elif not web and path not in ("/mcp", "/health"):
                await PlainTextResponse("없는 주소입니다.", 404)(scope, receive, send)
                return
        await inner(scope, receive, send)

    uvicorn.run(app, host=host, port=port, log_level="warning")


if __name__ == "__main__":
    main()
