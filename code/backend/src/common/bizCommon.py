"""业务异常与错误码表（04 §10.1，冻结：只增不改）。

错误体固定 `{"detail": "中文提示", "code": "ERROR_CODE"}`（04 §1）。
业务层只抛 `BizError`，由 `main/app.py` 的异常处理器统一转 HTTP 响应。
"""

__all__ = ["BizError", "ERROR_CODE_TABLE", "httpStatusOf", "messageOf"]

# code -> (HTTP 状态, 中文提示)。提示文案与 04 §10.1 逐字一致
ERROR_CODE_TABLE: dict[str, tuple[int, str]] = {
    "UNAUTHORIZED": (401, "登录已失效，请重新登录"),
    "FORBIDDEN": (403, "没有权限执行该操作"),
    "NOT_FOUND": (404, "资源不存在"),
    "NOT_GROUP_MEMBER": (403, "你不是这个群的成员"),
    "GROUP_DISABLED": (403, "该好友群已停用"),
    "GROUP_NOT_FOUND": (404, "好友群不存在"),
    "GROUP_CODE_EXISTS": (409, "群编码已被占用"),
    "GROUP_CODE_INVALID": (400, "群编码只能用小写字母、数字与下划线，2–32 位"),
    "NOT_GROUP_ADMIN": (403, "只有群主或管理员可以操作"),
    "MEMBER_NOT_FOUND": (404, "该成员不存在"),
    "MEMBER_ALREADY_EXISTS": (409, "该账号已经是群成员"),
    "MEMBER_IS_OWNER": (400, "群主不能被移除或降级"),
    "ROOM_NOT_FOUND": (404, "房间不存在"),
    "ROOM_CLOSED": (409, "房间已经关闭"),
    "ROOM_PLAYING": (409, "牌局进行中，不能执行该操作"),
    "ROOM_FULL": (409, "牌桌已满"),
    "ROOM_SPECTATE_FULL": (409, "围观人数已满，无法进入"),
    "ROOM_LIMIT_REACHED": (429, "当前牌桌数量已达上限，请稍后再试"),
    "ROOM_GUEST_FORBIDDEN": (403, "该牌桌不接待客队"),
    "INVITE_CODE_FORMAT": (400, "邀请码必须是 6 位数字（首位不为 0）"),
    "ROOM_CODE_EXHAUSTED": (503, "邀请码生成失败，请重试"),
    "ROOM_NAME_REQUIRED": (400, "请填写房间名称"),
    "TEMPLATE_NOT_FOUND": (404, "规则模板不存在"),
    "TEMPLATE_PRESET_READONLY": (403, "预置模板只读，请复制后再改"),
    "TEMPLATE_FAMILY_MISMATCH": (400, "模板所属玩法族不可修改"),
    "TEMPLATE_NAME_REQUIRED": (400, "请填写模板名称"),
    "RULE_FAMILY_NOT_FOUND": (404, "玩法族不存在"),
    "RULE_FAMILY_NOT_READY": (409, "该玩法族尚未就绪"),
    "RULE_CAPABILITY_INVALID": (500, "玩法族能力声明不合法"),
    "RULE_PARAM_UNKNOWN": (400, "不支持的规则参数"),
    "RULE_PARAM_VALUE_INVALID": (400, "规则参数取值不合法"),
    "RULE_DECKS_INVALID": (400, "副数不在允许范围内"),
    "RULE_PLAYERS_INVALID": (400, "人数不在允许范围内"),
    "RULE_SWITCH_UNSUPPORTED": (400, "当前玩法族不支持该开关"),
    "RULE_TURN_TIMEOUT_INVALID": (400, "出牌限时必须在 10–120 秒之间"),
    "RULE_CONFIG_INVALID": (400, "规则配置不合法"),
    "RULE_ENGINE_NOT_READY": (409, "该玩法引擎尚未就绪"),
    "SKIN_NOT_FOUND": (404, "皮肤不存在"),
    "SKIN_ASSET_INCOMPLETE": (500, "皮肤资源不完整"),
    "PREF_VOLUME_INVALID": (400, "音量必须在 0–100 之间"),
    "PREF_SORT_MODE_INVALID": (400, "排序方式只支持 rank 或 suit"),
    "HISTORY_GAME_NOT_FOUND": (404, "场次不存在"),
    "HISTORY_FORBIDDEN": (403, "无权查看该群战绩"),
    "CHAT_EMPTY": (400, "消息不能为空"),
    "CHAT_TOO_LONG": (400, "消息最多 200 字"),
    "CHAT_TOO_FAST": (429, "发送太快，请稍后再试"),
    "ACCOUNT_SERVICE_UNAVAILABLE": (503, "账号服务暂时不可用，请稍后再试"),
    "ACCOUNT_AUTH_FAILED": (401, "账号或密码不正确"),
    "ACCOUNT_REGISTER_DISABLED": (403, "注册功能未开放"),
    "PASSWORD_RESET_DISABLED": (403, "自助找回密码已关闭"),
    "ACCOUNT_LOGIN_ID_INVALID": (400, "请输入正确的手机号"),
    "ACCOUNT_LOGIN_ID_EXISTS": (409, "这个账号已经注册过了"),
    "ACCOUNT_USER_NOT_FOUND": (404, "该账号不存在"),
    "PASSWORD_TOO_SHORT": (400, "密码长度不能少于 6 位"),
    "PASSWORD_REUSED": (400, "新密码不能和原密码一样"),
    "VERIFY_CODE_REQUIRED": (400, "请先获取验证码"),
    "VERIFY_CODE_INVALID": (400, "验证码不正确或已失效"),
    "VERIFY_CODE_ATTEMPTS_EXCEEDED": (429, "验证码错误次数过多，请重新获取"),
    "VERIFY_CODE_SEND_TOO_FAST": (429, "验证码发送过于频繁，请稍后再试"),
    "VERIFY_CODE_SEND_FAILED": (503, "验证码发送失败，请稍后再试"),
    "DB_UNAVAILABLE": (503, "数据库暂时不可用，请稍后再试"),
    "DB_WRITE_FAILED": (500, "数据保存失败，请重试"),
    "BAD_REQUEST": (400, "请求参数不合法"),
    "INTERNAL": (500, "服务异常，请稍后再试"),
}

_DEFAULT_STATUS = 500
_DEFAULT_MESSAGE = "服务异常，请稍后再试"


def httpStatusOf(code: str) -> int:
    return ERROR_CODE_TABLE.get(code, (_DEFAULT_STATUS, _DEFAULT_MESSAGE))[0]


def messageOf(code: str) -> str:
    return ERROR_CODE_TABLE.get(code, (_DEFAULT_STATUS, _DEFAULT_MESSAGE))[1]


class BizError(Exception):
    """业务异常：`code` 走 04 §10.1；`detail` 可覆盖提示文案（需含具体参数时用）。"""

    def __init__(self, code: str, detail: str = "", httpStatus: int | None = None):
        self.code = code
        self.message = (detail or "").strip() or messageOf(code)
        self.httpStatus = int(httpStatus or httpStatusOf(code))
        super().__init__(f"{code}: {self.message}")
