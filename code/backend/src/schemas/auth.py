"""账号相关的请求/响应模型（协议口径见 04 §2）。

字段一律 snake_case；口令字段只在请求体出现，**任何响应都不回显**。
S3 的登录/当前用户响应**不含好友群列表**（groups 在 S4 落地）。
"""

from typing import Literal

from pydantic import BaseModel

Role = Literal["admin", "member"]
Scene = Literal["register", "reset"]


class LoginRequest(BaseModel):
    login_id: str = ""
    passwd: str = ""


class UserOut(BaseModel):
    """04 §2 的 user 摘要（不含口令、不含好友群）。"""

    login_id: str
    nick_name: str
    avatar_id: str = ""
    role_name: str = ""
    role: Role = "member"
    active_flag: str = "1"


class LoginResponse(BaseModel):
    token: str
    user: UserOut


class MeResponse(BaseModel):
    user: UserOut


class ChangePasswordRequest(BaseModel):
    old_passwd: str = ""
    new_passwd: str = ""


class VerifyCodeRequest(BaseModel):
    login_id: str = ""
    scene: Scene = "register"


class RegisterRequest(BaseModel):
    login_id: str = ""
    passwd: str = ""
    verify_code: str = ""
    nick_name: str = ""


class ResetPasswordRequest(BaseModel):
    login_id: str = ""
    verify_code: str = ""
    new_passwd: str = ""


class RegisterResponse(BaseModel):
    ok: bool = True
    login_id: str


class OkResponse(BaseModel):
    ok: bool = True


class VerifyCodeResponse(BaseModel):
    ok: bool = True
    cooldown_seconds: int = 60
    expire_seconds: int = 600


class AuthOptionsResponse(BaseModel):
    register_enabled: bool
    password_reset_enabled: bool
    verify_code_cooldown_seconds: int = 60
