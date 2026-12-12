"""规则族插件包（03 §2、§5.1）：`registry.py` + 每族一个子包。

子包固定三个文件：`capability.py`（7 键能力声明）、`params.py`（参数 schema 与跨字段冲突）、
`presets.py`（预置模板）；`__init__.py` 把三者组装成一份 `FamilyPlugin`。

纪律（03 §5.2）：本目录只做静态声明与纯计算，禁止触库、读环境变量、调用随机/时钟。
"""
