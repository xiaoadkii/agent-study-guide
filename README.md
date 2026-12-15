# Agent Study Guide

这是一个学习 AI Agent 开发的练习项目。当前练习用 FastAPI 创建一个 HTTP 接口，观察 Python 函数的返回值如何变成浏览器收到的 JSON 响应。

## 在本地运行

先安装 [uv](https://docs.astral.sh/uv/getting-started/installation/)。如果已经安装，可以用 `uv --version` 确认终端能找到它。

拉取代码后，在包含 `pyproject.toml` 的项目根目录执行以下命令。示例使用 `8001` 端口，避开可能已被占用的默认端口 `8000`。

```powershell
uv sync --locked
uv run fastapi dev --port 8001
```

- `uv sync --locked` 按 `uv.lock` 安装依赖，首次运行时会创建 `.venv`。项目通过 `.python-version` 指定 Python 3.12，默认情况下 uv 会在需要时自动下载。
- `uv run` 会使用项目虚拟环境，无需手动激活。以后启动服务时，直接运行第二条命令即可。

### 验证接口

打开 [http://127.0.0.1:8001/](http://127.0.0.1:8001/)，应看到以下响应。

```json
{"message":"Hello World"}
```

也可以打开 [Swagger UI](http://127.0.0.1:8001/docs)，展开 **GET /**，依次点击 **Try it out** 和 **Execute**，查看状态码 `200` 和响应内容。

开发服务会在保存 Python 文件后自动重载。在运行服务的终端按 `Ctrl+C` 即可停止。

## 从入口读懂这次请求

1. [pyproject.toml](pyproject.toml) 中的 `entrypoint = "main:app"` 告诉 FastAPI CLI 加载 [main.py](main.py) 中的 `app` 对象。
2. `@app.get("/")` 把发往根路径的 GET 请求交给 `root()` 函数处理。
3. `root()` 返回 Python 字典，FastAPI 将它转换为 JSON 响应。

**动手试试**

把 `main.py` 里的 `Hello World` 改成自己的问候语，保存后刷新首页，观察 `message` 的值是否变化。

## 在多台电脑间同步依赖

| 场景 | 命令 |
| --- | --- |
| 拉取其他电脑提交的依赖变更 | `uv sync --locked` |
| 添加依赖 | `uv add <包名>` |
| 移除依赖 | `uv remove <包名>` |
| 查看依赖树 | `uv tree` |

修改依赖后，将 `pyproject.toml` 和 `uv.lock` 一起提交到 Git。每台电脑分别创建自己的 `.venv`，无需复制或提交这个目录。

## 常见问题

### 启动时报 `failed to spawn: 'fastapi'`

先确认终端位于项目根目录，再运行 `uv sync --locked`。如果仍找不到命令，用 `uv tree` 检查依赖树中是否包含 `fastapi-cli`。

本项目通过 `fastapi[standard]` 安装命令行工具。TOML 中的字段归属于上方最近的配置节。如果把 `dependencies` 写在 `[tool.fastapi]` 下，uv 就读不到项目依赖。检查 [pyproject.toml](pyproject.toml) 中这几个字段的位置。

```toml
# 仅展示相关字段
[project]
requires-python = ">=3.12"
dependencies = ["fastapi[standard]>=0.168.0"]

[tool.fastapi]
entrypoint = "main:app"
```

如果手动修正了依赖声明，运行 `uv sync` 更新锁文件并安装依赖，再重新启动服务。

### 启动时报端口被占用（WinError 10048）

给 `--port` 指定一个空闲端口，例如 `uv run fastapi dev --port 8002`。访问首页和文档时也要把网址中的端口改成 `8002`。
