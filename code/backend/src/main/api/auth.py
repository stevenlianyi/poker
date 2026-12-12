"""账号路由：登录 / 注册 / 找回口令 / 改密 / 登出 / 当前用户 / 开关。

全部账号动作都转发 contentHub 账号服务（acis），本地**不做口令校验**：
  - 登录成功：同步 USER_BASIC + 签发本地 JWT（载荷只有 sub/role/iat/exp）；
  - 注册成功、找回口令成功：只同步档案，**不签发 JWT**（04 §2）；
  - 下游不可达：503 `ACCOUNT_SERVICE_UNAVAILABLE`，不产生半登录状态。

错误码与提示统一由 processor/accountService 抛出 AccountServiceError，
`main/app.py` 负责转成 `{"detail": ..., "code": ...}`（04 §1）。
"""

from fastapi import APIRouter, Depends

from common.securityCommon import create_access_token
from main.deps import CurrentUser, current_user
from processor import accountService
from schemas.auth import (
    AuthOptionsResponse,
    ChangePasswordRequest,
    LoginRequest,
    LoginResponse,
    MeResponse,
    OkResponse,
    RegisterRequest,
    RegisterResponse,
    ResetPasswordRequest,
    UserOut,
    VerifyCodeRequest,
    VerifyCodeResponse,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=LoginResponse, summary="登录")
def login(payload: LoginRequest) -> LoginResponse:
    result = accountService.login(payload.login_id, payload.passwd)
    token = create_access_token(result["login_id"], result["role"])
    # 好友群列表属于 S4：S3 的响应只有 token + user
    return LoginResponse(
        token=token,
        user=UserOut(**{key: result[key] for key in UserOut.model_fields}),
    )


@router.post("/logout", response_model=OkResponse, summary="登出")
def logout(user: CurrentUser = Depends(current_user)) -> OkResponse:
    # A5A0 尽力而为：账号服务不可达也必须返回 ok（本地 JWT 由前端丢弃）
    accountService.logout(user.login_id)
    return OkResponse(ok=True)


@router.get("/me", response_model=MeResponse, summary="当前用户")
def me(user: CurrentUser = Depends(current_user)) -> MeResponse:
    return MeResponse(user=UserOut(**user.public()))


@router.post("/password", response_model=OkResponse, summary="修改口令")
def change_password(
    payload: ChangePasswordRequest, user: CurrentUser = Depends(current_user)
) -> OkResponse:
    accountService.changePassword(user.login_id, payload.old_passwd, payload.new_passwd)
    return OkResponse(ok=True)


@router.post("/password/reset", response_model=OkResponse, summary="凭验证码重置口令")
def reset_password(payload: ResetPasswordRequest) -> OkResponse:
    accountService.resetPassword(payload.login_id, payload.verify_code, payload.new_passwd)
    return OkResponse(ok=True)


@router.post("/verify-code", response_model=VerifyCodeResponse, summary="发送验证码")
def verify_code(payload: VerifyCodeRequest) -> VerifyCodeResponse:
    result = accountService.sendVerifyCode(payload.login_id, payload.scene)
    return VerifyCodeResponse(**result)


@router.post("/register", response_model=RegisterResponse, summary="注册")
def register(payload: RegisterRequest) -> RegisterResponse:
    result = accountService.register(
        payload.login_id, payload.passwd, payload.verify_code, payload.nick_name
    )
    return RegisterResponse(**result)


@router.get("/options", response_model=AuthOptionsResponse, summary="注册与找回开关")
def options() -> AuthOptionsResponse:
    return AuthOptionsResponse(**accountService.options())
