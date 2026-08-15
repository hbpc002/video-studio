# Video Studio

基于 Aegra 平台的短视频自动生成 Web 应用。输入主题，自动生成剧本、配图、配音、背景音乐，合成完整视频。支持手动/自动双模式，镜头级编辑和重试。

## 功能

- **双模式生成**：全自动模式一键生成，手动模式逐镜头审核
- **镜头编辑**：审核时修改旁白/画面提示词、新增镜头、删除镜头、重做单镜头
- **模板系统**：横屏/竖屏/方屏预设，自定义模板
- **多语言配音**：14 种中文语音（edge-tts）
- **背景音乐**：随机选曲或指定曲目
- **多 Provider**：自定义 LLM/生图/TTS 服务商，API Key 加密存储
- **单用户免登录**：SQLite 存储，零外部依赖

## 快速开始

### 前提

- Docker & Docker Compose
- 运行中的 Aegra 服务（[部署指南](https://github.com/hbpc002/aegra-video-agent)）

### 部署

```bash
# 1. 复制环境变量
cp .env.example .env
# 编辑 .env，设置 SECRET_KEY 和 AEGRA_URL

# 2. 注册 video_studio 图到 Aegra
# 将 video_studio/ 目录拷贝到 Aegra 的 examples 目录下
cp -r video_studio /path/to/aegra/examples/video_studio
# 在 aegra.json 中添加：
# "video_studio": "./examples/video_studio/graph.py:graph"

# 3. 启动
docker compose up -d
```

访问 http://localhost:3000

## API 文档

启动后端后访问 http://localhost:8080/docs

## 项目结构

```
video-studio/
├── video_studio/          # LangGraph 图定义
│   ├── graph.py           # 核心图：12 节点，双模式，HITL
│   ├── context.py         # 可配置参数
│   └── prompts.py         # 提示词模板
├── backend/               # FastAPI 后端
│   └── app/
│       ├── api/           # 路由：tasks/templates/providers
│       ├── models/        # SQLAlchemy 模型
│       ├── schemas/       # Pydantic 序列化
│       ├── services/      # 业务逻辑 + Aegra 客户端
│       └── main.py        # 入口
├── frontend/              # React SPA
│   └── src/
│       ├── pages/         # 5 个页面
│       ├── api/           # API 客户端
│       └── types/         # TypeScript 类型
└── docker-compose.yml     # 一键部署
```

## 技术栈

- **生成引擎**: Aegra (LangGraph)
- **后端**: Python 3.11+ / FastAPI / SQLAlchemy / SQLite
- **前端**: React 18 / TypeScript / Vite / React Router
- **部署**: Docker Compose / Nginx

## 许可证

MIT