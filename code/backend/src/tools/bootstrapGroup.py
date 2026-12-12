#! /usr/bin/env python3
#encoding: utf-8

#Filename: bootstrapGroup.py
#Author: Steven Lian's team
#E-mail:  steven.lian@gmail.com
#Date: 2026-12-12
#Description:   按 --owner / --name / --code 建首个好友群（幂等）。
#
#幂等口径（02 §3.2、S4 任务书）:
#  1. 给了 --code 且群已存在: 校验 pk_group.ownerLoginID 与 OWNER 成员行一致,
#     不一致视为数据损坏（返回 1），一致则直接返回 0，不重复建群;
#  2. 未给 --code: 若该 owner 已有同名群，直接复用，不新建;
#  3. 新建走 processor/groupService.createGroup（群 + OWNER 成员 + pref.lastGroupID + 审计，单事务）。
#
#用法(工作目录 = code/backend/src):
#   python tools/bootstrapGroup.py --owner 13800000000 --name 周末牌局
#   python tools/bootstrapGroup.py --owner 13800000000 --name 周末牌局 --code weekend
#   python tools/bootstrapGroup.py --owner 13800000000 --name 周末牌局 --env test_server

import argparse
import os
import sys

parentdir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, parentdir)


def parseArgs(argv=None):
    parser = argparse.ArgumentParser(description="好友扑克：创建首个好友群（幂等）")
    parser.add_argument("--owner", required=True, help="群主登录号（已存在的账号）")
    parser.add_argument("--name", required=True, help="好友群名称")
    parser.add_argument("--code", default="", help="群编码（小写字母/数字/下划线，2–32 位；缺省按名称生成）")
    parser.add_argument(
        "--env",
        default="local",
        choices=["local", "test_server", "server_01"],
        help="运行环境，默认 local（与 APP_ENV 联动）",
    )
    parser.add_argument("--test", action="store_true", help="指向测试库 poker_test（覆盖 .env 里的库名）")
    return parser.parse_args(argv)


def prepareEnv(args):
    """在导入 config/common 之前定环境：APP_ENV 与目标库名（与 initTables 同口径）。"""
    os.environ["POKER_APP_ENV"] = args.env
    if args.test or args.env == "test_server":
        os.environ["POKER_DB_NAME"] = "poker_test"
        os.environ["POKER_DB_READ_NAME"] = "poker_test"


def checkOwnerMember(groupRow, ownerLoginID):
    """校验 02 §3.2：ownerLoginID 与 groupID 内的 OWNER 成员行必须一一对应。

    出参: (是否一致, 说明)。缺 OWNER 行时返回 (False, "missing")，由调用方决定是否补写。
    """
    from common import mysqlCommon

    groupID = mysqlCommon.toIntSafe(groupRow.get("recID"))
    ownerLoginIDInRow = str(groupRow.get("ownerLoginID") or "")
    if ownerLoginIDInRow != ownerLoginID:
        return False, f"群主字段为 {ownerLoginIDInRow}，与 --owner {ownerLoginID} 不一致"

    ownerRows = [
        row
        for row in mysqlCommon.query_pk_group_member_list(groupID)
        if str(row.get("memberRole") or "") == "OWNER"
    ]
    if not ownerRows:
        return False, "missing"
    if len(ownerRows) > 1:
        return False, f"出现 {len(ownerRows)} 个 OWNER 成员行，owner 不唯一"
    if str(ownerRows[0].get("loginID") or "") != ownerLoginID:
        return False, f"OWNER 行登录号为 {ownerRows[0].get('loginID')}，与群主字段不一致"
    return True, "ok"


def repairOwnerMember(groupRow, ownerLoginID):
    """把群主的成员行修正为 OWNER（存在则改，不存在才插）。

    groupMemberKey="{groupID}_{loginID}" 有唯一约束，直接 insert 会撞键，
    因此必须先查（含已退出/软删行）再决定 insert 还是 update。
    """
    from common import miscCommon as misc
    from common import mysqlCommon

    groupID = mysqlCommon.toIntSafe(groupRow.get("recID"))
    now = misc.getTime()
    existing = mysqlCommon.query_pk_group_member_any(groupID, ownerLoginID)
    if existing:
        recID = mysqlCommon.toIntSafe(existing.get("recID"))
        rtn = mysqlCommon.update_pk_group_member(
            mysqlCommon.PK_GROUP_MEMBER_TABLE,
            recID,
            {
                "memberRole": "OWNER",
                "memberStatus": "ACTIVE",
                "delFlag": "0",
                "modifyID": "bootstrapGroup",
                "modifyYMDHMS": now,
            },
        )
        return rtn >= 0

    rtn = mysqlCommon.insert_pk_group_member(
        mysqlCommon.PK_GROUP_MEMBER_TABLE,
        {
            "groupMemberKey": f"{groupID}_{ownerLoginID}",
            "groupID": groupID,
            "loginID": ownerLoginID,
            "memberRole": "OWNER",
            "memberStatus": "ACTIVE",
            "joinedYMDHMS": now,
            "regID": "bootstrapGroup",
            "regYMDHMS": now,
            "delFlag": "0",
        },
    )
    return rtn > 0


def printGroup(groupRow):
    print(
        "[bootstrapGroup] group recID=%s code=%s name=%s owner=%s status=%s"
        % (
            groupRow.get("recID"),
            groupRow.get("groupCode"),
            groupRow.get("groupName"),
            groupRow.get("ownerLoginID"),
            groupRow.get("groupStatus"),
        )
    )


def main(argv=None):
    args = parseArgs(argv)
    prepareEnv(args)

    from common import mysqlCommon
    from config import mysqlSettings

    print(
        f"[bootstrapGroup] env: {mysqlSettings.ENV_NAME}, writeDB: {mysqlSettings.DB_WRITE_NAME}"
    )
    if mysqlSettings.dbW is None or mysqlCommon.mysqlDB is None:
        print("[bootstrapGroup] 未建立数据库连接(MYSQL_SKIP_CONNECT=1): 请先关闭该开关再执行")
        return 1
    if not mysqlSettings.pingServer():
        print("[bootstrapGroup] 连不上数据库，已中止（请检查 .env 的 POKER_DB_* 与实例状态）")
        return 1

    ownerLoginID = (args.owner or "").strip()
    groupName = (args.name or "").strip()
    groupCode = (args.code or "").strip().lower()
    if not ownerLoginID or not groupName:
        print("[bootstrapGroup] --owner 与 --name 不能为空")
        return 1

    if not mysqlCommon.queryUserBasic(ownerLoginID, mode="short"):
        print(
            f"[bootstrapGroup] 提示：USER_BASIC 中暂无 {ownerLoginID} 的档案，"
            "该账号首次登录后会自动补全（群与成员关系仍会正常写入）"
        )

    from processor import groupService

    # ---------- 1. 已存在：校验 + 必要修复 ----------
    existingRow = {}
    if groupCode:
        existingRow = mysqlCommon.query_pk_group_by_code(groupCode, includeDeleted=True)
    else:
        for row in groupService.listMyGroups(ownerLoginID):
            if str(row.get("group_name") or "") == groupName:
                existingRow = mysqlCommon.query_pk_group_by_code(str(row.get("group_code") or ""))
                break

    if existingRow:
        groupRow = mysqlCommon.query_pk_group_by_code(str(existingRow.get("groupCode") or ""))
        if not groupRow:
            print(
                "[bootstrapGroup] 群编码 %s 已被已删除的群占用，请换一个 --code"
                % existingRow.get("groupCode")
            )
            return 1
        ok, note = checkOwnerMember(groupRow, ownerLoginID)
        if not ok and note == "missing" and repairOwnerMember(groupRow, ownerLoginID):
            print("[bootstrapGroup] 已补写缺失的 OWNER 成员行")
            ok, note = checkOwnerMember(groupRow, ownerLoginID)
        if not ok:
            print(f"[bootstrapGroup] 群 {groupRow.get('groupCode')} 数据损坏：{note}")
            return 1
        print("[bootstrapGroup] 群已存在，跳过创建（幂等）")
        printGroup(groupRow)
        return 0

    # ---------- 2. 新建 ----------
    try:
        group = groupService.createGroup(ownerLoginID, groupName, groupCode)
    except Exception as error:  # noqa: BLE001 工具层统一打印业务错误
        code = getattr(error, "code", type(error).__name__)
        message = getattr(error, "message", str(error))
        print(f"[bootstrapGroup] 建群失败：{code} {message}")
        return 1

    # ---------- 3. 校验建群结果（验收口径：群 + OWNER 成员 + pref.lastGroupID） ----------
    groupRow = mysqlCommon.query_pk_group_by_code(str(group.get("group_code") or ""))
    ok, note = checkOwnerMember(groupRow, ownerLoginID)
    if not ok:
        print(f"[bootstrapGroup] 建群后校验失败：{note}")
        return 1

    prefRow = mysqlCommon.query_pk_user_pref(ownerLoginID)
    if mysqlCommon.toIntSafe(prefRow.get("lastGroupID")) != mysqlCommon.toIntSafe(
        groupRow.get("recID")
    ):
        print("[bootstrapGroup] 建群后校验失败：pk_user_pref.lastGroupID 未指向新群")
        return 1

    printGroup(groupRow)
    print(
        "[bootstrapGroup] ok: OWNER 成员行与 pk_user_pref.lastGroupID 已就绪，"
        "审计动作 GROUP_CREATE 已写入 pk_audit_log"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
