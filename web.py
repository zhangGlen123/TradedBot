import socketio
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
import uvicorn
from starlette.middleware.cors import CORSMiddleware

# 创建FastAPI应用
fastapi_app = FastAPI(title="Hello World应用")
fastapi_app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# 设置模板目录,../是返回上一级目录的意思
# templates = Jinja2Templates(directory="../templates")
templates = Jinja2Templates(directory="templates")



@fastapi_app.get("/", response_class=HTMLResponse)
async def read_root(request: Request):
    """首页 - 显示Hello World"""
    return templates.TemplateResponse(
        "index.html",
        {"request": request, "message": "Hello World!"}
    )



# 创建 Socket.IO 服务器
sio = socketio.AsyncServer(async_mode='asgi', cors_allowed_origins='*')

# 合并 FastAPI 和 Socket.IO
app = socketio.ASGIApp(sio, other_asgi_app=fastapi_app)


if __name__ == "__main__":
    # uvicorn.run("web:app", host="127.0.0.1", port=8001, reload=False)
    uvicorn.run(app, host="127.0.0.1", port=8001, reload=False)