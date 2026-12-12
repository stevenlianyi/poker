"""S9 联调种子：4+1 个测试账号、一个好友群与成员、一个拱猪群模板。

只在本机联调时执行；数据落在隧道另一端的 poker_data 库。
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "code", "backend", "src"))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(os.path.dirname(__file__), "..", "code", "backend", "src", ".env"))

import pymysql  # noqa: E402

USERS = [
    ("13800000001", "老李"),
    ("13800000002", "小王"),
    ("13800000003", "阿明"),
    ("13800000004", "小陈"),
    ("13800000005", "观战者"),
]
GROUP_CODE = "pokertest"
GROUP_NAME = "周末牌局"


def connect():
    return pymysql.connect(
        host=os.getenv("POKER_DB_HOST"),
        port=int(os.getenv("POKER_DB_PORT")),
        user=os.getenv("POKER_DB_USER"),
        password=os.getenv("POKER_DB_PASSWORD"),
        database=os.getenv("POKER_DB_NAME"),
        charset="utf8mb4",
        autocommit=True,
    )


def main() -> None:
    conn = connect()
    cur = conn.cursor()
    for login_id, nick in USERS:
        cur.execute("select loginID from USER_BASIC where loginID=%s", (login_id,))
        if cur.fetchone():
            cur.execute("update USER_BASIC set nickName=%s, activeFlag='1', delFlag='0' where loginID=%s", (nick, login_id))
        else:
            cur.execute(
                "insert into USER_BASIC (loginID, nickName, roleName, activeFlag, delFlag, regYMDHMS) "
                "values (%s,%s,'customer','1','0','20261212120000')",
                (login_id, nick),
            )

    cur.execute("select recID from pk_group where groupCode=%s", (GROUP_CODE,))
    row = cur.fetchone()
    if row:
        group_id = int(row[0])
        cur.execute(
            "update pk_group set groupName=%s, ownerLoginID=%s, groupStatus='ENABLED', delFlag='0' where recID=%s",
            (GROUP_NAME, USERS[0][0], group_id),
        )
    else:
        cur.execute(
            "insert into pk_group (groupCode, groupName, ownerLoginID, defaultRuleFamilyCode, defaultSkinCode, "
            "groupStatus, sortOrder, delFlag, regYMDHMS) values (%s,%s,%s,'gongzhu','cc0-classic','ENABLED',10,'0','20261212120000')",
            (GROUP_CODE, GROUP_NAME, USERS[0][0]),
        )
        group_id = int(cur.lastrowid)

    for index, (login_id, _) in enumerate(USERS):
        role = "OWNER" if index == 0 else "MEMBER"
        key = f"{group_id}:{login_id}"
        cur.execute("select recID from pk_group_member where groupMemberKey=%s", (key,))
        if cur.fetchone():
            cur.execute(
                "update pk_group_member set memberRole=%s, memberStatus='ACTIVE', delFlag='0' where groupMemberKey=%s",
                (role, key),
            )
        else:
            cur.execute(
                "insert into pk_group_member (groupMemberKey, groupID, loginID, memberRole, memberStatus, "
                "joinedYMDHMS, delFlag, regYMDHMS) values (%s,%s,%s,%s,'ACTIVE','20261212120000','0','20261212120000')",
                (key, group_id, login_id, role),
            )
        cur.execute("select recID from pk_user_pref where loginID=%s", (login_id,))
        if not cur.fetchone():
            cur.execute(
                "insert into pk_user_pref (loginID, lastGroupID, skinCode, soundEnabledFlag, soundVolume, "
                "chatSoundFlag, cardSortMode, delFlag) values (%s,%s,'cc0-classic','1',60,'1','rank','0')",
                (login_id, group_id),
            )

    print(f"group_id={group_id} group_code={GROUP_CODE}")
    conn.close()


if __name__ == "__main__":
    main()
