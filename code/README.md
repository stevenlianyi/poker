# code/ 目录约定

```
code/
├─ backend/
│  ├─ src/              后端代码，整体下沉一层
│  │  ├─ main/          入口：app.py、api/*.py、ws.py、deps.py
│  │  ├─ processor/     领域服务：业务规则、权限、群上下文、事务编排、审计
│  │  ├─ game/families/ 规则引擎：shuangkou/、gongzhu/、guandan/
│  │  ├─ realtime/      RoomActor、座位、计时器、快照生成、事件广播
│  │  ├─ common/        mysqlCommon、mysqlHandle、accountClient、securityCommon
│  │  ├─ config/        basicSettings.py、localSettings.py
│  │  ├─ schemas/       Pydantic 请求/响应模型
│  │  ├─ database/      表定义 *.txt + 生成器 + 产物
│  │  ├─ tools/         initTables、seedPresets、bootstrapGroup
│  │  └─ tests/
│  ├─ log/              日志（运行期，不进 git）
│  └─ data/             附属数据（运行期，不进 git）
├─ frontend/            Vue 3 + Vite + Tailwind；public/cards/、public/audio/
├─ deploy/              发版与回滚脚本
└─ ops/                 备份、清理、监控
```

调用方向：`main → processor → (game | mysqlCommon)`；`realtime → (game | mysqlCommon)`；`game` 不反向依赖任何上层，也禁止触库、读环境变量、写日志以外副作用。
