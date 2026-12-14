#! /usr/bin/env python3
#encoding: utf-8

#Filename: mysqlCommon.py
#Author: Steven Lian's team
#E-mail:  steven.lian@gmail.com
#Description:   好友扑克全库读写唯一入口。手写区（本文件上半部）+ 生成区（下半部）。
#
#组成：
#  1) 手写区：公共件（通用增删改查、JSON 归一化、事务）+ USER_BASIC 手写函数（与 contentHub 同名同签名）；
#  2) 生成区（#===== auto-generated sections 标记包裹）：database/pk_*.txt 经
#     database/mysqlCodeGenerator.py 产出、再由 tools/mergeMysqlCommon.py 合并进来。
#
#红线（01 §7.3）：
#  R1 本模块是业务层访问数据库的唯一入口，业务代码禁止裸 SQL；
#  R2 表结构唯一来源 database/*.txt；改表流程 = 改 txt → tools/genTableCode.ps1 →
#     tools/mergeMysqlCommon.py → tools/initTables.py；
#  R3 生成段禁止手改（重跑即覆盖）；手写段禁止被覆盖。
#
#生成器已知坑（02 §2.2）：
#  坑2 生成版 query_* 的 LIMIT 拼装被注释掉 → 本文件不使用生成版 query，列表查询由手写 query_pk_* 提供；
#  坑3 insert_/update_ 对数值列强制 int()/float() 且异常置 0 → 可空数值列约定「0 = 未设置」。

_VERSION = "20261212"

import os
import re
import sys
import traceback

from contextlib import contextmanager

parentdir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, parentdir)

#common functions(log,time,string, json etc)
from common import miscCommon as misc
from common.loggingCommon import get_logger
from common.mysqlHandle import DBUnavailableError

#setting files
from config import mysqlSettings as mysqlSettings

_LOG = get_logger("poker.mysql")
_DEBUG = True

#分页默认值（01 §7.3 / 04 §1）：列表 20、上限 100；战绩与审计默认 30；聊天默认 50
_DEF_QUERY_LIMIT_NUM = 20
_DEF_QUERY_LIMIT_MAX = 100
_DEF_GAME_QUERY_LIMIT_NUM = 30
_DEF_CHAT_QUERY_LIMIT_NUM = 50

_CONST_YES = "1"
_CONST_NO = "0"

#写句柄：生成代码统一通过 mysqlDB.executeWrite/executeRead 访问数据库
mysqlDB = mysqlSettings.dbW
database_name = mysqlSettings.DATABASE_NAME

#查询条件运算符白名单（字段名另做正则校验，条件值一律走参数化占位符）
_DEF_QUERY_OPERATOR_LIST = ["=", "!=", ">", "<", ">=", "<=", "LIKE"]
_DEF_QUERY_FIELD_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")

#表名常量（业务层引用常量，禁止手写表名字面量）
USER_BASIC_TABLE = "USER_BASIC"
PK_GROUP_TABLE = "pk_group"
PK_GROUP_MEMBER_TABLE = "pk_group_member"
PK_USER_PREF_TABLE = "pk_user_pref"
PK_RULE_FAMILY_TABLE = "pk_rule_family"
PK_RULE_TEMPLATE_TABLE = "pk_rule_template"
PK_ROOM_TABLE = "pk_room"
PK_GAME_TABLE = "pk_game"
PK_GAME_PLAYER_TABLE = "pk_game_player"
PK_GAME_ROUND_TABLE = "pk_game_round"
PK_ROOM_MESSAGE_TABLE = "pk_room_message"
PK_AUDIT_LOG_TABLE = "pk_audit_log"
PK_SKIN_TABLE = "pk_skin"
PK_SKIN_ASSET_TABLE = "pk_skin_asset"
PK_SCHEMA_VERSION_TABLE = "pk_schema_version"

#建表/清理顺序（无外键，顺序只影响可读性）
TABLE_NAME_LIST = [
    PK_GROUP_TABLE,
    PK_GROUP_MEMBER_TABLE,
    PK_USER_PREF_TABLE,
    PK_RULE_FAMILY_TABLE,
    PK_RULE_TEMPLATE_TABLE,
    PK_ROOM_TABLE,
    PK_GAME_TABLE,
    PK_GAME_PLAYER_TABLE,
    PK_GAME_ROUND_TABLE,
    PK_ROOM_MESSAGE_TABLE,
    PK_AUDIT_LOG_TABLE,
    PK_SKIN_TABLE,
    PK_SKIN_ASSET_TABLE,
    PK_SCHEMA_VERSION_TABLE,
]
TABLE_NAME_SET = set(TABLE_NAME_LIST)


#common begin

def toIntSafe(value, default = 0):
    """数值安全转换：任意输入转 int，失败返回 default
       （与生成器「异常置 0」的口径一致，可空数值列统一约定 0 = 未设置）"""
    result = default
    try:
        result = int(value)
    except Exception:
        result = default
    return result


def clampLimit(limitNum, default = _DEF_QUERY_LIMIT_NUM, maxNum = _DEF_QUERY_LIMIT_MAX):
    """分页上限收敛：<=0 用默认值，超过 maxNum 截断，非数字回落到默认值。"""
    value = toIntSafe(limitNum, default)
    if value <= 0:
        value = default
    return min(value, maxNum)


#本工程所有 JSON 类型列的统一名单（源自 database/pk_*.txt 表定义，02 §5），写库时据此归一化
#新增 JSON 列时请在此追加，否则空串仍会被当成非法 JSON 报错（MySQL 错误 3140）
MYSQL_JSON_COLUMN_NAME_LIST = [
    "capabilityJson",   #pk_rule_family
    "configJson",       #pk_rule_template
    "ruleSnapshot",     #pk_room / pk_game
    "teamStateJson",    #pk_game
    "scoreDeltaJson",   #pk_game_round
    "detailJson",       #pk_game_round / pk_audit_log
    "eventsJson",       #pk_game_round
]
MYSQL_JSON_COLUMN_NAME_SET = set(MYSQL_JSON_COLUMN_NAME_LIST)


def normalizeJsonValue4DB(v):
    """JSON 列值写库前归一化（02 §5）：
       缺省/None/空串 -> None（落库为 SQL NULL，避免 '' 被 JSON 校验拒绝）
       dict/list     -> json.dumps 成 JSON 文本
       其它（已是合法 JSON 文本） -> 原样返回，由 MySQL 报错暴露问题"""
    if v is None:
        return None
    if isinstance(v, (dict, list)):
        try:
            return misc.jsonDumps(v)
        except Exception:
            return None
    if isinstance(v, str) and v.strip() == "":
        return None
    return v


def dataFormatConvert(dataList):
    """查询结果出参归一：数值转字符串（前端只认字符串），None 转空串，
       JSON 列文本转对象；解析失败按 misc.jsonLoads 的容错口径返回 {}。"""
    result = dataList
    for data in dataList:
        for k, v in list(data.items()):
            if isinstance(v, bool):
                data[k] = str(v)
            elif isinstance(v, int):
                data[k] = str(v)
            elif isinstance(v, float):
                data[k] = str(v)
            elif v is None:
                data[k] = ""
            if k in MYSQL_JSON_COLUMN_NAME_SET and data[k] != "":
                data[k] = misc.jsonLoads(data[k])
    return result


@contextmanager
def transaction():
    """写事务上下文：`with transaction() as tx:`，异常自动回滚。

    tx 即写句柄（mysqlDB），需要拿到底层连接可用 tx.dbW。
    事务内的 insert_*/update_* 不再各自提交，统一由本上下文 commit。
    """
    if mysqlDB is None:
        raise DBUnavailableError("MYSQL_SKIP_CONNECT=1，未建立数据库连接")
    mysqlDB.begin()
    try:
        yield mysqlDB
        mysqlDB.commit()
    except Exception:
        mysqlDB.rollback()
        raise


def chkTableExist(tableName):
    """表是否存在（建表脚本用于回报结果）"""
    result = False
    sqlStr = "SELECT table_name FROM information_schema.TABLES WHERE table_schema = %s and table_name = %s;"
    rtn = mysqlDB.executeRead(sqlStr, (database_name, tableName))
    if rtn > 0:
        result = True
    return result


def dropTableGeneral(tableName):
    """删除表（破坏性操作入口）
       ★★ 生成表/生产库禁止调用 ★★ 仅保留给测试库做建表演练；tools/initTables.py 不调用"""
    result = False
    try:
        sqlStr = "DROP TABLE %s;" % tableName
        mysqlDB.executeWrite(sqlStr)
        result = not chkTableExist(tableName)
    except Exception:
        result = False
    return result


def insertTableGeneral(tableName, dataSet, selfDefinedPrimaryKey = _CONST_NO):
    """通用插入：参数化拼装，JSON 列自动归一化，返回自增主键（失败返回 0）"""
    result = 0
    try:
        insertStr = "INSERT INTO %s (" % tableName
        fieldNameList = [insertStr]
        placeHolderList = []
        valuesList = []

        for k, v in dataSet.items():
            #JSON 列：空串为非法 JSON，归一为 NULL；dict/list 自动转 JSON 文本
            if k in MYSQL_JSON_COLUMN_NAME_SET:
                v = normalizeJsonValue4DB(v)
            fieldNameList.append(k)
            fieldNameList.append(",")
            valuesList.append(v)
            placeHolderList.append("%s")
            placeHolderList.append(",")

        fieldNameList = fieldNameList[0:-1]
        fieldNameList.append(")  VALUES (" )
        placeHolderList = placeHolderList[0:-1]
        fieldNameList.extend(placeHolderList)
        fieldNameList.append(")")
        sqlStr = "".join(fieldNameList)
        rtn = mysqlDB.executeWrite(sqlStr, tuple(valuesList))

        if rtn > 0:
            if selfDefinedPrimaryKey == _CONST_NO:
                result = mysqlDB.insertID()
            else:
                result = rtn

    except Exception as e:
        errMsg = "%s %s" % ("insertTableGeneral", str(e))
        if _DEBUG:
            _LOG.error(errMsg)

    return result


def updateTableGeneral(tableName, keySqlstr, keyValues, dataSet):
    """通用更新：keySqlstr 为 WHERE 条件片段（只含占位符），keyValues 为条件值列表"""
    result = 0
    try:
        tempStr = "UPDATE %s SET " % tableName
        fieldNameList = [tempStr]
        valuesList = []
        for k, v in dataSet.items():
            #JSON 列归一化，与 insertTableGeneral 保持一致
            if k in MYSQL_JSON_COLUMN_NAME_SET:
                v = normalizeJsonValue4DB(v)
            fieldNameList.append("%s = " % (k))
            fieldNameList.append("%s")
            fieldNameList.append(",")
            valuesList.append(v)

        fieldNameList = fieldNameList[0:-1]
        fieldNameList.append("  WHERE %s;" % (keySqlstr))
        valuesList.extend(keyValues)

        sqlStr = "".join(fieldNameList)
        result = mysqlDB.executeWrite(sqlStr, tuple(valuesList))

    except Exception as e:
        errMsg = "%s %s" % ("updateTableGeneral", str(e))
        if _DEBUG:
            _LOG.error(errMsg)

    return result


def queryTableGeneral(tableName, condList = None, likeOrList = None, keyword = "",
                      columns = "*", delFlag = "0", order = "create",
                      limitNum = _DEF_QUERY_LIMIT_NUM, beforeID = 0):
    """全部手写 query_* 的公共实现：
       - condList:   [[字段名, 运算符, 值], ...]，运算符取 _DEF_QUERY_OPERATOR_LIST 白名单
       - likeOrList: 关键词模糊匹配的字段清单，与 keyword 组成 (a LIKE %kw% OR b LIKE %kw%)
       - delFlag:    非空时叠加 (delFlag = 值 OR delFlag IS NULL)；传 "" 表示不过滤已删除
       - order:      modify -> modifyYMDHMS 降序；create -> recID 升序；其他 -> recID 降序
       - limitNum:   LIMIT 条数，<=0 回落默认值，最大 100，防止全表拉取
       - beforeID:   >0 时按 recID < beforeID 深翻页（避免 OFFSET）
    """
    result = []
    valuesList = []
    whereList = []
    sqlStr = "SELECT %s FROM %s " % (columns, tableName)

    try:
        for cond in (condList or []):
            try:
                fieldName = str(cond[0])
                operator = str(cond[1]).upper()
                fieldValue = cond[2]
            except Exception:
                continue
            if operator not in _DEF_QUERY_OPERATOR_LIST:
                continue
            if not _DEF_QUERY_FIELD_PATTERN.match(fieldName):
                continue
            if fieldValue in (None, ""):
                continue
            whereList.append(" %s %s %%s" % (fieldName, operator))
            valuesList.append(fieldValue)

        if keyword and likeOrList:
            orList = []
            for fieldName in likeOrList:
                if not _DEF_QUERY_FIELD_PATTERN.match(str(fieldName)):
                    continue
                orList.append(" %s LIKE %%s" % fieldName)
                valuesList.append("%" + str(keyword) + "%")
            if orList:
                whereList.append(" (" + " OR ".join(orList) + ")")

        if delFlag != "":
            whereList.append(" (delFlag = %s OR delFlag IS NULL)")
            valuesList.append(delFlag)

        beforeID = toIntSafe(beforeID, 0)
        if beforeID > 0:
            whereList.append(" recID < %s")
            valuesList.append(beforeID)

        if whereList:
            sqlStr += " WHERE " + " AND ".join(whereList)

        if order == "modify":
            sqlStr += " ORDER BY modifyYMDHMS DESC"
        elif order == "create":
            sqlStr += " ORDER BY recID ASC"
        else:
            sqlStr += " ORDER BY recID DESC"

        sqlStr += " LIMIT %s"
        valuesList.append(clampLimit(limitNum))

        rtn = mysqlDB.executeRead(sqlStr, tuple(valuesList))
        if rtn > 0:
            result = list(dataFormatConvert(mysqlDB.fetchAll()))

    except DBUnavailableError:
        raise
    except Exception as e:
        errMsg = "%s,%s" % (e, traceback.format_exc().strip(""))
        if _DEBUG:
            _LOG.error(f"{tableName},{errMsg}")

    return result


def getShortColumns(mode, tableName):
    """mode 语义：short -> 列表接口关键列；其余 -> 全列（01 §7.3 禁 SELECT *）。"""
    if mode == "short":
        return PK_QUERY_SHORT_COLUMNS.get(tableName, "*")
    return "*"


PK_QUERY_SHORT_COLUMNS = {
    PK_GROUP_TABLE: "recID,groupCode,groupName,ownerLoginID,defaultRuleFamilyCode,defaultSkinCode,groupStatus,sortOrder",
    PK_GROUP_MEMBER_TABLE: "recID,groupID,loginID,memberRole,memberStatus,joinedYMDHMS",
    PK_USER_PREF_TABLE: "recID,loginID,lastGroupID,skinCode,soundEnabledFlag,soundVolume,chatSoundFlag,cardSortMode",
    PK_RULE_FAMILY_TABLE: "recID,ruleFamilyCode,ruleFamilyName,engineCode,deckSetCode,ruleFamilyStatus,sortOrder",
    PK_RULE_TEMPLATE_TABLE: "recID,templateCode,groupID,ruleFamilyCode,templateName,presetFlag,activeFlag,sortOrder",
    PK_ROOM_TABLE: "recID,roomCode,groupID,roomName,hostLoginID,ruleFamilyCode,roomStatus,createdYMDHMS",
    PK_GAME_TABLE: "recID,groupID,roomID,ruleFamilyCode,gameStatus,startedYMDHMS,endedYMDHMS",
    PK_GAME_PLAYER_TABLE: "recID,gameID,groupID,seatNo,loginID,displayName,teamNo,guestFlag,totalScore,finalRank",
    PK_GAME_ROUND_TABLE: "recID,gameID,roundNo,dealerSeat,levelNo,trumpSuit,winnerTeamNo,winnerSeat,finishedYMDHMS",
    PK_ROOM_MESSAGE_TABLE: "recID,roomID,groupID,loginID,messageKind,content,createdYMDHMS",
    PK_AUDIT_LOG_TABLE: "recID,groupID,operatorLoginID,actionCode,targetType,targetID,createdYMDHMS",
    PK_SKIN_TABLE: "recID,skinCode,skinName,groupID,previewFileID,cardAspect,defaultFlag,skinStatus,sortOrder",
    PK_SKIN_ASSET_TABLE: "recID,skinID,groupID,cardKey,fileID,thumbFileID,width,height,fileSize",
    PK_SCHEMA_VERSION_TABLE: "recID,versionCode,description,appliedYMDHMS",
}


#common end


#user family begin(USER_BASIC: 用户账号主表, 主键 loginID)

#genOrList: 生成 "( key = %s OR key = %s ... )" 条件串(移植自 museum common/mysqlCommon.py L265-277,
#USER_BASIC 的 queryUserBasic 依赖它; 与 contentHub 内 queryTableGeneral 的 likeOrList 实现互不影响)
def genOrList(IDList, keyName = ""):
    aList = []
    count = 0
    aList.append("( ")
    for ID in IDList:
        if count == 0:
            aList.append(f" {keyName} = %s ")
        else:
            aList.append(f" OR {keyName} = %s ")
        count += 1
    aList.append(") ")
    result = "".join(aList)
    return result


def createUserBasic():
    #列定义与 database/userBasic.txt 逐列一致（44 列，主键 loginID）；手写段不套 recID 规范
    tableName = "USER_BASIC"
    aList  = ["CREATE TABLE IF NOT EXISTS %s("
             "loginID VARCHAR(32) PRIMARY KEY COMMENT '用户登录号',"
             "passwd VARCHAR(80) COMMENT '用户密码 账号服务回包镜像 不参与本地校验',"
             "openID VARCHAR(40) COMMENT '微信openID',"
             "roleName VARCHAR(16) COMMENT '角色名称 账号服务角色',"
             "nickName VARCHAR(40) COMMENT '昵称',"
             "realName VARCHAR(40) COMMENT '用户真实姓名',"
             "gender CHAR(1) COMMENT '性别',"
             "avatarID VARCHAR(200) COMMENT '头像ID',"
             "mobilePhoneNo VARCHAR(32) COMMENT '手机号',"
             "masterID VARCHAR(32) COMMENT '用户主号',"
             "province VARCHAR(32) COMMENT '省',"
             "city VARCHAR(32) COMMENT '市',"
             "area VARCHAR(32) COMMENT '区县',"
             "address VARCHAR(200) COMMENT '地址',"
             "email VARCHAR(100) COMMENT '用户邮箱',"
             "PID VARCHAR(20) COMMENT '用户身份证号',"
             "photoIDFront VARCHAR(128) COMMENT '身份证头像侧',"
             "photoIDBack VARCHAR(128) COMMENT '身份证背面',"
             "photoID VARCHAR(128) COMMENT '用户照片',"
             "delFlag CHAR(1) COMMENT '删除标记',"
             "activeFlag CHAR(1) COMMENT '活动标记',"
             "regPosition VARCHAR(80) COMMENT '注册位置',"
             "regID VARCHAR(32) COMMENT '注册ID',"
             "regYMDHMS VARCHAR(16) COMMENT '注册年月日',"
             "updateYMDHMS VARCHAR(16) COMMENT '数据更新日期',"
             "lastOpenID VARCHAR(40) COMMENT '最后一次登录openID',"
             "lastLoginYMDHMS VARCHAR(16) COMMENT '最后一次登录年月日',"
             "modifyID VARCHAR(32) COMMENT '修改用户ID',"
             "modifyYMDHMS VARCHAR(16) COMMENT '修改年月日',"
             "passwdYMDHMS VARCHAR(16) COMMENT '密码修改年月日',"
             "extSessionID VARCHAR(48) COMMENT '扩展用户sessionID',"
             "extStartYMDHMS VARCHAR(16) COMMENT '扩展开始年月日',"
             "extLeaveYMDHMS VARCHAR(16) COMMENT '扩展停止年月日',"
             "extJobPosition VARCHAR(100) COMMENT '扩展职位',"
             "extDepartment VARCHAR(100) COMMENT '扩展部门',"
             "extOrgName VARCHAR(300) COMMENT '扩展组织名称',"
             "extOrgID INT COMMENT '扩展组织ID',"
             "extInService VARCHAR(1) COMMENT '扩展是否在职',"
             "extJobLabel VARCHAR(16) COMMENT '扩展职位身份标签',"
             "extJobDetail VARCHAR(64) COMMENT '扩展职位细节',"
             "extBrief VARCHAR(1000) COMMENT '扩展人员简介',"
             "extManualTagList VARCHAR(500) COMMENT '扩展标签列表',"
             "extManagementAreaList VARCHAR(500) COMMENT '扩展管理区域',"
             "extMemo VARCHAR(100) COMMENT '扩展备注'"
             ")  ENGINE=INNODB DEFAULT CHARSET utf8mb4 COLLATE utf8mb4_unicode_ci;",
    ]
    tempStr = "".join(aList)
    sqlStr = tempStr % (tableName)
    rtn = mysqlDB.executeWrite(sqlStr)
    result = chkTableExist(tableName)
    return result


def dropUserBasic():
    tableName = "USER_BASIC"
    result = dropTableGeneral(tableName)
    return result


#以后这个是标准写法,利用fetchMany来处理数据
#SELECT * FROM USER_BASIC WHERE loginID = "13910710766";
def queryUserBasic(loginID = "" , name = "", mobile = "", manualTag = "",jobLabel="",
                   searchOption = {},  roleName = "", roleNameList = [],  keyword="",
                   mode = "normal", beginYMD = "",endYMD = "", 
                   order="create", limitNum = _DEF_QUERY_LIMIT_MAX):
    result = []
    tableName = "USER_BASIC"

    if mode =="short":
        columns = "loginID,nickName,realName,roleName, gender,avatarID"
    elif mode =="normal":
        columns = "loginID,nickName,realName,roleName,gender,avatarID,openID,masterID,mobilePhoneNo,province,city,area, address, email, regYMDHMS, updateYMDHMS"
    else:
        columns = "*"
    valuesList = [] 
    sqlStr =   "SELECT %s FROM %s " % (columns, tableName )

    try:
        if loginID:
            sqlStr += " WHERE loginID = %s"
            valuesList = [loginID]
        else:
            valuesList = []
            #以下 searchOption,roleName,roleNameList是并列关系,只能选一个
            if searchOption:
                if valuesList:
                    whereStr = " AND "
                else:
                    whereStr = " WHERE "
                logic = searchOption.get("logic", "AND")
                optionList = searchOption.get("optionList", [])
                count = 0
                for optionSet in optionList:
                    if count > 0:
                        whereStr += " " + logic + " "
                    if "realName" in optionSet:
                        whereStr += " realName = %s" 
                        valuesList.append(optionSet["realName"])
                    if "nickName" in optionSet:
                        whereStr += " nickName = %s" 
                        valuesList.append(optionSet["nickName"])
                    if "loginID" in optionSet:
                        whereStr += " loginID = %s" 
                        valuesList.append(optionSet["loginID"])
                    if "roleName" in optionSet:
                        whereStr += " roleName = %s" 
                        valuesList.append(optionSet["roleName"])
                    if "province" in optionSet:
                        whereStr += " province = %s" 
                        valuesList.append(optionSet["province"])
                    count += 1
                sqlStr += whereStr 
                
            elif jobLabel:
                if valuesList:
                    whereStr = " AND extJobLabel = %s "
                else:
                    whereStr = " WHERE extJobLabel = %s "
                valuesList.append(jobLabel)
                sqlStr += whereStr 

            elif roleName:
                if valuesList:
                    whereStr = " AND roleName = %s "
                else:
                    whereStr = " WHERE roleName = %s "
                valuesList.append(roleName)
                sqlStr += whereStr 

            elif roleNameList:
                if valuesList:
                    whereStr = " AND " + genOrList(roleNameList, "roleName")
                else:
                    whereStr = " WHERE " + genOrList(roleNameList, "roleName")
                valuesList += roleNameList
                sqlStr += whereStr 
            
            if keyword:
                if valuesList:
                    sqlStr =  sqlStr + " AND (locate(%s,realName) OR locate(%s,nickName) OR locate(%s,extJobPosition) OR locate(%s,extJobDetail) OR locate(%s,extOrgName) OR locate(%s,loginID) )" 
                else:
                    sqlStr =  sqlStr + " WHERE (locate(%s,realName) OR locate(%s,nickName) OR locate(%s,extJobPosition) OR locate(%s,extJobDetail) OR locate(%s,extOrgName) OR locate(%s,loginID) )" 
                valuesList.append(keyword)
                valuesList.append(keyword)
                valuesList.append(keyword)
                valuesList.append(keyword)
                valuesList.append(keyword)
                valuesList.append(keyword)

            # beginYMD 和 endYMD可以和上面混用
            if beginYMD  and endYMD :
                beginYMDHMS = beginYMD + "000000"
                endYMDHMS = endYMD + "240000"
                if valuesList:
                    whereStr = " AND regYMDHMS >= %s and regYMDHMS <= %s "
                else:
                    whereStr = " WHERE regYMDHMS >= %s and regYMDHMS <= %s "
                sqlStr = sqlStr + " WHERE regYMDHMS >= %s and regYMDHMS <= %s " 
                valuesList += [beginYMDHMS, endYMDHMS] 
                                
        if order == "create":
            sqlStr += " ORDER BY regYMDHMS DESC"
        
        #其他过滤数据的在这里
        if name or mobile or manualTag:
            #分批次获取数据并挑选数据
            rtn = mysqlDB.executeRead(sqlStr, tuple(valuesList))
            if rtn:
                batchNum = 1000
                total = 0
                while True:
                    dataList = mysqlDB.fetchMany(batchNum)
                    dataList = dataFormatConvert(dataList)
                
                    for data in dataList:
                        matchFlag = False

                        if mobile:
                            keyword = mobile
                            keyList = ["mobilePhoneNo","loginID"]
                            for key in keyList:
                                currVal = data.get(key)
                                if currVal:
                                    if currVal.find(keyword) >= 0:
                                        matchFlag = True
                                        break
                        if name:
                            keyword = name
                            keyList = ["roleName","nickName","realName"]
                            for key in keyList:
                                currVal = data.get(key)
                                if currVal:
                                    if currVal.find(keyword) >= 0:
                                        matchFlag = True
                                        break

                        if matchFlag:
                            result.append(data)

                    #final
                    #如果取不到更多数据就退出
                    currDataLen = len(dataList)
                    if currDataLen < batchNum:
                        break
                    
                    #如果取到的数据满足要求也退出,limitNUm = 0 是提取全部满足条件数据
                    if limitNum > 0:
                        total = len(result)
                        if total >= limitNum:
                            result = result[0:limitNum]
                            break
        else:
            if limitNum > 0:
                sqlStr += " LIMIT {0}".format(limitNum)

            rtn = mysqlDB.executeRead(sqlStr, tuple(valuesList))
            if rtn > 0:
                dataList = mysqlDB.fetchAll()
                dataList = dataFormatConvert(dataList)

                result = dataList

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
#        if _DEBUG:
#            _LOG.error(f"{errMsg}")

    return result

    
#SELECT * FROM USER_BASIC WHERE loginID = "13910710766";
def deleteUserBasic(loginID):
    result = 0
    tableName = "USER_BASIC"
    try:
    
        sqlStr = "DELETE FROM %s WHERE loginID = %%s;" % (tableName)
        rtn = mysqlDB.executeWrite(sqlStr, (loginID,))
        result = rtn

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
#        if _DEBUG:
#            _LOG.error(f"{errMsg}")

    return result
    
    
def insertUserBasic(loginID, dataSet):
    result = 0
    tableName = "USER_BASIC"
    try:
        saveSet = {}
        saveSet["loginID"]  = loginID

        saveSet["passwd"] = dataSet.get("passwd", "") 

        saveSet["openID"] = dataSet.get("openID", "") 

        saveSet["roleName"] = dataSet.get("roleName", "") 

        saveSet["nickName"] = dataSet.get("nickName", "") 

        saveSet["realName"] = dataSet.get("realName", "") 

        saveSet["gender"] = dataSet.get("gender", "") 

        saveSet["avatarID"] = dataSet.get("avatarID", "") 

        saveSet["mobilePhoneNo"] = dataSet.get("mobilePhoneNo", "") 

        saveSet["masterID"] = dataSet.get("masterID", "") 

        saveSet["province"] = dataSet.get("province", "") 

        saveSet["city"] = dataSet.get("city", "") 

        saveSet["area"] = dataSet.get("area", "") 

        saveSet["address"] = dataSet.get("address", "") 

        saveSet["email"] = dataSet.get("email", "") 

        saveSet["PID"] = dataSet.get("PID", "") 

        saveSet["photoIDFront"] = dataSet.get("photoIDFront", "") 

        saveSet["photoIDBack"] = dataSet.get("photoIDBack", "") 

        saveSet["photoID"] = dataSet.get("photoID", "") 

        saveSet["delFlag"] = dataSet.get("delFlag", "0") 

        saveSet["activeFlag"] = dataSet.get("activeFlag", _CONST_YES) 

        regPosition = dataSet.get("regPosition", {})
        if (regPosition != {}):
            #双引号的特殊处理
            saveSet["regPosition"]  = misc.jsonDumps(regPosition).replace("\"", "'")
        else:
            saveSet["regPosition"] = misc.jsonDumps({})

        saveSet["regID"] = dataSet.get("regID", "") 

        saveSet["regYMDHMS"] = dataSet.get("regYMDHMS", "") 

        saveSet["updateYMDHMS"] = dataSet.get("updateYMDHMS", "") 

        saveSet["lastOpenID"] = dataSet.get("lastOpenID", "") 

        saveSet["lastLoginYMDHMS"] = dataSet.get("lastLoginYMDHMS", "") 

        saveSet["passwdYMDHMS"] = dataSet.get("passwdYMDHMS", "") 

        # extend items begin, per project
        saveSet["extSessionID"] = dataSet.get("extSessionID", "") 

        saveSet["extStartYMDHMS"] = dataSet.get("extStartYMDHMS", "") 

        saveSet["extStartYMDHMS"] = dataSet.get("extStartYMDHMS", "") 

        saveSet["extLeaveYMDHMS"] = dataSet.get("extLeaveYMDHMS", "") 

        saveSet["extJobPosition"] = dataSet.get("extJobPosition", "") 

        saveSet["extDepartment"] = dataSet.get("extDepartment", "") 

        saveSet["extOrgName"] = dataSet.get("extOrgName", "") 

        try:
            extOrgID = int(dataSet.get("extOrgID")) 
        except:
            extOrgID = 0 
        saveSet["extOrgID"] = extOrgID

        saveSet["extInService"] = dataSet.get("extInService", "") 

        saveSet["extJobLabel"] = dataSet.get("extJobLabel", "") 

        saveSet["extJobDetail"] = dataSet.get("extJobDetail", "") 

        saveSet["extBrief"] = dataSet.get("extBrief", "") 

        saveSet["extManualTagList"] = dataSet.get("extManualTagList", "") 

        saveSet["extManagementAreaList"] = dataSet.get("extManagementAreaList", "") 

        saveSet["extMemo"] = dataSet.get("extMemo", "") 
        # extend items end, per project

        result = insertTableGeneral(tableName, saveSet, selfDefinedPrimaryKey = _CONST_YES)

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
#        if _DEBUG:
#            _LOG.error(f"{errMsg}")

    return result
    
    
def updateUserBasic(loginID, dataSet):
    result = 0
    tableName = "USER_BASIC"
    try:
        saveSet = {}
        
        passwd = dataSet.get("passwd")
        if passwd != "" and passwd:
            saveSet["passwd"] = passwd
            
        openID = dataSet.get("openID", "")
        if openID != "":
            saveSet["openID"] = openID

        roleName = dataSet.get("roleName", "")
        if roleName != "":
            saveSet["roleName"] = roleName

        nickName = dataSet.get("nickName", "")
        if nickName != "":
            saveSet["nickName"] = nickName

        realName = dataSet.get("realName", "")
        if realName != "":
            saveSet["realName"] = realName

        gender = dataSet.get("gender", "")
        if gender != "":
            saveSet["gender"] = gender

        avatarID = dataSet.get("avatarID", "")
        if avatarID != "":
            saveSet["avatarID"] = avatarID

        mobilePhoneNo = dataSet.get("mobilePhoneNo", "")
        if mobilePhoneNo != "":
            saveSet["mobilePhoneNo"] = mobilePhoneNo

        province = dataSet.get("province", "")
        if province != "":
            saveSet["province"] = province
            
        masterID = dataSet.get("masterID", "")
        if masterID != "":
            saveSet["masterID"] = masterID
            
        city = dataSet.get("city", "")
        if city != "":
            saveSet["city"] = city
            
        area = dataSet.get("area", "")
        if area != "":
            saveSet["area"] = area
            
        address = dataSet.get("address", "")
        if address != "":
            saveSet["address"] = address
            
        email = dataSet.get("email", "")
        if email != "":
            saveSet["email"] = email
            
        PID = dataSet.get("PID", "")
        if PID != "":
            saveSet["PID"] = PID
            
        photoIDFront = dataSet.get("photoIDFront", "")
        if photoIDFront != "":
            saveSet["photoIDFront"] = photoIDFront
            
        photoIDBack = dataSet.get("photoIDBack", "")
        if photoIDBack != "":
            saveSet["photoIDBack"] = photoIDBack
            
        photoIDBack = dataSet.get("photoIDBack", "")
        if photoIDBack != "":
            saveSet["photoIDBack"] = photoIDBack
            
        photoID = dataSet.get("photoID", "")
        if photoID != "":
            saveSet["photoID"] = photoID

        delFlag = dataSet.get("delFlag") 
        if delFlag:
            if delFlag != "1":
                delFlag = "0"
            saveSet["delFlag"] = delFlag

        activeFlag = dataSet.get("activeFlag")
        if activeFlag:
            saveSet["activeFlag"] = activeFlag

        regPosition = dataSet.get("regPosition", {})
        if (regPosition != {}):
            #双引号的特殊处理
            saveSet["regPosition"] = misc.jsonDumps(regPosition).replace("\"", "'")

        updateYMDHMS = dataSet.get("updateYMDHMS", "")
        if updateYMDHMS != "":
            saveSet["updateYMDHMS"] = updateYMDHMS
        lastOpenID = dataSet.get("lastOpenID", "")

        if lastOpenID != "":
            saveSet["lastOpenID"] = lastOpenID

        lastLoginYMDHMS = dataSet.get("lastLoginYMDHMS", "")
        if lastLoginYMDHMS != "":
            saveSet["lastLoginYMDHMS"] = lastLoginYMDHMS

        modifyID = dataSet.get("modifyID")
        if modifyID != "":
            saveSet["modifyID"] = modifyID

        modifyYMDHMS = dataSet.get("modifyYMDHMS", "")
        if modifyYMDHMS != "":
            saveSet["modifyYMDHMS"] = modifyYMDHMS

        passwdYMDHMS = dataSet.get("passwdYMDHMS", "")
        if passwdYMDHMS != "":
            saveSet["passwdYMDHMS"] = passwdYMDHMS
    
        # extend items begin, per project

        extSessionID = dataSet.get("extSessionID", "")
        if extSessionID != "":
            saveSet["extSessionID"] = extSessionID

        extStartYMDHMS = dataSet.get("extStartYMDHMS") 
        if extStartYMDHMS:
            saveSet["extStartYMDHMS"] = extStartYMDHMS

        extLeaveYMDHMS = dataSet.get("extLeaveYMDHMS") 
        if extLeaveYMDHMS:
            saveSet["extLeaveYMDHMS"] = extLeaveYMDHMS

        extJobPosition = dataSet.get("extJobPosition") 
        if extJobPosition:
            saveSet["extJobPosition"] = extJobPosition

        extDepartment = dataSet.get("extDepartment") 
        if extDepartment:
            saveSet["extDepartment"] = extDepartment

        extOrgName = dataSet.get("extOrgName") 
        if extOrgName:
            saveSet["extOrgName"] = extOrgName

        extOrgID = dataSet.get("extOrgID") 
        if extOrgID:
            try:
                extOrgID = int(dataSet.get("extOrgID")) 
                saveSet["extOrgID"] = extOrgID
            except:
                pass

        extInService = dataSet.get("extInService") 
        if extInService:
            saveSet["extInService"] = extInService

        extJobLabel = dataSet.get("extJobLabel") 
        if extJobLabel:
            saveSet["extJobLabel"] = extJobLabel

        extJobDetail = dataSet.get("extJobDetail") 
        if extJobDetail:
            saveSet["extJobDetail"] = extJobDetail

        extBrief = dataSet.get("extBrief") 
        if extBrief:
            saveSet["extBrief"] = extBrief

        extManualTagList = dataSet.get("extManualTagList") 
        if extManualTagList:
            saveSet["extManualTagList"] = extManualTagList

        extManagementAreaList = dataSet.get("extManagementAreaList") 
        if extManagementAreaList:
            saveSet["extManagementAreaList"] = extManagementAreaList

        extMemo = dataSet.get("extMemo") 
        if extMemo:
            saveSet["extMemo"] = extMemo

        # extend items end, per project

        keySqlstr = "loginID = %s" 
        keyValues = [loginID]
        
        result = updateTableGeneral(tableName, keySqlstr,  keyValues, saveSet)
        
    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
#        if _DEBUG:
#            _LOG.error(f"{errMsg}")

    return result


#获取本地用户信息mysql
def getUserInfoMysql(loginID):
    result = {}
    try:
        mode = "full"
        currDataList = queryUserBasic(loginID,mode = mode)

        if currDataList:
            currDataSet = currDataList[0]

            aSet = {}

            aSet["loginID"] = currDataSet.get("loginID","")
            # aSet["openID"] = currDataSet.get("openID","")
            aSet["roleName"] = currDataSet.get("roleName","")
            aSet["nickName"] = currDataSet.get("nickName","")
            aSet["realName"] = currDataSet.get("realName","")
            aSet["gender"] = currDataSet.get("gender","")

            aSet["avatarID"] = currDataSet.get("avatarID","")

            aSet["mobilePhoneNo"] = currDataSet.get("mobilePhoneNo","")
            aSet["masterID"] = currDataSet.get("masterID","")
            aSet["province"] = currDataSet.get("province","")
            aSet["city"] = currDataSet.get("city","")
            aSet["area"] = currDataSet.get("area","")
            aSet["address"] = currDataSet.get("address","")
            aSet["email"] = currDataSet.get("email","")
            aSet["PID"] = currDataSet.get("PID","")
            aSet["activeFlag"] = currDataSet.get("activeFlag","")

            # photoIDFront = currDataSet.get("photoIDFront","")
            # if photoIDFront:
            #     photoIDFront = getTempLocation(photoIDFront, privateFlag = True)
            # aSet["photoIDFront"] = photoIDFront

            # photoIDBack = currDataSet.get("photoIDBack","")
            # if photoIDBack:
            #     photoIDBack = getTempLocation(photoIDBack, privateFlag = True)
            # aSet["photoIDBack"] = photoIDBack

            # photoID = currDataSet.get("photoID","")
            # if photoID:
            #     photoID = getTempLocation(photoID, privateFlag = True)
            # aSet["photoID"] = photoID

            # aSet["delFlag"] = currDataSet.get("delFlag","")
            aSet["regPosition"] = currDataSet.get("regPosition","")
            aSet["regID"] = currDataSet.get("regID","")
            aSet["regYMDHMS"] = currDataSet.get("regYMDHMS","")
            aSet["updateYMDHMS"] = currDataSet.get("updateYMDHMS","")
            # aSet["lastOpenID"] = currDataSet.get("lastOpenID","")
            aSet["lastLoginYMDHMS"] = currDataSet.get("lastLoginYMDHMS","")
            aSet["modifyID"] = currDataSet.get("modifyID","")
            aSet["modifyYMDHMS"] = currDataSet.get("modifyYMDHMS","")
            # aSet["passwdYMDHMS"] = currDataSet.get("passwdYMDHMS","")

            # extend items begin, per project
            aSet["extSessionID"] = currDataSet.get("extSessionID","")
            aSet["extStartYMDHMS"] = currDataSet.get("extStartYMDHMS","")
            aSet["extLeaveYMDHMS"] = currDataSet.get("extLeaveYMDHMS","")
            aSet["extJobPosition"] = currDataSet.get("extJobPosition","")
            aSet["extDepartment"] = currDataSet.get("extDepartment","")
            aSet["extOrgName"] = currDataSet.get("extOrgName","")
            aSet["extOrgID"] = currDataSet.get("extOrgID","")

            aSet["extInService"] = currDataSet.get("extInService","")
            # aSet["extInService"] = chkIsInService(aSet["extInService"],aSet["activeFlag"])

            aSet["extJobLabel"] = currDataSet.get("extJobLabel","")
            aSet["extJobDetail"] = currDataSet.get("extJobDetail","")
            aSet["extBrief"] = currDataSet.get("extBrief","")

            #list/dict处理
            extManualTagList = currDataSet.get("extManualTagList")
            try:
                extManualTagList = misc.jsonLoads(extManualTagList)
            except:
                extManualTagList = []
            aSet["extManualTagList"] = extManualTagList

            #list/dict处理
            extManagementAreaList = currDataSet.get("extManagementAreaList")
            try:
                extManagementAreaList = misc.jsonLoads(extManagementAreaList)
            except:
                extManagementAreaList = []
            aSet["extManagementAreaList"] = extManagementAreaList
            aSet["extMemo"] = currDataSet.get("extMemo","")
            # extend items end, per project

            result = aSet
    except:
        pass
    return result


#champion only 
def statUserBasic(statBy = "roleName", beginYMD = "",endYMD = ""):
    result = []
    tableName = "USER_BASIC"

    valuesList = []

    try:
        if statBy == "roleName":
            sqlStr = f"SELECT count(loginID) as total, roleName FROM {tableName} "

            if beginYMD:
                beginYMDHMS = beginYMD + "000000"
                if valuesList:
                    sqlStr += " AND regYMDHMS >= %s " 
                else:
                    sqlStr += " WHERE regYMDHMS >= %s " 
                valuesList.append(beginYMDHMS)

            if endYMD:
                endYMDHMS = endYMD + "240000"
                if valuesList:
                    sqlStr += " AND regYMDHMS <= %s " 
                else:
                    sqlStr += " WHERE regYMDHMS <= %s " 
                valuesList.append(endYMDHMS)
            
            sqlStr += " GROUP BY roleName"
        else:
            sqlStr = f"SELECT count(loginID) as total FROM {tableName}"

            if beginYMD:
                beginYMDHMS = beginYMD + "000000"
                if valuesList:
                    sqlStr += " AND regYMDHMS >= %s " 
                else:
                    sqlStr += " WHERE regYMDHMS >= %s " 
                valuesList.append(beginYMDHMS)

            if endYMD:
                endYMDHMS = endYMD + "240000"
                if valuesList:
                    sqlStr += " AND regYMDHMS <= %s " 
                else:
                    sqlStr += " WHERE regYMDHMS <= %s " 
                valuesList.append(endYMDHMS)
            
        rtn = mysqlDB.executeRead(sqlStr, tuple(valuesList))
        if rtn > 0:
            dataList = mysqlDB.fetchAll()
            dataList = dataFormatConvert(dataList)
            result = dataList

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
#        if _DEBUG:
#            _LOG.error(f"{errMsg}")

    return result


#user family end


#mj query begin（02 §8 手写区：业务层只调这里的函数，不写裸 SQL）

#===== auto-generated sections begin (由 tools/mergeMysqlCommon.py 生成, 请勿手改) =====

#pk_group begin 

def tablename_convertor_pk_group():
    tableName = "pk_group"
    tableName = tableName.lower()
    return tableName


def decode_tablename_pk_group(tableName):
    result = {}
    aList = tableName.split("_")
    
    return result


#创建pk_group表
def create_pk_group(tableName):
    aList = ["CREATE TABLE IF NOT EXISTS %s("
    "recID INT AUTO_INCREMENT PRIMARY KEY COMMENT '记录ID',",
    "groupCode VARCHAR(32) NOT NULL UNIQUE COMMENT '好友群编码 幂等键',",
    "groupName VARCHAR(64) NOT NULL COMMENT '好友群名称',",
    "ownerLoginID VARCHAR(32) NOT NULL COMMENT '群主登录号',",
    "defaultRuleFamilyCode VARCHAR(32) NULL COMMENT '默认玩法族编码',",
    "defaultSkinCode VARCHAR(32) NULL COMMENT '默认皮肤编码',",
    "groupStatus VARCHAR(24) NOT NULL DEFAULT 'ENABLED' COMMENT 'ENABLED或DISABLED',",
    "sortOrder INT NOT NULL DEFAULT 0 COMMENT '排序号',",
    "label VARCHAR(32) COMMENT 'label',",
    "memo VARCHAR(200) COMMENT 'memo',",
    "regID VARCHAR(32) COMMENT '注册ID',",
    "regYMDHMS VARCHAR(16) COMMENT '注册年月日',",
    "modifyID VARCHAR(32) COMMENT '修改用户ID',",
    "modifyYMDHMS VARCHAR(16) COMMENT '修改年月日',",
    "delFlag CHAR(1) NOT NULL DEFAULT '0' COMMENT '删除标记'"
    ")  ENGINE=INNODB DEFAULT CHARSET utf8mb4 COLLATE utf8mb4_unicode_ci;"
    ]
    tempStr = "".join(aList)
    sqlStr = tempStr % (tableName)
    rtn = mysqlDB.executeWrite(sqlStr)
    result = chkTableExist(tableName)
    if result:
        pass
        #sqlStr = "CREATE INDEX {1} ON {0}({1}) ".format(tableName, "indexKey")
        #rtn = mysqlDB.executeWrite(sqlStr)
        #sqlStr = "ALTER TABLE {0} auto_increment = {1} ".format(tableName,auto_increment_default_value)
        #rtn = mysqlDB.executeWrite(sqlStr)

    return result


#删除pk_group表
def drop_pk_group(tableName):
    result = dropTableGeneral(tableName)
    return result


#pk_group 删除记录
def delete_pk_group(tableName,recID):
    result = 0
    sqlStr = f"DELETE FROM {tableName}"
    try:

        sqlStr += " WHERE recID = %s"
        valuesList = [recID] 
        result = mysqlDB.executeWrite(sqlStr,tuple(valuesList))

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_group 增加记录
def insert_pk_group(tableName,dataSet):
    result = 0
    try:

        saveSet = {}

        saveSet["groupCode"] = dataSet.get("groupCode", "") 

        saveSet["groupName"] = dataSet.get("groupName", "") 

        saveSet["ownerLoginID"] = dataSet.get("ownerLoginID", "") 

        saveSet["defaultRuleFamilyCode"] = dataSet.get("defaultRuleFamilyCode", "") 

        saveSet["defaultSkinCode"] = dataSet.get("defaultSkinCode", "") 

        saveSet["groupStatus"] = dataSet.get("groupStatus", "") 

        try:
            sortOrder = int(dataSet.get("sortOrder")) 
        except:
            sortOrder = 0 
        saveSet["sortOrder"] = sortOrder

        saveSet["label"] = dataSet.get("label", "") 

        saveSet["memo"] = dataSet.get("memo", "") 

        saveSet["regID"] = dataSet.get("regID", "") 

        saveSet["regYMDHMS"] = dataSet.get("regYMDHMS", "") 

        saveSet["delFlag"] = dataSet.get("delFlag", "0") 

        result = insertTableGeneral(tableName, saveSet)

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_group 修改记录
def update_pk_group(tableName,recID,dataSet):
    result = -2
    try:
        saveSet = {}

        groupCode = dataSet.get("groupCode") 
        if groupCode:
            saveSet["groupCode"] = groupCode

        groupName = dataSet.get("groupName") 
        if groupName:
            saveSet["groupName"] = groupName

        ownerLoginID = dataSet.get("ownerLoginID") 
        if ownerLoginID:
            saveSet["ownerLoginID"] = ownerLoginID

        defaultRuleFamilyCode = dataSet.get("defaultRuleFamilyCode") 
        if defaultRuleFamilyCode:
            saveSet["defaultRuleFamilyCode"] = defaultRuleFamilyCode

        defaultSkinCode = dataSet.get("defaultSkinCode") 
        if defaultSkinCode:
            saveSet["defaultSkinCode"] = defaultSkinCode

        groupStatus = dataSet.get("groupStatus") 
        if groupStatus:
            saveSet["groupStatus"] = groupStatus

        try:
            sortOrder = int(dataSet.get("sortOrder")) 
            saveSet["sortOrder"] = sortOrder
        except:
            pass

        label = dataSet.get("label") 
        if label:
            saveSet["label"] = label

        memo = dataSet.get("memo") 
        if memo:
            saveSet["memo"] = memo

        modifyID = dataSet.get("modifyID") 
        if modifyID:
            saveSet["modifyID"] = modifyID

        modifyYMDHMS = dataSet.get("modifyYMDHMS") 
        if modifyYMDHMS:
            saveSet["modifyYMDHMS"] = modifyYMDHMS

        delFlag = dataSet.get("delFlag") 
        if delFlag:
            saveSet["delFlag"] = delFlag

        keySqlstr = "recID = %s"
        keyValues = [recID]

        result = updateTableGeneral(tableName, keySqlstr,  keyValues, saveSet)

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_group end


#pk_group_member begin 

def tablename_convertor_pk_group_member():
    tableName = "pk_group_member"
    tableName = tableName.lower()
    return tableName


def decode_tablename_pk_group_member(tableName):
    result = {}
    aList = tableName.split("_")
    
    return result


#创建pk_group_member表
def create_pk_group_member(tableName):
    aList = ["CREATE TABLE IF NOT EXISTS %s("
    "recID INT AUTO_INCREMENT PRIMARY KEY COMMENT '记录ID',",
    "groupMemberKey VARCHAR(80) NOT NULL UNIQUE COMMENT '成员幂等键 groupID_loginID',",
    "groupID INT NOT NULL COMMENT '好友群ID',",
    "loginID VARCHAR(32) NOT NULL COMMENT '成员登录号',",
    "memberRole VARCHAR(16) NOT NULL DEFAULT 'MEMBER' COMMENT 'OWNER或ADMIN或MEMBER',",
    "memberStatus VARCHAR(16) NOT NULL DEFAULT 'ACTIVE' COMMENT 'ACTIVE或DISABLED或LEFT',",
    "joinedYMDHMS VARCHAR(16) NULL COMMENT '加入时间',",
    "label VARCHAR(32) COMMENT 'label',",
    "memo VARCHAR(200) COMMENT 'memo',",
    "regID VARCHAR(32) COMMENT '注册ID',",
    "regYMDHMS VARCHAR(16) COMMENT '注册年月日',",
    "modifyID VARCHAR(32) COMMENT '修改用户ID',",
    "modifyYMDHMS VARCHAR(16) COMMENT '修改年月日',",
    "delFlag CHAR(1) NOT NULL DEFAULT '0' COMMENT '删除标记'"
    ")  ENGINE=INNODB DEFAULT CHARSET utf8mb4 COLLATE utf8mb4_unicode_ci;"
    ]
    tempStr = "".join(aList)
    sqlStr = tempStr % (tableName)
    rtn = mysqlDB.executeWrite(sqlStr)
    result = chkTableExist(tableName)
    if result:
        pass
        #sqlStr = "CREATE INDEX {1} ON {0}({1}) ".format(tableName, "indexKey")
        #rtn = mysqlDB.executeWrite(sqlStr)
        #sqlStr = "ALTER TABLE {0} auto_increment = {1} ".format(tableName,auto_increment_default_value)
        #rtn = mysqlDB.executeWrite(sqlStr)

    return result


#删除pk_group_member表
def drop_pk_group_member(tableName):
    result = dropTableGeneral(tableName)
    return result


#pk_group_member 删除记录
def delete_pk_group_member(tableName,recID):
    result = 0
    sqlStr = f"DELETE FROM {tableName}"
    try:

        sqlStr += " WHERE recID = %s"
        valuesList = [recID] 
        result = mysqlDB.executeWrite(sqlStr,tuple(valuesList))

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_group_member 增加记录
def insert_pk_group_member(tableName,dataSet):
    result = 0
    try:

        saveSet = {}

        saveSet["groupMemberKey"] = dataSet.get("groupMemberKey", "") 

        try:
            groupID = int(dataSet.get("groupID")) 
        except:
            groupID = 0 
        saveSet["groupID"] = groupID

        saveSet["loginID"] = dataSet.get("loginID", "") 

        saveSet["memberRole"] = dataSet.get("memberRole", "") 

        saveSet["memberStatus"] = dataSet.get("memberStatus", "") 

        saveSet["joinedYMDHMS"] = dataSet.get("joinedYMDHMS", "") 

        saveSet["label"] = dataSet.get("label", "") 

        saveSet["memo"] = dataSet.get("memo", "") 

        saveSet["regID"] = dataSet.get("regID", "") 

        saveSet["regYMDHMS"] = dataSet.get("regYMDHMS", "") 

        saveSet["delFlag"] = dataSet.get("delFlag", "0") 

        result = insertTableGeneral(tableName, saveSet)

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_group_member 修改记录
def update_pk_group_member(tableName,recID,dataSet):
    result = -2
    try:
        saveSet = {}

        groupMemberKey = dataSet.get("groupMemberKey") 
        if groupMemberKey:
            saveSet["groupMemberKey"] = groupMemberKey

        try:
            groupID = int(dataSet.get("groupID")) 
            saveSet["groupID"] = groupID
        except:
            pass

        loginID = dataSet.get("loginID") 
        if loginID:
            saveSet["loginID"] = loginID

        memberRole = dataSet.get("memberRole") 
        if memberRole:
            saveSet["memberRole"] = memberRole

        memberStatus = dataSet.get("memberStatus") 
        if memberStatus:
            saveSet["memberStatus"] = memberStatus

        joinedYMDHMS = dataSet.get("joinedYMDHMS") 
        if joinedYMDHMS:
            saveSet["joinedYMDHMS"] = joinedYMDHMS

        label = dataSet.get("label") 
        if label:
            saveSet["label"] = label

        memo = dataSet.get("memo") 
        if memo:
            saveSet["memo"] = memo

        modifyID = dataSet.get("modifyID") 
        if modifyID:
            saveSet["modifyID"] = modifyID

        modifyYMDHMS = dataSet.get("modifyYMDHMS") 
        if modifyYMDHMS:
            saveSet["modifyYMDHMS"] = modifyYMDHMS

        delFlag = dataSet.get("delFlag") 
        if delFlag:
            saveSet["delFlag"] = delFlag

        keySqlstr = "recID = %s"
        keyValues = [recID]

        result = updateTableGeneral(tableName, keySqlstr,  keyValues, saveSet)

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_group_member end


#pk_user_pref begin 

def tablename_convertor_pk_user_pref():
    tableName = "pk_user_pref"
    tableName = tableName.lower()
    return tableName


def decode_tablename_pk_user_pref(tableName):
    result = {}
    aList = tableName.split("_")
    
    return result


#创建pk_user_pref表
def create_pk_user_pref(tableName):
    aList = ["CREATE TABLE IF NOT EXISTS %s("
    "recID INT AUTO_INCREMENT PRIMARY KEY COMMENT '记录ID',",
    "loginID VARCHAR(32) NOT NULL UNIQUE COMMENT '用户登录号',",
    "lastGroupID INT NULL COMMENT '当前好友群ID',",
    "skinCode VARCHAR(32) NULL COMMENT '偏好皮肤编码 NULL为默认',",
    "soundEnabledFlag CHAR(1) NOT NULL DEFAULT '1' COMMENT '音效总开关 1开 0关',",
    "soundVolume INT NOT NULL DEFAULT 70 COMMENT '音效音量 0到100',",
    "chatSoundFlag CHAR(1) NOT NULL DEFAULT '1' COMMENT '聊天提示音开关',",
    "cardSortMode VARCHAR(16) NOT NULL DEFAULT 'rank' COMMENT '手牌排序 rank或suit',",
    "label VARCHAR(32) COMMENT 'label',",
    "memo VARCHAR(200) COMMENT 'memo',",
    "regID VARCHAR(32) COMMENT '注册ID',",
    "regYMDHMS VARCHAR(16) COMMENT '注册年月日',",
    "modifyID VARCHAR(32) COMMENT '修改用户ID',",
    "modifyYMDHMS VARCHAR(16) COMMENT '修改年月日',",
    "delFlag CHAR(1) NOT NULL DEFAULT '0' COMMENT '删除标记'"
    ")  ENGINE=INNODB DEFAULT CHARSET utf8mb4 COLLATE utf8mb4_unicode_ci;"
    ]
    tempStr = "".join(aList)
    sqlStr = tempStr % (tableName)
    rtn = mysqlDB.executeWrite(sqlStr)
    result = chkTableExist(tableName)
    if result:
        pass
        #sqlStr = "CREATE INDEX {1} ON {0}({1}) ".format(tableName, "indexKey")
        #rtn = mysqlDB.executeWrite(sqlStr)
        #sqlStr = "ALTER TABLE {0} auto_increment = {1} ".format(tableName,auto_increment_default_value)
        #rtn = mysqlDB.executeWrite(sqlStr)

    return result


#删除pk_user_pref表
def drop_pk_user_pref(tableName):
    result = dropTableGeneral(tableName)
    return result


#pk_user_pref 删除记录
def delete_pk_user_pref(tableName,recID):
    result = 0
    sqlStr = f"DELETE FROM {tableName}"
    try:

        sqlStr += " WHERE recID = %s"
        valuesList = [recID] 
        result = mysqlDB.executeWrite(sqlStr,tuple(valuesList))

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_user_pref 增加记录
def insert_pk_user_pref(tableName,dataSet):
    result = 0
    try:

        saveSet = {}

        saveSet["loginID"] = dataSet.get("loginID", "") 

        try:
            lastGroupID = int(dataSet.get("lastGroupID")) 
        except:
            lastGroupID = 0 
        saveSet["lastGroupID"] = lastGroupID

        saveSet["skinCode"] = dataSet.get("skinCode", "") 

        saveSet["soundEnabledFlag"] = dataSet.get("soundEnabledFlag", "") 

        try:
            soundVolume = int(dataSet.get("soundVolume")) 
        except:
            soundVolume = 0 
        saveSet["soundVolume"] = soundVolume

        saveSet["chatSoundFlag"] = dataSet.get("chatSoundFlag", "") 

        saveSet["cardSortMode"] = dataSet.get("cardSortMode", "") 

        saveSet["label"] = dataSet.get("label", "") 

        saveSet["memo"] = dataSet.get("memo", "") 

        saveSet["regID"] = dataSet.get("regID", "") 

        saveSet["regYMDHMS"] = dataSet.get("regYMDHMS", "") 

        saveSet["delFlag"] = dataSet.get("delFlag", "0") 

        result = insertTableGeneral(tableName, saveSet)

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_user_pref 修改记录
def update_pk_user_pref(tableName,recID,dataSet):
    result = -2
    try:
        saveSet = {}

        loginID = dataSet.get("loginID") 
        if loginID:
            saveSet["loginID"] = loginID

        try:
            lastGroupID = int(dataSet.get("lastGroupID")) 
            saveSet["lastGroupID"] = lastGroupID
        except:
            pass

        skinCode = dataSet.get("skinCode") 
        if skinCode:
            saveSet["skinCode"] = skinCode

        soundEnabledFlag = dataSet.get("soundEnabledFlag") 
        if soundEnabledFlag:
            saveSet["soundEnabledFlag"] = soundEnabledFlag

        try:
            soundVolume = int(dataSet.get("soundVolume")) 
            saveSet["soundVolume"] = soundVolume
        except:
            pass

        chatSoundFlag = dataSet.get("chatSoundFlag") 
        if chatSoundFlag:
            saveSet["chatSoundFlag"] = chatSoundFlag

        cardSortMode = dataSet.get("cardSortMode") 
        if cardSortMode:
            saveSet["cardSortMode"] = cardSortMode

        label = dataSet.get("label") 
        if label:
            saveSet["label"] = label

        memo = dataSet.get("memo") 
        if memo:
            saveSet["memo"] = memo

        modifyID = dataSet.get("modifyID") 
        if modifyID:
            saveSet["modifyID"] = modifyID

        modifyYMDHMS = dataSet.get("modifyYMDHMS") 
        if modifyYMDHMS:
            saveSet["modifyYMDHMS"] = modifyYMDHMS

        delFlag = dataSet.get("delFlag") 
        if delFlag:
            saveSet["delFlag"] = delFlag

        keySqlstr = "recID = %s"
        keyValues = [recID]

        result = updateTableGeneral(tableName, keySqlstr,  keyValues, saveSet)

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_user_pref end


#pk_rule_family begin 

def tablename_convertor_pk_rule_family():
    tableName = "pk_rule_family"
    tableName = tableName.lower()
    return tableName


def decode_tablename_pk_rule_family(tableName):
    result = {}
    aList = tableName.split("_")
    
    return result


#创建pk_rule_family表
def create_pk_rule_family(tableName):
    aList = ["CREATE TABLE IF NOT EXISTS %s("
    "recID INT AUTO_INCREMENT PRIMARY KEY COMMENT '记录ID',",
    "ruleFamilyCode VARCHAR(32) NOT NULL UNIQUE COMMENT '玩法族编码 幂等键',",
    "ruleFamilyName VARCHAR(64) NOT NULL COMMENT '玩法族名称',",
    "engineCode VARCHAR(32) NOT NULL COMMENT '引擎插件标识',",
    "deckSetCode VARCHAR(16) NOT NULL DEFAULT '2' COMMENT '基准副数 1或2或4',",
    "capabilityJson JSON NULL COMMENT '能力声明 见03',",
    "ruleFamilyStatus VARCHAR(24) NOT NULL DEFAULT 'ENABLED' COMMENT 'ENABLED或DISABLED',",
    "sortOrder INT NOT NULL DEFAULT 0 COMMENT '排序号',",
    "label VARCHAR(32) COMMENT 'label',",
    "memo VARCHAR(200) COMMENT 'memo',",
    "regID VARCHAR(32) COMMENT '注册ID',",
    "regYMDHMS VARCHAR(16) COMMENT '注册年月日',",
    "modifyID VARCHAR(32) COMMENT '修改用户ID',",
    "modifyYMDHMS VARCHAR(16) COMMENT '修改年月日',",
    "delFlag CHAR(1) NOT NULL DEFAULT '0' COMMENT '删除标记'"
    ")  ENGINE=INNODB DEFAULT CHARSET utf8mb4 COLLATE utf8mb4_unicode_ci;"
    ]
    tempStr = "".join(aList)
    sqlStr = tempStr % (tableName)
    rtn = mysqlDB.executeWrite(sqlStr)
    result = chkTableExist(tableName)
    if result:
        pass
        #sqlStr = "CREATE INDEX {1} ON {0}({1}) ".format(tableName, "indexKey")
        #rtn = mysqlDB.executeWrite(sqlStr)
        #sqlStr = "ALTER TABLE {0} auto_increment = {1} ".format(tableName,auto_increment_default_value)
        #rtn = mysqlDB.executeWrite(sqlStr)

    return result


#删除pk_rule_family表
def drop_pk_rule_family(tableName):
    result = dropTableGeneral(tableName)
    return result


#pk_rule_family 删除记录
def delete_pk_rule_family(tableName,recID):
    result = 0
    sqlStr = f"DELETE FROM {tableName}"
    try:

        sqlStr += " WHERE recID = %s"
        valuesList = [recID] 
        result = mysqlDB.executeWrite(sqlStr,tuple(valuesList))

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_rule_family 增加记录
def insert_pk_rule_family(tableName,dataSet):
    result = 0
    try:

        saveSet = {}

        saveSet["ruleFamilyCode"] = dataSet.get("ruleFamilyCode", "") 

        saveSet["ruleFamilyName"] = dataSet.get("ruleFamilyName", "") 

        saveSet["engineCode"] = dataSet.get("engineCode", "") 

        saveSet["deckSetCode"] = dataSet.get("deckSetCode", "") 

        saveSet["capabilityJson"] = dataSet.get("capabilityJson", "") 

        saveSet["ruleFamilyStatus"] = dataSet.get("ruleFamilyStatus", "") 

        try:
            sortOrder = int(dataSet.get("sortOrder")) 
        except:
            sortOrder = 0 
        saveSet["sortOrder"] = sortOrder

        saveSet["label"] = dataSet.get("label", "") 

        saveSet["memo"] = dataSet.get("memo", "") 

        saveSet["regID"] = dataSet.get("regID", "") 

        saveSet["regYMDHMS"] = dataSet.get("regYMDHMS", "") 

        saveSet["delFlag"] = dataSet.get("delFlag", "0") 

        result = insertTableGeneral(tableName, saveSet)

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_rule_family 修改记录
def update_pk_rule_family(tableName,recID,dataSet):
    result = -2
    try:
        saveSet = {}

        ruleFamilyCode = dataSet.get("ruleFamilyCode") 
        if ruleFamilyCode:
            saveSet["ruleFamilyCode"] = ruleFamilyCode

        ruleFamilyName = dataSet.get("ruleFamilyName") 
        if ruleFamilyName:
            saveSet["ruleFamilyName"] = ruleFamilyName

        engineCode = dataSet.get("engineCode") 
        if engineCode:
            saveSet["engineCode"] = engineCode

        deckSetCode = dataSet.get("deckSetCode") 
        if deckSetCode:
            saveSet["deckSetCode"] = deckSetCode

        capabilityJson = dataSet.get("capabilityJson") 
        if capabilityJson:
            saveSet["capabilityJson"] = capabilityJson

        ruleFamilyStatus = dataSet.get("ruleFamilyStatus") 
        if ruleFamilyStatus:
            saveSet["ruleFamilyStatus"] = ruleFamilyStatus

        try:
            sortOrder = int(dataSet.get("sortOrder")) 
            saveSet["sortOrder"] = sortOrder
        except:
            pass

        label = dataSet.get("label") 
        if label:
            saveSet["label"] = label

        memo = dataSet.get("memo") 
        if memo:
            saveSet["memo"] = memo

        modifyID = dataSet.get("modifyID") 
        if modifyID:
            saveSet["modifyID"] = modifyID

        modifyYMDHMS = dataSet.get("modifyYMDHMS") 
        if modifyYMDHMS:
            saveSet["modifyYMDHMS"] = modifyYMDHMS

        delFlag = dataSet.get("delFlag") 
        if delFlag:
            saveSet["delFlag"] = delFlag

        keySqlstr = "recID = %s"
        keyValues = [recID]

        result = updateTableGeneral(tableName, keySqlstr,  keyValues, saveSet)

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_rule_family end


#pk_rule_template begin 

def tablename_convertor_pk_rule_template():
    tableName = "pk_rule_template"
    tableName = tableName.lower()
    return tableName


def decode_tablename_pk_rule_template(tableName):
    result = {}
    aList = tableName.split("_")
    
    return result


#创建pk_rule_template表
def create_pk_rule_template(tableName):
    aList = ["CREATE TABLE IF NOT EXISTS %s("
    "recID INT AUTO_INCREMENT PRIMARY KEY COMMENT '记录ID',",
    "templateCode VARCHAR(32) NOT NULL UNIQUE COMMENT '模板编码 幂等键',",
    "groupID INT NOT NULL DEFAULT 0 COMMENT '好友群ID 0为全局预置',",
    "ruleFamilyCode VARCHAR(32) NOT NULL COMMENT '所属玩法族编码',",
    "templateName VARCHAR(64) NOT NULL COMMENT '模板名称',",
    "`description` VARCHAR(400) NULL COMMENT '模板说明',",
    "configJson JSON NULL COMMENT '规则参数 键与capability.params一致',",
    "presetFlag CHAR(1) NOT NULL DEFAULT '0' COMMENT '是否预置',",
    "ownerLoginID VARCHAR(32) NULL COMMENT '创建者登录号',",
    "activeFlag CHAR(1) NOT NULL DEFAULT '1' COMMENT '是否启用',",
    "sortOrder INT NOT NULL DEFAULT 0 COMMENT '排序号',",
    "label VARCHAR(32) COMMENT 'label',",
    "memo VARCHAR(200) COMMENT 'memo',",
    "regID VARCHAR(32) COMMENT '注册ID',",
    "regYMDHMS VARCHAR(16) COMMENT '注册年月日',",
    "modifyID VARCHAR(32) COMMENT '修改用户ID',",
    "modifyYMDHMS VARCHAR(16) COMMENT '修改年月日',",
    "delFlag CHAR(1) NOT NULL DEFAULT '0' COMMENT '删除标记'"
    ")  ENGINE=INNODB DEFAULT CHARSET utf8mb4 COLLATE utf8mb4_unicode_ci;"
    ]
    tempStr = "".join(aList)
    sqlStr = tempStr % (tableName)
    rtn = mysqlDB.executeWrite(sqlStr)
    result = chkTableExist(tableName)
    if result:
        pass
        #sqlStr = "CREATE INDEX {1} ON {0}({1}) ".format(tableName, "indexKey")
        #rtn = mysqlDB.executeWrite(sqlStr)
        #sqlStr = "ALTER TABLE {0} auto_increment = {1} ".format(tableName,auto_increment_default_value)
        #rtn = mysqlDB.executeWrite(sqlStr)

    return result


#删除pk_rule_template表
def drop_pk_rule_template(tableName):
    result = dropTableGeneral(tableName)
    return result


#pk_rule_template 删除记录
def delete_pk_rule_template(tableName,recID):
    result = 0
    sqlStr = f"DELETE FROM {tableName}"
    try:

        sqlStr += " WHERE recID = %s"
        valuesList = [recID] 
        result = mysqlDB.executeWrite(sqlStr,tuple(valuesList))

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_rule_template 增加记录
def insert_pk_rule_template(tableName,dataSet):
    result = 0
    try:

        saveSet = {}

        saveSet["templateCode"] = dataSet.get("templateCode", "") 

        try:
            groupID = int(dataSet.get("groupID")) 
        except:
            groupID = 0 
        saveSet["groupID"] = groupID

        saveSet["ruleFamilyCode"] = dataSet.get("ruleFamilyCode", "") 

        saveSet["templateName"] = dataSet.get("templateName", "") 

        saveSet["description"] = dataSet.get("description", "") 

        saveSet["configJson"] = dataSet.get("configJson", "") 

        saveSet["presetFlag"] = dataSet.get("presetFlag", "") 

        saveSet["ownerLoginID"] = dataSet.get("ownerLoginID", "") 

        saveSet["activeFlag"] = dataSet.get("activeFlag", "") 

        try:
            sortOrder = int(dataSet.get("sortOrder")) 
        except:
            sortOrder = 0 
        saveSet["sortOrder"] = sortOrder

        saveSet["label"] = dataSet.get("label", "") 

        saveSet["memo"] = dataSet.get("memo", "") 

        saveSet["regID"] = dataSet.get("regID", "") 

        saveSet["regYMDHMS"] = dataSet.get("regYMDHMS", "") 

        saveSet["delFlag"] = dataSet.get("delFlag", "0") 

        result = insertTableGeneral(tableName, saveSet)

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_rule_template 修改记录
def update_pk_rule_template(tableName,recID,dataSet):
    result = -2
    try:
        saveSet = {}

        templateCode = dataSet.get("templateCode") 
        if templateCode:
            saveSet["templateCode"] = templateCode

        try:
            groupID = int(dataSet.get("groupID")) 
            saveSet["groupID"] = groupID
        except:
            pass

        ruleFamilyCode = dataSet.get("ruleFamilyCode") 
        if ruleFamilyCode:
            saveSet["ruleFamilyCode"] = ruleFamilyCode

        templateName = dataSet.get("templateName") 
        if templateName:
            saveSet["templateName"] = templateName

        description = dataSet.get("description") 
        if description:
            saveSet["description"] = description

        configJson = dataSet.get("configJson") 
        if configJson:
            saveSet["configJson"] = configJson

        presetFlag = dataSet.get("presetFlag") 
        if presetFlag:
            saveSet["presetFlag"] = presetFlag

        ownerLoginID = dataSet.get("ownerLoginID") 
        if ownerLoginID:
            saveSet["ownerLoginID"] = ownerLoginID

        activeFlag = dataSet.get("activeFlag") 
        if activeFlag:
            saveSet["activeFlag"] = activeFlag

        try:
            sortOrder = int(dataSet.get("sortOrder")) 
            saveSet["sortOrder"] = sortOrder
        except:
            pass

        label = dataSet.get("label") 
        if label:
            saveSet["label"] = label

        memo = dataSet.get("memo") 
        if memo:
            saveSet["memo"] = memo

        modifyID = dataSet.get("modifyID") 
        if modifyID:
            saveSet["modifyID"] = modifyID

        modifyYMDHMS = dataSet.get("modifyYMDHMS") 
        if modifyYMDHMS:
            saveSet["modifyYMDHMS"] = modifyYMDHMS

        delFlag = dataSet.get("delFlag") 
        if delFlag:
            saveSet["delFlag"] = delFlag

        keySqlstr = "recID = %s"
        keyValues = [recID]

        result = updateTableGeneral(tableName, keySqlstr,  keyValues, saveSet)

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_rule_template end


#pk_room begin 

def tablename_convertor_pk_room():
    tableName = "pk_room"
    tableName = tableName.lower()
    return tableName


def decode_tablename_pk_room(tableName):
    result = {}
    aList = tableName.split("_")
    
    return result


#创建pk_room表
def create_pk_room(tableName):
    aList = ["CREATE TABLE IF NOT EXISTS %s("
    "recID INT AUTO_INCREMENT PRIMARY KEY COMMENT '记录ID',",
    "roomCode CHAR(6) NOT NULL UNIQUE COMMENT '6位数字邀请码',",
    "groupID INT NOT NULL COMMENT '好友群ID',",
    "roomName VARCHAR(64) NOT NULL COMMENT '房间名称',",
    "hostLoginID VARCHAR(32) NOT NULL COMMENT '房主登录号',",
    "templateID INT NULL COMMENT '规则模板ID',",
    "ruleFamilyCode VARCHAR(32) NOT NULL COMMENT '玩法族编码',",
    "ruleSnapshot JSON NULL COMMENT '开桌时规则快照 见03',",
    "guestAllowFlag CHAR(1) NOT NULL DEFAULT '1' COMMENT '是否允许邀请码客队入座',",
    "spectateAllowFlag CHAR(1) NOT NULL DEFAULT '1' COMMENT '是否允许观战',",
    "roomStatus VARCHAR(16) NOT NULL DEFAULT 'OPEN' COMMENT 'OPEN或PLAYING或CLOSED',",
    "createdYMDHMS VARCHAR(16) NOT NULL COMMENT '创建时间',",
    "closedYMDHMS VARCHAR(16) NULL COMMENT '关闭时间',",
    "label VARCHAR(32) COMMENT 'label',",
    "memo VARCHAR(200) COMMENT 'memo',",
    "regID VARCHAR(32) COMMENT '注册ID',",
    "regYMDHMS VARCHAR(16) COMMENT '注册年月日',",
    "modifyID VARCHAR(32) COMMENT '修改用户ID',",
    "modifyYMDHMS VARCHAR(16) COMMENT '修改年月日',",
    "delFlag CHAR(1) NOT NULL DEFAULT '0' COMMENT '删除标记'"
    ")  ENGINE=INNODB DEFAULT CHARSET utf8mb4 COLLATE utf8mb4_unicode_ci;"
    ]
    tempStr = "".join(aList)
    sqlStr = tempStr % (tableName)
    rtn = mysqlDB.executeWrite(sqlStr)
    result = chkTableExist(tableName)
    if result:
        pass
        #sqlStr = "CREATE INDEX {1} ON {0}({1}) ".format(tableName, "indexKey")
        #rtn = mysqlDB.executeWrite(sqlStr)
        #sqlStr = "ALTER TABLE {0} auto_increment = {1} ".format(tableName,auto_increment_default_value)
        #rtn = mysqlDB.executeWrite(sqlStr)

    return result


#删除pk_room表
def drop_pk_room(tableName):
    result = dropTableGeneral(tableName)
    return result


#pk_room 删除记录
def delete_pk_room(tableName,recID):
    result = 0
    sqlStr = f"DELETE FROM {tableName}"
    try:

        sqlStr += " WHERE recID = %s"
        valuesList = [recID] 
        result = mysqlDB.executeWrite(sqlStr,tuple(valuesList))

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_room 增加记录
def insert_pk_room(tableName,dataSet):
    result = 0
    try:

        saveSet = {}

        saveSet["roomCode"] = dataSet.get("roomCode", "") 

        try:
            groupID = int(dataSet.get("groupID")) 
        except:
            groupID = 0 
        saveSet["groupID"] = groupID

        saveSet["roomName"] = dataSet.get("roomName", "") 

        saveSet["hostLoginID"] = dataSet.get("hostLoginID", "") 

        try:
            templateID = int(dataSet.get("templateID")) 
        except:
            templateID = 0 
        saveSet["templateID"] = templateID

        saveSet["ruleFamilyCode"] = dataSet.get("ruleFamilyCode", "") 

        saveSet["ruleSnapshot"] = dataSet.get("ruleSnapshot", "") 

        saveSet["guestAllowFlag"] = dataSet.get("guestAllowFlag", "") 

        saveSet["spectateAllowFlag"] = dataSet.get("spectateAllowFlag", "") 

        saveSet["roomStatus"] = dataSet.get("roomStatus", "") 

        saveSet["createdYMDHMS"] = dataSet.get("createdYMDHMS", "") 

        saveSet["closedYMDHMS"] = dataSet.get("closedYMDHMS", "") 

        saveSet["label"] = dataSet.get("label", "") 

        saveSet["memo"] = dataSet.get("memo", "") 

        saveSet["regID"] = dataSet.get("regID", "") 

        saveSet["regYMDHMS"] = dataSet.get("regYMDHMS", "") 

        saveSet["delFlag"] = dataSet.get("delFlag", "0") 

        result = insertTableGeneral(tableName, saveSet)

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_room 修改记录
def update_pk_room(tableName,recID,dataSet):
    result = -2
    try:
        saveSet = {}

        roomCode = dataSet.get("roomCode") 
        if roomCode:
            saveSet["roomCode"] = roomCode

        try:
            groupID = int(dataSet.get("groupID")) 
            saveSet["groupID"] = groupID
        except:
            pass

        roomName = dataSet.get("roomName") 
        if roomName:
            saveSet["roomName"] = roomName

        hostLoginID = dataSet.get("hostLoginID") 
        if hostLoginID:
            saveSet["hostLoginID"] = hostLoginID

        try:
            templateID = int(dataSet.get("templateID")) 
            saveSet["templateID"] = templateID
        except:
            pass

        ruleFamilyCode = dataSet.get("ruleFamilyCode") 
        if ruleFamilyCode:
            saveSet["ruleFamilyCode"] = ruleFamilyCode

        ruleSnapshot = dataSet.get("ruleSnapshot") 
        if ruleSnapshot:
            saveSet["ruleSnapshot"] = ruleSnapshot

        guestAllowFlag = dataSet.get("guestAllowFlag") 
        if guestAllowFlag:
            saveSet["guestAllowFlag"] = guestAllowFlag

        spectateAllowFlag = dataSet.get("spectateAllowFlag") 
        if spectateAllowFlag:
            saveSet["spectateAllowFlag"] = spectateAllowFlag

        roomStatus = dataSet.get("roomStatus") 
        if roomStatus:
            saveSet["roomStatus"] = roomStatus

        createdYMDHMS = dataSet.get("createdYMDHMS") 
        if createdYMDHMS:
            saveSet["createdYMDHMS"] = createdYMDHMS

        closedYMDHMS = dataSet.get("closedYMDHMS") 
        if closedYMDHMS:
            saveSet["closedYMDHMS"] = closedYMDHMS

        label = dataSet.get("label") 
        if label:
            saveSet["label"] = label

        memo = dataSet.get("memo") 
        if memo:
            saveSet["memo"] = memo

        modifyID = dataSet.get("modifyID") 
        if modifyID:
            saveSet["modifyID"] = modifyID

        modifyYMDHMS = dataSet.get("modifyYMDHMS") 
        if modifyYMDHMS:
            saveSet["modifyYMDHMS"] = modifyYMDHMS

        delFlag = dataSet.get("delFlag") 
        if delFlag:
            saveSet["delFlag"] = delFlag

        keySqlstr = "recID = %s"
        keyValues = [recID]

        result = updateTableGeneral(tableName, keySqlstr,  keyValues, saveSet)

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_room end


#pk_game begin 

def tablename_convertor_pk_game():
    tableName = "pk_game"
    tableName = tableName.lower()
    return tableName


def decode_tablename_pk_game(tableName):
    result = {}
    aList = tableName.split("_")
    
    return result


#创建pk_game表
def create_pk_game(tableName):
    aList = ["CREATE TABLE IF NOT EXISTS %s("
    "recID INT AUTO_INCREMENT PRIMARY KEY COMMENT '记录ID',",
    "groupID INT NOT NULL COMMENT '好友群ID',",
    "roomID INT NOT NULL COMMENT '房间ID',",
    "ruleFamilyCode VARCHAR(32) NOT NULL COMMENT '玩法族编码',",
    "ruleSnapshot JSON NULL COMMENT '开局时规则快照',",
    "seed BIGINT NOT NULL COMMENT '本场洗牌随机种子',",
    "teamStateJson JSON NULL COMMENT '两队级别与跨局状态',",
    "gameStatus VARCHAR(16) NOT NULL DEFAULT 'PLAYING' COMMENT 'PLAYING或FINISHED或ABORTED',",
    "startedYMDHMS VARCHAR(16) NOT NULL COMMENT '开始时间',",
    "endedYMDHMS VARCHAR(16) NULL COMMENT '结束时间',",
    "label VARCHAR(32) COMMENT 'label',",
    "memo VARCHAR(200) COMMENT 'memo',",
    "regID VARCHAR(32) COMMENT '注册ID',",
    "regYMDHMS VARCHAR(16) COMMENT '注册年月日',",
    "modifyID VARCHAR(32) COMMENT '修改用户ID',",
    "modifyYMDHMS VARCHAR(16) COMMENT '修改年月日',",
    "delFlag CHAR(1) NOT NULL DEFAULT '0' COMMENT '删除标记'"
    ")  ENGINE=INNODB DEFAULT CHARSET utf8mb4 COLLATE utf8mb4_unicode_ci;"
    ]
    tempStr = "".join(aList)
    sqlStr = tempStr % (tableName)
    rtn = mysqlDB.executeWrite(sqlStr)
    result = chkTableExist(tableName)
    if result:
        pass
        #sqlStr = "CREATE INDEX {1} ON {0}({1}) ".format(tableName, "indexKey")
        #rtn = mysqlDB.executeWrite(sqlStr)
        #sqlStr = "ALTER TABLE {0} auto_increment = {1} ".format(tableName,auto_increment_default_value)
        #rtn = mysqlDB.executeWrite(sqlStr)

    return result


#删除pk_game表
def drop_pk_game(tableName):
    result = dropTableGeneral(tableName)
    return result


#pk_game 删除记录
def delete_pk_game(tableName,recID):
    result = 0
    sqlStr = f"DELETE FROM {tableName}"
    try:

        sqlStr += " WHERE recID = %s"
        valuesList = [recID] 
        result = mysqlDB.executeWrite(sqlStr,tuple(valuesList))

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_game 增加记录
def insert_pk_game(tableName,dataSet):
    result = 0
    try:

        saveSet = {}

        try:
            groupID = int(dataSet.get("groupID")) 
        except:
            groupID = 0 
        saveSet["groupID"] = groupID

        try:
            roomID = int(dataSet.get("roomID")) 
        except:
            roomID = 0 
        saveSet["roomID"] = roomID

        saveSet["ruleFamilyCode"] = dataSet.get("ruleFamilyCode", "") 

        saveSet["ruleSnapshot"] = dataSet.get("ruleSnapshot", "") 

        try:
            seed = int(dataSet.get("seed")) 
        except:
            seed = 0 
        saveSet["seed"] = seed

        saveSet["teamStateJson"] = dataSet.get("teamStateJson", "") 

        saveSet["gameStatus"] = dataSet.get("gameStatus", "") 

        saveSet["startedYMDHMS"] = dataSet.get("startedYMDHMS", "") 

        saveSet["endedYMDHMS"] = dataSet.get("endedYMDHMS", "") 

        saveSet["label"] = dataSet.get("label", "") 

        saveSet["memo"] = dataSet.get("memo", "") 

        saveSet["regID"] = dataSet.get("regID", "") 

        saveSet["regYMDHMS"] = dataSet.get("regYMDHMS", "") 

        saveSet["delFlag"] = dataSet.get("delFlag", "0") 

        result = insertTableGeneral(tableName, saveSet)

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_game 修改记录
def update_pk_game(tableName,recID,dataSet):
    result = -2
    try:
        saveSet = {}

        try:
            groupID = int(dataSet.get("groupID")) 
            saveSet["groupID"] = groupID
        except:
            pass

        try:
            roomID = int(dataSet.get("roomID")) 
            saveSet["roomID"] = roomID
        except:
            pass

        ruleFamilyCode = dataSet.get("ruleFamilyCode") 
        if ruleFamilyCode:
            saveSet["ruleFamilyCode"] = ruleFamilyCode

        ruleSnapshot = dataSet.get("ruleSnapshot") 
        if ruleSnapshot:
            saveSet["ruleSnapshot"] = ruleSnapshot

        try:
            seed = int(dataSet.get("seed")) 
            saveSet["seed"] = seed
        except:
            pass

        teamStateJson = dataSet.get("teamStateJson") 
        if teamStateJson:
            saveSet["teamStateJson"] = teamStateJson

        gameStatus = dataSet.get("gameStatus") 
        if gameStatus:
            saveSet["gameStatus"] = gameStatus

        startedYMDHMS = dataSet.get("startedYMDHMS") 
        if startedYMDHMS:
            saveSet["startedYMDHMS"] = startedYMDHMS

        endedYMDHMS = dataSet.get("endedYMDHMS") 
        if endedYMDHMS:
            saveSet["endedYMDHMS"] = endedYMDHMS

        label = dataSet.get("label") 
        if label:
            saveSet["label"] = label

        memo = dataSet.get("memo") 
        if memo:
            saveSet["memo"] = memo

        modifyID = dataSet.get("modifyID") 
        if modifyID:
            saveSet["modifyID"] = modifyID

        modifyYMDHMS = dataSet.get("modifyYMDHMS") 
        if modifyYMDHMS:
            saveSet["modifyYMDHMS"] = modifyYMDHMS

        delFlag = dataSet.get("delFlag") 
        if delFlag:
            saveSet["delFlag"] = delFlag

        keySqlstr = "recID = %s"
        keyValues = [recID]

        result = updateTableGeneral(tableName, keySqlstr,  keyValues, saveSet)

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_game end


#pk_game_player begin 

def tablename_convertor_pk_game_player():
    tableName = "pk_game_player"
    tableName = tableName.lower()
    return tableName


def decode_tablename_pk_game_player(tableName):
    result = {}
    aList = tableName.split("_")
    
    return result


#创建pk_game_player表
def create_pk_game_player(tableName):
    aList = ["CREATE TABLE IF NOT EXISTS %s("
    "recID INT AUTO_INCREMENT PRIMARY KEY COMMENT '记录ID',",
    "gameSeatKey VARCHAR(40) NOT NULL UNIQUE COMMENT '座位幂等键 gameID_seatNo',",
    "gameID INT NOT NULL COMMENT '场次ID',",
    "groupID INT NOT NULL COMMENT '好友群ID',",
    "seatNo TINYINT NOT NULL COMMENT '座位号 0到3',",
    "loginID VARCHAR(32) NOT NULL COMMENT '玩家登录号',",
    "displayName VARCHAR(40) NULL COMMENT '结算时昵称快照',",
    "teamNo TINYINT NOT NULL DEFAULT 0 COMMENT '队伍号 0或1',",
    "guestFlag CHAR(1) NOT NULL DEFAULT '0' COMMENT '是否客队玩家',",
    "totalScore INT NOT NULL DEFAULT 0 COMMENT '本场累计分 拱猪使用',",
    "winCount SMALLINT NOT NULL DEFAULT 0 COMMENT '本场头游或上台次数',",
    "finalRank TINYINT NOT NULL DEFAULT 0 COMMENT '最终名次 1到4 0为未结算',",
    "label VARCHAR(32) COMMENT 'label',",
    "memo VARCHAR(200) COMMENT 'memo',",
    "regID VARCHAR(32) COMMENT '注册ID',",
    "regYMDHMS VARCHAR(16) COMMENT '注册年月日',",
    "modifyID VARCHAR(32) COMMENT '修改用户ID',",
    "modifyYMDHMS VARCHAR(16) COMMENT '修改年月日',",
    "delFlag CHAR(1) NOT NULL DEFAULT '0' COMMENT '删除标记'"
    ")  ENGINE=INNODB DEFAULT CHARSET utf8mb4 COLLATE utf8mb4_unicode_ci;"
    ]
    tempStr = "".join(aList)
    sqlStr = tempStr % (tableName)
    rtn = mysqlDB.executeWrite(sqlStr)
    result = chkTableExist(tableName)
    if result:
        pass
        #sqlStr = "CREATE INDEX {1} ON {0}({1}) ".format(tableName, "indexKey")
        #rtn = mysqlDB.executeWrite(sqlStr)
        #sqlStr = "ALTER TABLE {0} auto_increment = {1} ".format(tableName,auto_increment_default_value)
        #rtn = mysqlDB.executeWrite(sqlStr)

    return result


#删除pk_game_player表
def drop_pk_game_player(tableName):
    result = dropTableGeneral(tableName)
    return result


#pk_game_player 删除记录
def delete_pk_game_player(tableName,recID):
    result = 0
    sqlStr = f"DELETE FROM {tableName}"
    try:

        sqlStr += " WHERE recID = %s"
        valuesList = [recID] 
        result = mysqlDB.executeWrite(sqlStr,tuple(valuesList))

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_game_player 增加记录
def insert_pk_game_player(tableName,dataSet):
    result = 0
    try:

        saveSet = {}

        saveSet["gameSeatKey"] = dataSet.get("gameSeatKey", "") 

        try:
            gameID = int(dataSet.get("gameID")) 
        except:
            gameID = 0 
        saveSet["gameID"] = gameID

        try:
            groupID = int(dataSet.get("groupID")) 
        except:
            groupID = 0 
        saveSet["groupID"] = groupID

        try:
            seatNo = int(dataSet.get("seatNo")) 
        except:
            seatNo = 0 
        saveSet["seatNo"] = seatNo

        saveSet["loginID"] = dataSet.get("loginID", "") 

        saveSet["displayName"] = dataSet.get("displayName", "") 

        try:
            teamNo = int(dataSet.get("teamNo")) 
        except:
            teamNo = 0 
        saveSet["teamNo"] = teamNo

        saveSet["guestFlag"] = dataSet.get("guestFlag", "") 

        try:
            totalScore = int(dataSet.get("totalScore")) 
        except:
            totalScore = 0 
        saveSet["totalScore"] = totalScore

        try:
            winCount = int(dataSet.get("winCount")) 
        except:
            winCount = 0 
        saveSet["winCount"] = winCount

        try:
            finalRank = int(dataSet.get("finalRank")) 
        except:
            finalRank = 0 
        saveSet["finalRank"] = finalRank

        saveSet["label"] = dataSet.get("label", "") 

        saveSet["memo"] = dataSet.get("memo", "") 

        saveSet["regID"] = dataSet.get("regID", "") 

        saveSet["regYMDHMS"] = dataSet.get("regYMDHMS", "") 

        saveSet["delFlag"] = dataSet.get("delFlag", "0") 

        result = insertTableGeneral(tableName, saveSet)

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_game_player 修改记录
def update_pk_game_player(tableName,recID,dataSet):
    result = -2
    try:
        saveSet = {}

        gameSeatKey = dataSet.get("gameSeatKey") 
        if gameSeatKey:
            saveSet["gameSeatKey"] = gameSeatKey

        try:
            gameID = int(dataSet.get("gameID")) 
            saveSet["gameID"] = gameID
        except:
            pass

        try:
            groupID = int(dataSet.get("groupID")) 
            saveSet["groupID"] = groupID
        except:
            pass

        try:
            seatNo = int(dataSet.get("seatNo")) 
            saveSet["seatNo"] = seatNo
        except:
            pass

        loginID = dataSet.get("loginID") 
        if loginID:
            saveSet["loginID"] = loginID

        displayName = dataSet.get("displayName") 
        if displayName:
            saveSet["displayName"] = displayName

        try:
            teamNo = int(dataSet.get("teamNo")) 
            saveSet["teamNo"] = teamNo
        except:
            pass

        guestFlag = dataSet.get("guestFlag") 
        if guestFlag:
            saveSet["guestFlag"] = guestFlag

        try:
            totalScore = int(dataSet.get("totalScore")) 
            saveSet["totalScore"] = totalScore
        except:
            pass

        try:
            winCount = int(dataSet.get("winCount")) 
            saveSet["winCount"] = winCount
        except:
            pass

        try:
            finalRank = int(dataSet.get("finalRank")) 
            saveSet["finalRank"] = finalRank
        except:
            pass

        label = dataSet.get("label") 
        if label:
            saveSet["label"] = label

        memo = dataSet.get("memo") 
        if memo:
            saveSet["memo"] = memo

        modifyID = dataSet.get("modifyID") 
        if modifyID:
            saveSet["modifyID"] = modifyID

        modifyYMDHMS = dataSet.get("modifyYMDHMS") 
        if modifyYMDHMS:
            saveSet["modifyYMDHMS"] = modifyYMDHMS

        delFlag = dataSet.get("delFlag") 
        if delFlag:
            saveSet["delFlag"] = delFlag

        keySqlstr = "recID = %s"
        keyValues = [recID]

        result = updateTableGeneral(tableName, keySqlstr,  keyValues, saveSet)

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_game_player end


#pk_game_round begin 

def tablename_convertor_pk_game_round():
    tableName = "pk_game_round"
    tableName = tableName.lower()
    return tableName


def decode_tablename_pk_game_round(tableName):
    result = {}
    aList = tableName.split("_")
    
    return result


#创建pk_game_round表
def create_pk_game_round(tableName):
    aList = ["CREATE TABLE IF NOT EXISTS %s("
    "recID INT AUTO_INCREMENT PRIMARY KEY COMMENT '记录ID',",
    "roundKey VARCHAR(40) NOT NULL UNIQUE COMMENT '局幂等键 gameID_roundNo',",
    "gameID INT NOT NULL COMMENT '场次ID',",
    "groupID INT NOT NULL COMMENT '好友群ID',",
    "roundNo SMALLINT NOT NULL COMMENT '局号 从1开始',",
    "dealerSeat TINYINT NOT NULL DEFAULT 0 COMMENT '庄家或首引座位 不适用为0',",
    "levelNo TINYINT NOT NULL DEFAULT 0 COMMENT '本局级牌点数 2到14 0为不适用',",
    "trumpSuit CHAR(1) NULL COMMENT '主花色 S或H或C或D NULL为无主或不适用',",
    "winnerTeamNo TINYINT NOT NULL DEFAULT 0 COMMENT '获胜队伍号 各自为战时为0',",
    "winnerSeat TINYINT NULL COMMENT '本局最大赢家座位 NULL为不适用',",
    "scoreDeltaJson JSON NULL COMMENT '四家分差 顺序为座位0到3',",
    "detailJson JSON NULL COMMENT '族专属结算明细 抠底 亮牌 贡牌',",
    "eventsJson JSON NULL COMMENT '不可变事件日志 供回放',",
    "finishedYMDHMS VARCHAR(16) NOT NULL COMMENT '结算时间',",
    "label VARCHAR(32) COMMENT 'label',",
    "memo VARCHAR(200) COMMENT 'memo',",
    "regID VARCHAR(32) COMMENT '注册ID',",
    "regYMDHMS VARCHAR(16) COMMENT '注册年月日',",
    "modifyID VARCHAR(32) COMMENT '修改用户ID',",
    "modifyYMDHMS VARCHAR(16) COMMENT '修改年月日',",
    "delFlag CHAR(1) NOT NULL DEFAULT '0' COMMENT '删除标记'"
    ")  ENGINE=INNODB DEFAULT CHARSET utf8mb4 COLLATE utf8mb4_unicode_ci;"
    ]
    tempStr = "".join(aList)
    sqlStr = tempStr % (tableName)
    rtn = mysqlDB.executeWrite(sqlStr)
    result = chkTableExist(tableName)
    if result:
        pass
        #sqlStr = "CREATE INDEX {1} ON {0}({1}) ".format(tableName, "indexKey")
        #rtn = mysqlDB.executeWrite(sqlStr)
        #sqlStr = "ALTER TABLE {0} auto_increment = {1} ".format(tableName,auto_increment_default_value)
        #rtn = mysqlDB.executeWrite(sqlStr)

    return result


#删除pk_game_round表
def drop_pk_game_round(tableName):
    result = dropTableGeneral(tableName)
    return result


#pk_game_round 删除记录
def delete_pk_game_round(tableName,recID):
    result = 0
    sqlStr = f"DELETE FROM {tableName}"
    try:

        sqlStr += " WHERE recID = %s"
        valuesList = [recID] 
        result = mysqlDB.executeWrite(sqlStr,tuple(valuesList))

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_game_round 增加记录
def insert_pk_game_round(tableName,dataSet):
    result = 0
    try:

        saveSet = {}

        saveSet["roundKey"] = dataSet.get("roundKey", "") 

        try:
            gameID = int(dataSet.get("gameID")) 
        except:
            gameID = 0 
        saveSet["gameID"] = gameID

        try:
            groupID = int(dataSet.get("groupID")) 
        except:
            groupID = 0 
        saveSet["groupID"] = groupID

        try:
            roundNo = int(dataSet.get("roundNo")) 
        except:
            roundNo = 0 
        saveSet["roundNo"] = roundNo

        try:
            dealerSeat = int(dataSet.get("dealerSeat")) 
        except:
            dealerSeat = 0 
        saveSet["dealerSeat"] = dealerSeat

        try:
            levelNo = int(dataSet.get("levelNo")) 
        except:
            levelNo = 0 
        saveSet["levelNo"] = levelNo

        saveSet["trumpSuit"] = dataSet.get("trumpSuit", "") 

        try:
            winnerTeamNo = int(dataSet.get("winnerTeamNo")) 
        except:
            winnerTeamNo = 0 
        saveSet["winnerTeamNo"] = winnerTeamNo

        try:
            winnerSeat = int(dataSet.get("winnerSeat")) 
        except:
            winnerSeat = 0 
        saveSet["winnerSeat"] = winnerSeat

        saveSet["scoreDeltaJson"] = dataSet.get("scoreDeltaJson", "") 

        saveSet["detailJson"] = dataSet.get("detailJson", "") 

        saveSet["eventsJson"] = dataSet.get("eventsJson", "") 

        saveSet["finishedYMDHMS"] = dataSet.get("finishedYMDHMS", "") 

        saveSet["label"] = dataSet.get("label", "") 

        saveSet["memo"] = dataSet.get("memo", "") 

        saveSet["regID"] = dataSet.get("regID", "") 

        saveSet["regYMDHMS"] = dataSet.get("regYMDHMS", "") 

        saveSet["delFlag"] = dataSet.get("delFlag", "0") 

        result = insertTableGeneral(tableName, saveSet)

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_game_round 修改记录
def update_pk_game_round(tableName,recID,dataSet):
    result = -2
    try:
        saveSet = {}

        roundKey = dataSet.get("roundKey") 
        if roundKey:
            saveSet["roundKey"] = roundKey

        try:
            gameID = int(dataSet.get("gameID")) 
            saveSet["gameID"] = gameID
        except:
            pass

        try:
            groupID = int(dataSet.get("groupID")) 
            saveSet["groupID"] = groupID
        except:
            pass

        try:
            roundNo = int(dataSet.get("roundNo")) 
            saveSet["roundNo"] = roundNo
        except:
            pass

        try:
            dealerSeat = int(dataSet.get("dealerSeat")) 
            saveSet["dealerSeat"] = dealerSeat
        except:
            pass

        try:
            levelNo = int(dataSet.get("levelNo")) 
            saveSet["levelNo"] = levelNo
        except:
            pass

        trumpSuit = dataSet.get("trumpSuit") 
        if trumpSuit:
            saveSet["trumpSuit"] = trumpSuit

        try:
            winnerTeamNo = int(dataSet.get("winnerTeamNo")) 
            saveSet["winnerTeamNo"] = winnerTeamNo
        except:
            pass

        try:
            winnerSeat = int(dataSet.get("winnerSeat")) 
            saveSet["winnerSeat"] = winnerSeat
        except:
            pass

        scoreDeltaJson = dataSet.get("scoreDeltaJson") 
        if scoreDeltaJson:
            saveSet["scoreDeltaJson"] = scoreDeltaJson

        detailJson = dataSet.get("detailJson") 
        if detailJson:
            saveSet["detailJson"] = detailJson

        eventsJson = dataSet.get("eventsJson") 
        if eventsJson:
            saveSet["eventsJson"] = eventsJson

        finishedYMDHMS = dataSet.get("finishedYMDHMS") 
        if finishedYMDHMS:
            saveSet["finishedYMDHMS"] = finishedYMDHMS

        label = dataSet.get("label") 
        if label:
            saveSet["label"] = label

        memo = dataSet.get("memo") 
        if memo:
            saveSet["memo"] = memo

        modifyID = dataSet.get("modifyID") 
        if modifyID:
            saveSet["modifyID"] = modifyID

        modifyYMDHMS = dataSet.get("modifyYMDHMS") 
        if modifyYMDHMS:
            saveSet["modifyYMDHMS"] = modifyYMDHMS

        delFlag = dataSet.get("delFlag") 
        if delFlag:
            saveSet["delFlag"] = delFlag

        keySqlstr = "recID = %s"
        keyValues = [recID]

        result = updateTableGeneral(tableName, keySqlstr,  keyValues, saveSet)

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_game_round end


#pk_room_message begin 

def tablename_convertor_pk_room_message():
    tableName = "pk_room_message"
    tableName = tableName.lower()
    return tableName


def decode_tablename_pk_room_message(tableName):
    result = {}
    aList = tableName.split("_")
    
    return result


#创建pk_room_message表
def create_pk_room_message(tableName):
    aList = ["CREATE TABLE IF NOT EXISTS %s("
    "recID INT AUTO_INCREMENT PRIMARY KEY COMMENT '记录ID',",
    "roomID INT NOT NULL COMMENT '房间ID',",
    "groupID INT NOT NULL COMMENT '好友群ID',",
    "loginID VARCHAR(32) NULL COMMENT '发送者 NULL为系统播报',",
    "messageKind VARCHAR(16) NOT NULL DEFAULT 'chat' COMMENT 'chat或system',",
    "content VARCHAR(500) NOT NULL COMMENT '消息内容',",
    "createdYMDHMS VARCHAR(16) NOT NULL COMMENT '发送时间',",
    "label VARCHAR(32) COMMENT 'label',",
    "memo VARCHAR(200) COMMENT 'memo',",
    "regID VARCHAR(32) COMMENT '注册ID',",
    "regYMDHMS VARCHAR(16) COMMENT '注册年月日',",
    "modifyID VARCHAR(32) COMMENT '修改用户ID',",
    "modifyYMDHMS VARCHAR(16) COMMENT '修改年月日',",
    "delFlag CHAR(1) NOT NULL DEFAULT '0' COMMENT '删除标记'"
    ")  ENGINE=INNODB DEFAULT CHARSET utf8mb4 COLLATE utf8mb4_unicode_ci;"
    ]
    tempStr = "".join(aList)
    sqlStr = tempStr % (tableName)
    rtn = mysqlDB.executeWrite(sqlStr)
    result = chkTableExist(tableName)
    if result:
        pass
        #sqlStr = "CREATE INDEX {1} ON {0}({1}) ".format(tableName, "indexKey")
        #rtn = mysqlDB.executeWrite(sqlStr)
        #sqlStr = "ALTER TABLE {0} auto_increment = {1} ".format(tableName,auto_increment_default_value)
        #rtn = mysqlDB.executeWrite(sqlStr)

    return result


#删除pk_room_message表
def drop_pk_room_message(tableName):
    result = dropTableGeneral(tableName)
    return result


#pk_room_message 删除记录
def delete_pk_room_message(tableName,recID):
    result = 0
    sqlStr = f"DELETE FROM {tableName}"
    try:

        sqlStr += " WHERE recID = %s"
        valuesList = [recID] 
        result = mysqlDB.executeWrite(sqlStr,tuple(valuesList))

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_room_message 增加记录
def insert_pk_room_message(tableName,dataSet):
    result = 0
    try:

        saveSet = {}

        try:
            roomID = int(dataSet.get("roomID")) 
        except:
            roomID = 0 
        saveSet["roomID"] = roomID

        try:
            groupID = int(dataSet.get("groupID")) 
        except:
            groupID = 0 
        saveSet["groupID"] = groupID

        saveSet["loginID"] = dataSet.get("loginID", "") 

        saveSet["messageKind"] = dataSet.get("messageKind", "") 

        saveSet["content"] = dataSet.get("content", "") 

        saveSet["createdYMDHMS"] = dataSet.get("createdYMDHMS", "") 

        saveSet["label"] = dataSet.get("label", "") 

        saveSet["memo"] = dataSet.get("memo", "") 

        saveSet["regID"] = dataSet.get("regID", "") 

        saveSet["regYMDHMS"] = dataSet.get("regYMDHMS", "") 

        saveSet["delFlag"] = dataSet.get("delFlag", "0") 

        result = insertTableGeneral(tableName, saveSet)

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_room_message 修改记录
def update_pk_room_message(tableName,recID,dataSet):
    result = -2
    try:
        saveSet = {}

        try:
            roomID = int(dataSet.get("roomID")) 
            saveSet["roomID"] = roomID
        except:
            pass

        try:
            groupID = int(dataSet.get("groupID")) 
            saveSet["groupID"] = groupID
        except:
            pass

        loginID = dataSet.get("loginID") 
        if loginID:
            saveSet["loginID"] = loginID

        messageKind = dataSet.get("messageKind") 
        if messageKind:
            saveSet["messageKind"] = messageKind

        content = dataSet.get("content") 
        if content:
            saveSet["content"] = content

        createdYMDHMS = dataSet.get("createdYMDHMS") 
        if createdYMDHMS:
            saveSet["createdYMDHMS"] = createdYMDHMS

        label = dataSet.get("label") 
        if label:
            saveSet["label"] = label

        memo = dataSet.get("memo") 
        if memo:
            saveSet["memo"] = memo

        modifyID = dataSet.get("modifyID") 
        if modifyID:
            saveSet["modifyID"] = modifyID

        modifyYMDHMS = dataSet.get("modifyYMDHMS") 
        if modifyYMDHMS:
            saveSet["modifyYMDHMS"] = modifyYMDHMS

        delFlag = dataSet.get("delFlag") 
        if delFlag:
            saveSet["delFlag"] = delFlag

        keySqlstr = "recID = %s"
        keyValues = [recID]

        result = updateTableGeneral(tableName, keySqlstr,  keyValues, saveSet)

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_room_message end


#pk_audit_log begin 

def tablename_convertor_pk_audit_log():
    tableName = "pk_audit_log"
    tableName = tableName.lower()
    return tableName


def decode_tablename_pk_audit_log(tableName):
    result = {}
    aList = tableName.split("_")
    
    return result


#创建pk_audit_log表
def create_pk_audit_log(tableName):
    aList = ["CREATE TABLE IF NOT EXISTS %s("
    "recID INT AUTO_INCREMENT PRIMARY KEY COMMENT '记录ID',",
    "groupID INT NOT NULL DEFAULT 0 COMMENT '好友群ID 0为系统级',",
    "operatorLoginID VARCHAR(32) NOT NULL COMMENT '操作者登录号',",
    "actionCode VARCHAR(32) NOT NULL COMMENT '动作编码',",
    "targetType VARCHAR(24) NOT NULL COMMENT '对象类型',",
    "targetID VARCHAR(64) NULL COMMENT '对象标识',",
    "detailJson JSON NULL COMMENT '动作详情',",
    "clientIP VARCHAR(64) NULL COMMENT '客户端IP',",
    "createdYMDHMS VARCHAR(16) NOT NULL COMMENT '操作时间',",
    "label VARCHAR(32) COMMENT 'label',",
    "memo VARCHAR(200) COMMENT 'memo',",
    "regID VARCHAR(32) COMMENT '注册ID',",
    "regYMDHMS VARCHAR(16) COMMENT '注册年月日',",
    "modifyID VARCHAR(32) COMMENT '修改用户ID',",
    "modifyYMDHMS VARCHAR(16) COMMENT '修改年月日',",
    "delFlag CHAR(1) NOT NULL DEFAULT '0' COMMENT '删除标记'"
    ")  ENGINE=INNODB DEFAULT CHARSET utf8mb4 COLLATE utf8mb4_unicode_ci;"
    ]
    tempStr = "".join(aList)
    sqlStr = tempStr % (tableName)
    rtn = mysqlDB.executeWrite(sqlStr)
    result = chkTableExist(tableName)
    if result:
        pass
        #sqlStr = "CREATE INDEX {1} ON {0}({1}) ".format(tableName, "indexKey")
        #rtn = mysqlDB.executeWrite(sqlStr)
        #sqlStr = "ALTER TABLE {0} auto_increment = {1} ".format(tableName,auto_increment_default_value)
        #rtn = mysqlDB.executeWrite(sqlStr)

    return result


#删除pk_audit_log表
def drop_pk_audit_log(tableName):
    result = dropTableGeneral(tableName)
    return result


#pk_audit_log 删除记录
def delete_pk_audit_log(tableName,recID):
    result = 0
    sqlStr = f"DELETE FROM {tableName}"
    try:

        sqlStr += " WHERE recID = %s"
        valuesList = [recID] 
        result = mysqlDB.executeWrite(sqlStr,tuple(valuesList))

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_audit_log 增加记录
def insert_pk_audit_log(tableName,dataSet):
    result = 0
    try:

        saveSet = {}

        try:
            groupID = int(dataSet.get("groupID")) 
        except:
            groupID = 0 
        saveSet["groupID"] = groupID

        saveSet["operatorLoginID"] = dataSet.get("operatorLoginID", "") 

        saveSet["actionCode"] = dataSet.get("actionCode", "") 

        saveSet["targetType"] = dataSet.get("targetType", "") 

        saveSet["targetID"] = dataSet.get("targetID", "") 

        saveSet["detailJson"] = dataSet.get("detailJson", "") 

        saveSet["clientIP"] = dataSet.get("clientIP", "") 

        saveSet["createdYMDHMS"] = dataSet.get("createdYMDHMS", "") 

        saveSet["label"] = dataSet.get("label", "") 

        saveSet["memo"] = dataSet.get("memo", "") 

        saveSet["regID"] = dataSet.get("regID", "") 

        saveSet["regYMDHMS"] = dataSet.get("regYMDHMS", "") 

        saveSet["delFlag"] = dataSet.get("delFlag", "0") 

        result = insertTableGeneral(tableName, saveSet)

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_audit_log 修改记录
def update_pk_audit_log(tableName,recID,dataSet):
    result = -2
    try:
        saveSet = {}

        try:
            groupID = int(dataSet.get("groupID")) 
            saveSet["groupID"] = groupID
        except:
            pass

        operatorLoginID = dataSet.get("operatorLoginID") 
        if operatorLoginID:
            saveSet["operatorLoginID"] = operatorLoginID

        actionCode = dataSet.get("actionCode") 
        if actionCode:
            saveSet["actionCode"] = actionCode

        targetType = dataSet.get("targetType") 
        if targetType:
            saveSet["targetType"] = targetType

        targetID = dataSet.get("targetID") 
        if targetID:
            saveSet["targetID"] = targetID

        detailJson = dataSet.get("detailJson") 
        if detailJson:
            saveSet["detailJson"] = detailJson

        clientIP = dataSet.get("clientIP") 
        if clientIP:
            saveSet["clientIP"] = clientIP

        createdYMDHMS = dataSet.get("createdYMDHMS") 
        if createdYMDHMS:
            saveSet["createdYMDHMS"] = createdYMDHMS

        label = dataSet.get("label") 
        if label:
            saveSet["label"] = label

        memo = dataSet.get("memo") 
        if memo:
            saveSet["memo"] = memo

        modifyID = dataSet.get("modifyID") 
        if modifyID:
            saveSet["modifyID"] = modifyID

        modifyYMDHMS = dataSet.get("modifyYMDHMS") 
        if modifyYMDHMS:
            saveSet["modifyYMDHMS"] = modifyYMDHMS

        delFlag = dataSet.get("delFlag") 
        if delFlag:
            saveSet["delFlag"] = delFlag

        keySqlstr = "recID = %s"
        keyValues = [recID]

        result = updateTableGeneral(tableName, keySqlstr,  keyValues, saveSet)

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_audit_log end


#pk_skin begin 

def tablename_convertor_pk_skin():
    tableName = "pk_skin"
    tableName = tableName.lower()
    return tableName


def decode_tablename_pk_skin(tableName):
    result = {}
    aList = tableName.split("_")
    
    return result


#创建pk_skin表
def create_pk_skin(tableName):
    aList = ["CREATE TABLE IF NOT EXISTS %s("
    "recID INT AUTO_INCREMENT PRIMARY KEY COMMENT '记录ID',",
    "skinCode VARCHAR(32) NOT NULL UNIQUE COMMENT '皮肤编码 幂等键',",
    "skinName VARCHAR(64) NOT NULL COMMENT '皮肤名称',",
    "groupID INT NOT NULL DEFAULT 0 COMMENT '好友群ID 0为全局内置',",
    "previewFileID VARCHAR(200) NULL COMMENT '预览图相对路径',",
    "cardAspect DECIMAL(6,4) NOT NULL DEFAULT 0.7143 COMMENT '牌面宽高比 宽除以高',",
    "defaultFlag CHAR(1) NOT NULL DEFAULT '0' COMMENT '是否默认皮肤',",
    "skinStatus VARCHAR(24) NOT NULL DEFAULT 'ENABLED' COMMENT 'ENABLED或DISABLED',",
    "sortOrder INT NOT NULL DEFAULT 0 COMMENT '排序号',",
    "ownerLoginID VARCHAR(32) NULL COMMENT '上传者登录号',",
    "label VARCHAR(32) COMMENT 'label',",
    "memo VARCHAR(200) COMMENT 'memo',",
    "regID VARCHAR(32) COMMENT '注册ID',",
    "regYMDHMS VARCHAR(16) COMMENT '注册年月日',",
    "modifyID VARCHAR(32) COMMENT '修改用户ID',",
    "modifyYMDHMS VARCHAR(16) COMMENT '修改年月日',",
    "delFlag CHAR(1) NOT NULL DEFAULT '0' COMMENT '删除标记'"
    ")  ENGINE=INNODB DEFAULT CHARSET utf8mb4 COLLATE utf8mb4_unicode_ci;"
    ]
    tempStr = "".join(aList)
    sqlStr = tempStr % (tableName)
    rtn = mysqlDB.executeWrite(sqlStr)
    result = chkTableExist(tableName)
    if result:
        pass
        #sqlStr = "CREATE INDEX {1} ON {0}({1}) ".format(tableName, "indexKey")
        #rtn = mysqlDB.executeWrite(sqlStr)
        #sqlStr = "ALTER TABLE {0} auto_increment = {1} ".format(tableName,auto_increment_default_value)
        #rtn = mysqlDB.executeWrite(sqlStr)

    return result


#删除pk_skin表
def drop_pk_skin(tableName):
    result = dropTableGeneral(tableName)
    return result


#pk_skin 删除记录
def delete_pk_skin(tableName,recID):
    result = 0
    sqlStr = f"DELETE FROM {tableName}"
    try:

        sqlStr += " WHERE recID = %s"
        valuesList = [recID] 
        result = mysqlDB.executeWrite(sqlStr,tuple(valuesList))

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_skin 增加记录
def insert_pk_skin(tableName,dataSet):
    result = 0
    try:

        saveSet = {}

        saveSet["skinCode"] = dataSet.get("skinCode", "") 

        saveSet["skinName"] = dataSet.get("skinName", "") 

        try:
            groupID = int(dataSet.get("groupID")) 
        except:
            groupID = 0 
        saveSet["groupID"] = groupID

        saveSet["previewFileID"] = dataSet.get("previewFileID", "") 

        try:
            cardAspect = float(dataSet.get("cardAspect")) 
        except:
            cardAspect = 0 
        saveSet["cardAspect"] = cardAspect

        saveSet["defaultFlag"] = dataSet.get("defaultFlag", "") 

        saveSet["skinStatus"] = dataSet.get("skinStatus", "") 

        try:
            sortOrder = int(dataSet.get("sortOrder")) 
        except:
            sortOrder = 0 
        saveSet["sortOrder"] = sortOrder

        saveSet["ownerLoginID"] = dataSet.get("ownerLoginID", "") 

        saveSet["label"] = dataSet.get("label", "") 

        saveSet["memo"] = dataSet.get("memo", "") 

        saveSet["regID"] = dataSet.get("regID", "") 

        saveSet["regYMDHMS"] = dataSet.get("regYMDHMS", "") 

        saveSet["delFlag"] = dataSet.get("delFlag", "0") 

        result = insertTableGeneral(tableName, saveSet)

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_skin 修改记录
def update_pk_skin(tableName,recID,dataSet):
    result = -2
    try:
        saveSet = {}

        skinCode = dataSet.get("skinCode") 
        if skinCode:
            saveSet["skinCode"] = skinCode

        skinName = dataSet.get("skinName") 
        if skinName:
            saveSet["skinName"] = skinName

        try:
            groupID = int(dataSet.get("groupID")) 
            saveSet["groupID"] = groupID
        except:
            pass

        previewFileID = dataSet.get("previewFileID") 
        if previewFileID:
            saveSet["previewFileID"] = previewFileID

        try:
            cardAspect = float(dataSet.get("cardAspect")) 
            saveSet["cardAspect"] = cardAspect
        except:
            pass

        defaultFlag = dataSet.get("defaultFlag") 
        if defaultFlag:
            saveSet["defaultFlag"] = defaultFlag

        skinStatus = dataSet.get("skinStatus") 
        if skinStatus:
            saveSet["skinStatus"] = skinStatus

        try:
            sortOrder = int(dataSet.get("sortOrder")) 
            saveSet["sortOrder"] = sortOrder
        except:
            pass

        ownerLoginID = dataSet.get("ownerLoginID") 
        if ownerLoginID:
            saveSet["ownerLoginID"] = ownerLoginID

        label = dataSet.get("label") 
        if label:
            saveSet["label"] = label

        memo = dataSet.get("memo") 
        if memo:
            saveSet["memo"] = memo

        modifyID = dataSet.get("modifyID") 
        if modifyID:
            saveSet["modifyID"] = modifyID

        modifyYMDHMS = dataSet.get("modifyYMDHMS") 
        if modifyYMDHMS:
            saveSet["modifyYMDHMS"] = modifyYMDHMS

        delFlag = dataSet.get("delFlag") 
        if delFlag:
            saveSet["delFlag"] = delFlag

        keySqlstr = "recID = %s"
        keyValues = [recID]

        result = updateTableGeneral(tableName, keySqlstr,  keyValues, saveSet)

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_skin end


#pk_skin_asset begin 

def tablename_convertor_pk_skin_asset():
    tableName = "pk_skin_asset"
    tableName = tableName.lower()
    return tableName


def decode_tablename_pk_skin_asset(tableName):
    result = {}
    aList = tableName.split("_")
    
    return result


#创建pk_skin_asset表
def create_pk_skin_asset(tableName):
    aList = ["CREATE TABLE IF NOT EXISTS %s("
    "recID INT AUTO_INCREMENT PRIMARY KEY COMMENT '记录ID',",
    "skinCardKey VARCHAR(80) NOT NULL UNIQUE COMMENT '资源幂等键 skinCode_cardKey',",
    "skinID INT NOT NULL COMMENT '皮肤ID',",
    "groupID INT NOT NULL DEFAULT 0 COMMENT '好友群ID 0为全局内置',",
    "cardKey VARCHAR(16) NOT NULL COMMENT '牌面键 如SA或JOKER_BIG',",
    "fileID VARCHAR(200) NOT NULL COMMENT '图片相对路径',",
    "thumbFileID VARCHAR(200) NULL COMMENT '缩略图相对路径',",
    "width SMALLINT NOT NULL DEFAULT 0 COMMENT '像素宽',",
    "height SMALLINT NOT NULL DEFAULT 0 COMMENT '像素高',",
    "fileSize INT NOT NULL DEFAULT 0 COMMENT '字节数',",
    "sortOrder INT NOT NULL DEFAULT 0 COMMENT '排序号',",
    "label VARCHAR(32) COMMENT 'label',",
    "memo VARCHAR(200) COMMENT 'memo',",
    "regID VARCHAR(32) COMMENT '注册ID',",
    "regYMDHMS VARCHAR(16) COMMENT '注册年月日',",
    "modifyID VARCHAR(32) COMMENT '修改用户ID',",
    "modifyYMDHMS VARCHAR(16) COMMENT '修改年月日',",
    "delFlag CHAR(1) NOT NULL DEFAULT '0' COMMENT '删除标记'"
    ")  ENGINE=INNODB DEFAULT CHARSET utf8mb4 COLLATE utf8mb4_unicode_ci;"
    ]
    tempStr = "".join(aList)
    sqlStr = tempStr % (tableName)
    rtn = mysqlDB.executeWrite(sqlStr)
    result = chkTableExist(tableName)
    if result:
        pass
        #sqlStr = "CREATE INDEX {1} ON {0}({1}) ".format(tableName, "indexKey")
        #rtn = mysqlDB.executeWrite(sqlStr)
        #sqlStr = "ALTER TABLE {0} auto_increment = {1} ".format(tableName,auto_increment_default_value)
        #rtn = mysqlDB.executeWrite(sqlStr)

    return result


#删除pk_skin_asset表
def drop_pk_skin_asset(tableName):
    result = dropTableGeneral(tableName)
    return result


#pk_skin_asset 删除记录
def delete_pk_skin_asset(tableName,recID):
    result = 0
    sqlStr = f"DELETE FROM {tableName}"
    try:

        sqlStr += " WHERE recID = %s"
        valuesList = [recID] 
        result = mysqlDB.executeWrite(sqlStr,tuple(valuesList))

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_skin_asset 增加记录
def insert_pk_skin_asset(tableName,dataSet):
    result = 0
    try:

        saveSet = {}

        saveSet["skinCardKey"] = dataSet.get("skinCardKey", "") 

        try:
            skinID = int(dataSet.get("skinID")) 
        except:
            skinID = 0 
        saveSet["skinID"] = skinID

        try:
            groupID = int(dataSet.get("groupID")) 
        except:
            groupID = 0 
        saveSet["groupID"] = groupID

        saveSet["cardKey"] = dataSet.get("cardKey", "") 

        saveSet["fileID"] = dataSet.get("fileID", "") 

        saveSet["thumbFileID"] = dataSet.get("thumbFileID", "") 

        try:
            width = int(dataSet.get("width")) 
        except:
            width = 0 
        saveSet["width"] = width

        try:
            height = int(dataSet.get("height")) 
        except:
            height = 0 
        saveSet["height"] = height

        try:
            fileSize = int(dataSet.get("fileSize")) 
        except:
            fileSize = 0 
        saveSet["fileSize"] = fileSize

        try:
            sortOrder = int(dataSet.get("sortOrder")) 
        except:
            sortOrder = 0 
        saveSet["sortOrder"] = sortOrder

        saveSet["label"] = dataSet.get("label", "") 

        saveSet["memo"] = dataSet.get("memo", "") 

        saveSet["regID"] = dataSet.get("regID", "") 

        saveSet["regYMDHMS"] = dataSet.get("regYMDHMS", "") 

        saveSet["delFlag"] = dataSet.get("delFlag", "0") 

        result = insertTableGeneral(tableName, saveSet)

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_skin_asset 修改记录
def update_pk_skin_asset(tableName,recID,dataSet):
    result = -2
    try:
        saveSet = {}

        skinCardKey = dataSet.get("skinCardKey") 
        if skinCardKey:
            saveSet["skinCardKey"] = skinCardKey

        try:
            skinID = int(dataSet.get("skinID")) 
            saveSet["skinID"] = skinID
        except:
            pass

        try:
            groupID = int(dataSet.get("groupID")) 
            saveSet["groupID"] = groupID
        except:
            pass

        cardKey = dataSet.get("cardKey") 
        if cardKey:
            saveSet["cardKey"] = cardKey

        fileID = dataSet.get("fileID") 
        if fileID:
            saveSet["fileID"] = fileID

        thumbFileID = dataSet.get("thumbFileID") 
        if thumbFileID:
            saveSet["thumbFileID"] = thumbFileID

        try:
            width = int(dataSet.get("width")) 
            saveSet["width"] = width
        except:
            pass

        try:
            height = int(dataSet.get("height")) 
            saveSet["height"] = height
        except:
            pass

        try:
            fileSize = int(dataSet.get("fileSize")) 
            saveSet["fileSize"] = fileSize
        except:
            pass

        try:
            sortOrder = int(dataSet.get("sortOrder")) 
            saveSet["sortOrder"] = sortOrder
        except:
            pass

        label = dataSet.get("label") 
        if label:
            saveSet["label"] = label

        memo = dataSet.get("memo") 
        if memo:
            saveSet["memo"] = memo

        modifyID = dataSet.get("modifyID") 
        if modifyID:
            saveSet["modifyID"] = modifyID

        modifyYMDHMS = dataSet.get("modifyYMDHMS") 
        if modifyYMDHMS:
            saveSet["modifyYMDHMS"] = modifyYMDHMS

        delFlag = dataSet.get("delFlag") 
        if delFlag:
            saveSet["delFlag"] = delFlag

        keySqlstr = "recID = %s"
        keyValues = [recID]

        result = updateTableGeneral(tableName, keySqlstr,  keyValues, saveSet)

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_skin_asset end


#pk_schema_version begin 

def tablename_convertor_pk_schema_version():
    tableName = "pk_schema_version"
    tableName = tableName.lower()
    return tableName


def decode_tablename_pk_schema_version(tableName):
    result = {}
    aList = tableName.split("_")
    
    return result


#创建pk_schema_version表
def create_pk_schema_version(tableName):
    aList = ["CREATE TABLE IF NOT EXISTS %s("
    "recID INT AUTO_INCREMENT PRIMARY KEY COMMENT '记录ID',",
    "versionCode VARCHAR(32) NOT NULL UNIQUE COMMENT '结构版本号',",
    "`description` VARCHAR(200) NULL COMMENT '变更说明',",
    "appliedYMDHMS VARCHAR(16) NOT NULL COMMENT '执行时间',",
    "label VARCHAR(32) COMMENT 'label',",
    "memo VARCHAR(200) COMMENT 'memo',",
    "regID VARCHAR(32) COMMENT '注册ID',",
    "regYMDHMS VARCHAR(16) COMMENT '注册年月日',",
    "modifyID VARCHAR(32) COMMENT '修改用户ID',",
    "modifyYMDHMS VARCHAR(16) COMMENT '修改年月日',",
    "delFlag CHAR(1) NOT NULL DEFAULT '0' COMMENT '删除标记'"
    ")  ENGINE=INNODB DEFAULT CHARSET utf8mb4 COLLATE utf8mb4_unicode_ci;"
    ]
    tempStr = "".join(aList)
    sqlStr = tempStr % (tableName)
    rtn = mysqlDB.executeWrite(sqlStr)
    result = chkTableExist(tableName)
    if result:
        pass
        #sqlStr = "CREATE INDEX {1} ON {0}({1}) ".format(tableName, "indexKey")
        #rtn = mysqlDB.executeWrite(sqlStr)
        #sqlStr = "ALTER TABLE {0} auto_increment = {1} ".format(tableName,auto_increment_default_value)
        #rtn = mysqlDB.executeWrite(sqlStr)

    return result


#删除pk_schema_version表
def drop_pk_schema_version(tableName):
    result = dropTableGeneral(tableName)
    return result


#pk_schema_version 删除记录
def delete_pk_schema_version(tableName,recID):
    result = 0
    sqlStr = f"DELETE FROM {tableName}"
    try:

        sqlStr += " WHERE recID = %s"
        valuesList = [recID] 
        result = mysqlDB.executeWrite(sqlStr,tuple(valuesList))

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_schema_version 增加记录
def insert_pk_schema_version(tableName,dataSet):
    result = 0
    try:

        saveSet = {}

        saveSet["versionCode"] = dataSet.get("versionCode", "") 

        saveSet["description"] = dataSet.get("description", "") 

        saveSet["appliedYMDHMS"] = dataSet.get("appliedYMDHMS", "") 

        saveSet["label"] = dataSet.get("label", "") 

        saveSet["memo"] = dataSet.get("memo", "") 

        saveSet["regID"] = dataSet.get("regID", "") 

        saveSet["regYMDHMS"] = dataSet.get("regYMDHMS", "") 

        saveSet["delFlag"] = dataSet.get("delFlag", "0") 

        result = insertTableGeneral(tableName, saveSet)

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_schema_version 修改记录
def update_pk_schema_version(tableName,recID,dataSet):
    result = -2
    try:
        saveSet = {}

        versionCode = dataSet.get("versionCode") 
        if versionCode:
            saveSet["versionCode"] = versionCode

        description = dataSet.get("description") 
        if description:
            saveSet["description"] = description

        appliedYMDHMS = dataSet.get("appliedYMDHMS") 
        if appliedYMDHMS:
            saveSet["appliedYMDHMS"] = appliedYMDHMS

        label = dataSet.get("label") 
        if label:
            saveSet["label"] = label

        memo = dataSet.get("memo") 
        if memo:
            saveSet["memo"] = memo

        modifyID = dataSet.get("modifyID") 
        if modifyID:
            saveSet["modifyID"] = modifyID

        modifyYMDHMS = dataSet.get("modifyYMDHMS") 
        if modifyYMDHMS:
            saveSet["modifyYMDHMS"] = modifyYMDHMS

        delFlag = dataSet.get("delFlag") 
        if delFlag:
            saveSet["delFlag"] = delFlag

        keySqlstr = "recID = %s"
        keyValues = [recID]

        result = updateTableGeneral(tableName, keySqlstr,  keyValues, saveSet)

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_schema_version end

#===== auto-generated sections end =====


#===== 手写查询区（S4）：群域与用户偏好 =====
#纪律（01 §6.3 / §7.3）：
#  1) 群域查询一律带 groupID（或经 groupID 关联），禁止「全库扫描后内存过滤」；
#  2) 列表查询必须有 LIMIT（默认 100，调用方按需收敛）；
#  3) 软删由本区统一过滤 delFlag，调用方不再判断；需要「含已删」时显式传 includeDeleted。

def _queryRows(sqlStr, values = ()):
    """手写查询统一出口：参数化执行 + dataFormatConvert，SQL 出错返回 []。

    连接层故障（DBUnavailableError）继续上抛，由业务层映射 DB_UNAVAILABLE；
    其余 SQL 错误只记日志，不让单个查询把接口打成 500。
    """
    result = []
    try:
        rtn = mysqlDB.executeRead(sqlStr, tuple(values))
        if rtn > 0:
            result = list(dataFormatConvert(mysqlDB.fetchAll()))
    except DBUnavailableError:
        raise
    except Exception as e:
        _LOG.error("queryRows failed: %s; sql=%.120s", e, sqlStr)
    return result


def query_pk_group_by_code(groupCode, includeDeleted = False):
    """按 groupCode 取群（幂等键）；不存在返回 {}。includeDeleted=True 时含软删行（建群判重）。"""
    rows = queryTableGeneral(
        PK_GROUP_TABLE,
        condList = [["groupCode", "=", groupCode]],
        order = "create",
        limitNum = 1,
        delFlag = "" if includeDeleted else "0",
    )
    return rows[0] if rows else {}


def query_pk_group_by_id(groupID, includeDeleted = False):
    """按 recID 取群；不存在返回 {}。"""
    groupID = toIntSafe(groupID)
    if groupID <= 0:
        # queryTableGeneral 会跳过 0/空条件值，必须在入口挡住，避免退化成「取第一行」
        return {}
    rows = queryTableGeneral(
        PK_GROUP_TABLE,
        condList = [["recID", "=", groupID]],
        order = "create",
        limitNum = 1,
        delFlag = "" if includeDeleted else "0",
    )
    return rows[0] if rows else {}


def query_pk_group_list_by_login(loginID, limitNum = _DEF_QUERY_LIMIT_MAX):
    """我的好友群：join 成员表取 ACTIVE 成员资格，附 memberRole 与 ACTIVE 成员数。

    SQL 以 loginID 定位成员、再以 groupID 关联群，不依赖内存过滤；
    返回列见 groupService 的 _publicGroupRow（memberCount 由子查询给出）。
    """
    sqlStr = (
        "SELECT g.recID AS recID, g.groupCode AS groupCode, g.groupName AS groupName, "
        "g.ownerLoginID AS ownerLoginID, g.defaultRuleFamilyCode AS defaultRuleFamilyCode, "
        "g.defaultSkinCode AS defaultSkinCode, g.groupStatus AS groupStatus, g.sortOrder AS sortOrder, "
        "m.memberRole AS memberRole, m.memberStatus AS memberStatus, "
        "(SELECT COUNT(*) FROM %s mc WHERE mc.groupID = g.recID "
        "AND mc.memberStatus = 'ACTIVE' AND mc.delFlag = '0') AS memberCount "
        "FROM %s g INNER JOIN %s m ON m.groupID = g.recID "
        "WHERE m.loginID = %%s AND m.memberStatus = 'ACTIVE' AND m.delFlag = '0' "
        "AND g.delFlag = '0' ORDER BY g.sortOrder ASC, g.recID ASC LIMIT %%s"
    ) % (PK_GROUP_MEMBER_TABLE, PK_GROUP_TABLE, PK_GROUP_MEMBER_TABLE)
    return _queryRows(sqlStr, (loginID, clampLimit(limitNum, maxNum = _DEF_QUERY_LIMIT_MAX)))


def query_pk_group_member(groupID, loginID, includeDeleted = False):
    """取群内 ACTIVE 成员行；不存在返回 {}（非成员判定用）。"""
    groupID = toIntSafe(groupID)
    if groupID <= 0 or not loginID:
        return {}
    rows = queryTableGeneral(
        PK_GROUP_MEMBER_TABLE,
        condList = [
            ["groupID", "=", groupID],
            ["loginID", "=", loginID],
            ["memberStatus", "=", "ACTIVE"],
        ],
        order = "create",
        limitNum = 1,
        delFlag = "" if includeDeleted else "0",
    )
    return rows[0] if rows else {}


def query_pk_group_member_any(groupID, loginID):
    """取群内该账号的成员行（含已退出/软删）：重新邀请时复用同一行，避免 groupMemberKey 撞唯一键。"""
    groupID = toIntSafe(groupID)
    if groupID <= 0 or not loginID:
        return {}
    rows = queryTableGeneral(
        PK_GROUP_MEMBER_TABLE,
        condList = [["groupID", "=", groupID], ["loginID", "=", loginID]],
        order = "create",
        limitNum = 1,
        delFlag = "",
    )
    return rows[0] if rows else {}


def query_pk_group_member_list(groupID, limitNum = _DEF_QUERY_LIMIT_MAX):
    """群成员列表：LEFT JOIN USER_BASIC 取昵称与头像，SQL 必带 groupID。"""
    sqlStr = (
        "SELECT m.recID AS recID, m.groupID AS groupID, m.loginID AS loginID, "
        "m.memberRole AS memberRole, m.memberStatus AS memberStatus, "
        "m.joinedYMDHMS AS joinedYMDHMS, u.nickName AS nickName, u.avatarID AS avatarID "
        "FROM %s m LEFT JOIN %s u ON u.loginID = m.loginID "
        "WHERE m.groupID = %%s AND m.delFlag = '0' ORDER BY m.recID ASC LIMIT %%s"
    ) % (PK_GROUP_MEMBER_TABLE, USER_BASIC_TABLE)
    return _queryRows(sqlStr, (toIntSafe(groupID), clampLimit(limitNum, maxNum = _DEF_QUERY_LIMIT_MAX)))


def count_pk_group_members(groupID):
    """群内 ACTIVE 成员数（群列表/详情展示用）。"""
    sqlStr = (
        "SELECT COUNT(*) AS num FROM %s "
        "WHERE groupID = %%s AND memberStatus = 'ACTIVE' AND delFlag = '0'"
    ) % (PK_GROUP_MEMBER_TABLE,)
    rows = _queryRows(sqlStr, (toIntSafe(groupID),))
    return toIntSafe(rows[0].get("num")) if rows else 0


def query_pk_user_pref(loginID):
    """取用户偏好单行（loginID 唯一）；不存在返回 {}。

    pref 是「每人一行」的配置行，不参与软删语义，故不加 delFlag 过滤。
    """
    rows = queryTableGeneral(
        PK_USER_PREF_TABLE,
        condList = [["loginID", "=", loginID]],
        order = "create",
        limitNum = 1,
        delFlag = "",
    )
    return rows[0] if rows else {}


#===== 手写查询区（S4）end =====


#===== 手写查询区（S5）：规则族与规则模板 =====
#纪律（03 §2 / 04 §5）：
#  1) 预置模板 groupID=0，与群模板同表；「可见」= groupID IN (0, 当前群)；
#  2) 模板列表只列 activeFlag='1'，停用与软删由 SQL 过滤，调用方不再判断；
#  3) capabilityJson / configJson 由 dataFormatConvert 统一转对象，读坏 JSON 返回 {}。

_RULE_FAMILY_COLUMNS = (
    "recID, ruleFamilyCode, ruleFamilyName, engineCode, deckSetCode, capabilityJson, "
    "ruleFamilyStatus, sortOrder, memo"
)

_RULE_TEMPLATE_COLUMNS = (
    "recID, templateCode, groupID, ruleFamilyCode, templateName, description, configJson, "
    "presetFlag, ownerLoginID, activeFlag, sortOrder, regYMDHMS, modifyYMDHMS"
)


def query_pk_rule_family_list(limitNum = _DEF_QUERY_LIMIT_MAX):
    """规则族清单：按 sortOrder 升序（03 §2.1 的 10 → 20 → 30）。

    不过滤 DISABLED：族是否可开桌由业务层按 `ruleFamilyStatus` + registry 自检判定，
    库里被停用的族仍要能被列出（04 §5 的 `status` 字段）。
    """
    sqlStr = "SELECT %s FROM %s WHERE delFlag = '0' ORDER BY sortOrder ASC, recID ASC LIMIT %%s" % (
        _RULE_FAMILY_COLUMNS,
        PK_RULE_FAMILY_TABLE,
    )
    return _queryRows(sqlStr, (clampLimit(limitNum, maxNum = _DEF_QUERY_LIMIT_MAX),))


def query_pk_rule_family_by_code(ruleFamilyCode):
    """按 ruleFamilyCode 取族（幂等键）；不存在返回 {}。"""
    code = str(ruleFamilyCode or "").strip()
    if not code:
        return {}
    rows = queryTableGeneral(
        PK_RULE_FAMILY_TABLE,
        condList = [["ruleFamilyCode", "=", code]],
        order = "create",
        limitNum = 1,
    )
    return rows[0] if rows else {}


def query_pk_rule_template_by_id(templateID, includeDeleted = False):
    """按 recID 取模板；不存在返回 {}。includeDeleted=True 时含软删行（复制溯源用）。"""
    templateID = toIntSafe(templateID)
    if templateID <= 0:
        return {}
    rows = queryTableGeneral(
        PK_RULE_TEMPLATE_TABLE,
        condList = [["recID", "=", templateID]],
        order = "create",
        limitNum = 1,
        delFlag = "" if includeDeleted else "0",
    )
    return rows[0] if rows else {}


def query_pk_rule_template_list(groupID, ruleFamilyCode = "", limitNum = _DEF_QUERY_LIMIT_MAX):
    """模板列表：本群自有 + 全局预置（`groupID IN (0, ?)`）、只列启用项（04 §5 #20）。

    排序：预置在前（groupID=0），同组内按 sortOrder，最后按 recID 稳定。
    """
    sqlStr = (
        "SELECT %s FROM %s WHERE groupID IN (0, %%s) AND activeFlag = '1' AND delFlag = '0'"
    ) % (_RULE_TEMPLATE_COLUMNS, PK_RULE_TEMPLATE_TABLE)
    values: list = [toIntSafe(groupID)]
    code = str(ruleFamilyCode or "").strip()
    if code:
        sqlStr += " AND ruleFamilyCode = %s"
        values.append(code)
    sqlStr += " ORDER BY groupID ASC, sortOrder ASC, recID ASC LIMIT %s"
    values.append(clampLimit(limitNum, maxNum = _DEF_QUERY_LIMIT_MAX))
    return _queryRows(sqlStr, tuple(values))


def query_pk_rule_template_next_sort(groupID, ruleFamilyCode):
    """同群同族的模板排序号：取当前最大值 +10（新模板排在最后）。"""
    sqlStr = (
        "SELECT MAX(sortOrder) AS maxSort FROM %s "
        "WHERE groupID = %%s AND ruleFamilyCode = %%s AND delFlag = '0'"
    ) % (PK_RULE_TEMPLATE_TABLE,)
    rows = _queryRows(sqlStr, (toIntSafe(groupID), str(ruleFamilyCode or "").strip()))
    return toIntSafe(rows[0].get("maxSort")) + 10 if rows else 10


#===== 手写查询区（S5）end =====


#===== 手写查询区（S6）：房间、场次中断与聊天 =====
#纪律（01 §6.3 / §7.3）：
#  1) 群大厅查询必带 groupID；唯二例外是「按码取房」（邀请码即凭证）与进程启动时的
#     残留房清理（系统级维护，01 §9.2），后者由 persist.close_stale_rooms 独占调用；
#  2) 列表一律 LIMIT，聊天按 recID 倒序取最近 N 条，不做 OFFSET 深翻页；
#  3) 软删由本区统一过滤 delFlag，调用方不再判断。

_ROOM_COLUMNS = (
    "recID, roomCode, groupID, roomName, hostLoginID, templateID, ruleFamilyCode, "
    "ruleSnapshot, guestAllowFlag, spectateAllowFlag, roomStatus, createdYMDHMS, closedYMDHMS, delFlag"
)

_ROOM_MESSAGE_COLUMNS = "recID, roomID, groupID, loginID, messageKind, content, createdYMDHMS"

_GAME_COLUMNS = (
    "recID, groupID, roomID, ruleFamilyCode, ruleSnapshot, seed, teamStateJson, "
    "gameStatus, startedYMDHMS, endedYMDHMS"
)

# 大厅可见的房间状态（02 §3.7：OPEN=等待/局间，PLAYING=局内，CLOSED 不再列出）
ROOM_VISIBLE_STATUS_LIST = ("OPEN", "PLAYING")


def _statusInClause(statusList):
    """把状态白名单拼成 `IN (%s,%s,...)`；空清单回退到大厅可见状态。"""
    values = [str(item or "").strip().upper() for item in (statusList or ()) if str(item or "").strip()]
    if not values:
        values = list(ROOM_VISIBLE_STATUS_LIST)
    placeholders = ",".join(["%s"] * len(values))
    return f"roomStatus IN ({placeholders})", values


def query_pk_room_by_code(roomCode, includeDeleted = False):
    """按 6 位邀请码取房（幂等键 + 入房唯一例外）；不存在返回 {}。"""
    code = str(roomCode or "").strip()
    if not code:
        return {}
    rows = queryTableGeneral(
        PK_ROOM_TABLE,
        condList = [["roomCode", "=", code]],
        columns = _ROOM_COLUMNS,
        order = "create",
        limitNum = 1,
        delFlag = "" if includeDeleted else "0",
    )
    return rows[0] if rows else {}


def query_pk_room_by_id(roomID, includeDeleted = False):
    """按 recID 取房；不存在返回 {}。"""
    roomID = toIntSafe(roomID)
    if roomID <= 0:
        return {}
    rows = queryTableGeneral(
        PK_ROOM_TABLE,
        condList = [["recID", "=", roomID]],
        columns = _ROOM_COLUMNS,
        order = "create",
        limitNum = 1,
        delFlag = "" if includeDeleted else "0",
    )
    return rows[0] if rows else {}


def query_pk_room_list(groupID, statusList = ROOM_VISIBLE_STATUS_LIST,
                       limitNum = _DEF_QUERY_LIMIT_NUM, beforeID = 0):
    """群大厅房间列表：必带 groupID，recID 倒序（04 §6 #26）。

    `statusList` 默认 `OPEN` / `PLAYING`（02 §3.7）；`beforeID > 0` 时按 recID 深翻页。
    """
    groupID = toIntSafe(groupID)
    if groupID <= 0:
        return []
    statusSql, statusValues = _statusInClause(statusList)
    sqlStr = "SELECT %s FROM %s WHERE groupID = %%s AND %s AND delFlag = '0'" % (
        _ROOM_COLUMNS,
        PK_ROOM_TABLE,
        statusSql,
    )
    values: list = [groupID]
    values.extend(statusValues)
    if toIntSafe(beforeID) > 0:
        sqlStr += " AND recID < %s"
        values.append(toIntSafe(beforeID))
    sqlStr += " ORDER BY recID DESC LIMIT %s"
    values.append(clampLimit(limitNum, maxNum = _DEF_QUERY_LIMIT_MAX))
    return _queryRows(sqlStr, tuple(values))


def query_pk_room_active_by_host(groupID, hostLoginID):
    """同群同房主是否已有未收桌的房（04 §6：重复开桌 → ROOM_PLAYING）；返回 {} 表示可以开。"""
    groupID = toIntSafe(groupID)
    loginID = str(hostLoginID or "").strip()
    if groupID <= 0 or not loginID:
        return {}
    statusSql, statusValues = _statusInClause(ROOM_VISIBLE_STATUS_LIST)
    sqlStr = "SELECT %s FROM %s WHERE groupID = %%s AND hostLoginID = %%s AND %s AND delFlag = '0'" % (
        _ROOM_COLUMNS,
        PK_ROOM_TABLE,
        statusSql,
    )
    values: list = [groupID, loginID]
    values.extend(statusValues)
    sqlStr += " ORDER BY recID DESC LIMIT 1"
    rows = _queryRows(sqlStr, tuple(values))
    return rows[0] if rows else {}


def query_pk_room_active_all(limitNum = 5000):
    """全部未收桌的房（跨群）。仅供 `persist.close_stale_rooms` 做进程启动清理（01 §9.2）。"""
    statusSql, statusValues = _statusInClause(ROOM_VISIBLE_STATUS_LIST)
    sqlStr = "SELECT %s FROM %s WHERE %s AND delFlag = '0' ORDER BY recID ASC LIMIT %%s" % (
        _ROOM_COLUMNS,
        PK_ROOM_TABLE,
        statusSql,
    )
    values: list = list(statusValues)
    values.append(clampLimit(limitNum, default = _DEF_QUERY_LIMIT_MAX, maxNum = 5000))
    return _queryRows(sqlStr, tuple(values))


def update_pk_room_status(roomID, roomStatus, closedYMDHMS = "", operatorLoginID = ""):
    """改房间状态（OPEN/PLAYING/CLOSED）。

    返回影响行数：>=0 表示 SQL 成功（0 行 = 值未变/已关闭，调用方按幂等处理），
    -1 表示 SQL 失败（由调用方映射 DB_WRITE_FAILED）。
    """
    roomID = toIntSafe(roomID)
    status = str(roomStatus or "").strip().upper()
    if roomID <= 0 or not status:
        return -1
    now = misc.getTime()
    sets = ["roomStatus = %s", "modifyID = %s", "modifyYMDHMS = %s"]
    values: list = [status, str(operatorLoginID or ""), now]
    closedAt = str(closedYMDHMS or "").strip()
    if closedAt:
        sets.insert(1, "closedYMDHMS = %s")
        values.insert(1, closedAt)
    sqlStr = "UPDATE %s SET %s WHERE recID = %%s AND delFlag = '0'" % (PK_ROOM_TABLE, ", ".join(sets))
    values.append(roomID)
    try:
        return mysqlDB.executeWrite(sqlStr, tuple(values))
    except DBUnavailableError:
        raise
    except Exception as e:
        _LOG.error("update_pk_room_status failed: %s; room=%s", e, roomID)
        return -1


def query_pk_room_message_list(roomID, limitNum = _DEF_CHAT_QUERY_LIMIT_NUM, beforeID = 0):
    """房间最近聊天：`recID` 倒序 LIMIT（02 §8）；调用方再反转成正序。"""
    roomID = toIntSafe(roomID)
    if roomID <= 0:
        return []
    sqlStr = "SELECT %s FROM %s WHERE roomID = %%s AND delFlag = '0'" % (
        _ROOM_MESSAGE_COLUMNS,
        PK_ROOM_MESSAGE_TABLE,
    )
    values: list = [roomID]
    if toIntSafe(beforeID) > 0:
        sqlStr += " AND recID < %s"
        values.append(toIntSafe(beforeID))
    sqlStr += " ORDER BY recID DESC LIMIT %s"
    values.append(clampLimit(limitNum, maxNum = _DEF_QUERY_LIMIT_MAX))
    return _queryRows(sqlStr, tuple(values))


def query_pk_game_playing_by_room(roomID, limitNum = _DEF_QUERY_LIMIT_MAX):
    """房间内未收口的场次（gameStatus='PLAYING'）：进程重启/收桌时置 ABORTED（01 §9.2）。"""
    roomID = toIntSafe(roomID)
    if roomID <= 0:
        return []
    sqlStr = (
        "SELECT %s FROM %s WHERE roomID = %%s AND gameStatus = 'PLAYING' AND delFlag = '0' "
        "ORDER BY recID ASC LIMIT %%s"
    ) % (_GAME_COLUMNS, PK_GAME_TABLE)
    return _queryRows(sqlStr, (roomID, clampLimit(limitNum, maxNum = _DEF_QUERY_LIMIT_MAX)))


def query_pk_game_current(roomID):
    """房间当前场次（最新一条，未收口优先）；无场次返回 {}（04 §6 #29 的 current_game）。"""
    roomID = toIntSafe(roomID)
    if roomID <= 0:
        return {}
    sqlStr = "SELECT %s FROM %s WHERE roomID = %%s AND delFlag = '0'" % (_GAME_COLUMNS, PK_GAME_TABLE)
    values: list = [roomID]
    sqlStr += " ORDER BY (gameStatus = 'PLAYING') DESC, recID DESC LIMIT 1"
    rows = _queryRows(sqlStr, tuple(values))
    return rows[0] if rows else {}


def update_pk_game_status(gameID, gameStatus, endedYMDHMS = ""):
    """改场次状态（FINISHED/ABORTED）；返回影响行数，-1 表示 SQL 失败。"""
    gameID = toIntSafe(gameID)
    status = str(gameStatus or "").strip().upper()
    if gameID <= 0 or not status:
        return -1
    now = misc.getTime()
    sets = ["gameStatus = %s", "modifyYMDHMS = %s"]
    values: list = [status, now]
    endedAt = str(endedYMDHMS or "").strip()
    if endedAt:
        sets.insert(1, "endedYMDHMS = %s")
        values.insert(1, endedAt)
    sqlStr = "UPDATE %s SET %s WHERE recID = %%s AND delFlag = '0'" % (PK_GAME_TABLE, ", ".join(sets))
    values.append(gameID)
    try:
        return mysqlDB.executeWrite(sqlStr, tuple(values))
    except DBUnavailableError:
        raise
    except Exception as e:
        _LOG.error("update_pk_game_status failed: %s; game=%s", e, gameID)
        return -1


#===== 手写查询区（S6）end =====


#===== 手写查询区（S8）：场次座位累计 =====
#纪律：拱猪一场多局，`pk_game_player.totalScore` 每局结算后覆盖写；按 `gameID`
#一次取全 4 行（座位幂等键 `gameSeatKey`），不写裸 SQL 到 `realtime/persist.py`。

_GAME_PLAYER_COLUMNS = (
    "recID, gameID, groupID, seatNo, loginID, displayName, teamNo, guestFlag, "
    "totalScore, winCount, finalRank, delFlag"
)


def query_pk_game_player_by_game(gameID, limitNum = 8):
    """一场的全部座位行（按座位升序）；无记录返回 []。"""
    gameID = toIntSafe(gameID)
    if gameID <= 0:
        return []
    rows = queryTableGeneral(
        PK_GAME_PLAYER_TABLE,
        condList = [["gameID", "=", gameID]],
        columns = _GAME_PLAYER_COLUMNS,
        order = "create",
        limitNum = limitNum,
        delFlag = "0",
    )
    return sorted(rows, key=lambda row: toIntSafe(row.get("seatNo")))


def update_pk_game_player_score(recID, dataSet):
    """覆盖写座位累计（`totalScore` 可能回到 0，不能走生成函数的真值过滤）。"""
    recID = toIntSafe(recID)
    if recID <= 0:
        return -1
    return updateTableGeneral(PK_GAME_PLAYER_TABLE, "recID = %s", [recID], dict(dataSet))


def update_pk_game_team_state(gameID, teamStateJson):
    """覆盖写 `pk_game.teamStateJson`（跨局累计快照）。"""
    gameID = toIntSafe(gameID)
    if gameID <= 0:
        return -1
    return updateTableGeneral(
        PK_GAME_TABLE,
        "recID = %s",
        [gameID],
        {"teamStateJson": teamStateJson, "modifyYMDHMS": misc.getTime()},
    )


#===== 手写查询区（S8）end =====


#===== 手写查询区（S12）：战绩、统计、排行与回放 =====
#纪律（04 §7、02 §8）：
#  1) 列表一律 `recID < before_id ORDER BY recID DESC LIMIT ?`，不用 OFFSET；
#  2) 「我的场次」按 `pk_game_player.loginID` 命中，**允许跨群**（客队场次也要出现在这里），
#     这是 01 §6.3「群域查询必带 groupID」的显式例外（04 §7 约定）；
#  3) 排行与统计一律 SQL 聚合，禁止「先取场次再逐场查玩家」的 N+1；
#  4) 一页里的局数用相关子查询取（`idx_pkgr_game` 命中，只对已选中的行求值），
#     不把整个 `pk_game_round` 聚合出来再 join。

# 参与统计的场次状态：FINISHED 是正常收口，ABORTED 是收桌中断（无结算行但仍是「我的场次」）
HISTORY_GAME_STATUS_LIST = ("FINISHED", "ABORTED")
_FINISHED_ONLY = ("FINISHED",)

_GAME_ROUND_COLUMNS = (
    "recID, gameID, groupID, roundNo, dealerSeat, levelNo, trumpSuit, winnerTeamNo, "
    "winnerSeat, scoreDeltaJson, detailJson, eventsJson, finishedYMDHMS"
)


def _statusListClause(columnName, statusList):
    """状态白名单 → `column IN (%s,%s)` + 参数列表。"""
    values = [str(item or "").strip().upper() for item in (statusList or ()) if str(item or "").strip()]
    placeholders = ",".join(["%s"] * len(values))
    return f"{columnName} IN ({placeholders})", values


def query_pk_game_list_by_login(loginID, limitNum = _DEF_GAME_QUERY_LIMIT_NUM, beforeID = 0, groupID = 0):
    """我的场次（04 §7 #33）：跨群、含客队场次，`recID` 倒序深翻页。

    `groupID > 0` 时只取该群内的场次（仍只取本人参与的，客队身份照样能看自己的场次）；
    `groupID = 0` 表示不限群（默认，跨群列表）。
    """
    loginID = str(loginID or "").strip()
    if not loginID:
        return []
    statusSql, statusValues = _statusListClause("g.gameStatus", HISTORY_GAME_STATUS_LIST)
    sqlStr = (
        "SELECT g.recID AS recID, g.groupID AS groupID, g.ruleFamilyCode AS ruleFamilyCode, "
        "g.gameStatus AS gameStatus, g.startedYMDHMS AS startedYMDHMS, g.endedYMDHMS AS endedYMDHMS, "
        "r.roomCode AS roomCode, gr.groupCode AS groupCode, gr.groupName AS groupName, "
        "p.seatNo AS mySeatNo, p.teamNo AS myTeamNo, p.guestFlag AS myGuestFlag, "
        "p.totalScore AS myTotalScore, p.winCount AS myWinCount, p.finalRank AS myFinalRank, "
        "(SELECT COUNT(*) FROM %s rd WHERE rd.gameID = g.recID AND rd.delFlag = '0') AS roundCount, "
        "(SELECT COUNT(*) FROM %s pp WHERE pp.gameID = g.recID AND pp.delFlag = '0') AS playerCount "
        "FROM %s p INNER JOIN %s g ON g.recID = p.gameID AND g.delFlag = '0' "
        "LEFT JOIN %s r ON r.recID = g.roomID "
        "LEFT JOIN %s gr ON gr.recID = g.groupID "
        "WHERE p.loginID = %%s AND p.delFlag = '0' AND %s"
    ) % (
        PK_GAME_ROUND_TABLE,
        PK_GAME_PLAYER_TABLE,
        PK_GAME_PLAYER_TABLE,
        PK_GAME_TABLE,
        PK_ROOM_TABLE,
        PK_GROUP_TABLE,
        statusSql,
    )
    values: list = [loginID]
    values.extend(statusValues)
    if toIntSafe(groupID) > 0:
        sqlStr += " AND g.groupID = %s"
        values.append(toIntSafe(groupID))
    if toIntSafe(beforeID) > 0:
        sqlStr += " AND g.recID < %s"
        values.append(toIntSafe(beforeID))
    sqlStr += " ORDER BY g.recID DESC LIMIT %s"
    values.append(clampLimit(limitNum, default = _DEF_GAME_QUERY_LIMIT_NUM, maxNum = _DEF_QUERY_LIMIT_MAX))
    return _queryRows(sqlStr, tuple(values))


def query_pk_group_game_list(groupID, loginID = "", limitNum = _DEF_GAME_QUERY_LIMIT_NUM, beforeID = 0):
    """本群场次（04 §7 #33 `scope=group`）：必带 groupID；`loginID` 只用于标出「我参与过」。

    客队不参与本查询的筛选（他们不是群成员，`scope=group` 直接被权限层挡掉），
    但客队上过的牌桌仍算本群场次——场次归属看 `pk_game.groupID`，不看参与者身份。
    """
    groupID = toIntSafe(groupID)
    if groupID <= 0:
        return []
    statusSql, statusValues = _statusListClause("g.gameStatus", HISTORY_GAME_STATUS_LIST)
    sqlStr = (
        "SELECT g.recID AS recID, g.groupID AS groupID, g.ruleFamilyCode AS ruleFamilyCode, "
        "g.gameStatus AS gameStatus, g.startedYMDHMS AS startedYMDHMS, g.endedYMDHMS AS endedYMDHMS, "
        "r.roomCode AS roomCode, gr.groupCode AS groupCode, gr.groupName AS groupName, "
        "me.seatNo AS mySeatNo, me.teamNo AS myTeamNo, me.guestFlag AS myGuestFlag, "
        "me.totalScore AS myTotalScore, me.winCount AS myWinCount, me.finalRank AS myFinalRank, "
        "(SELECT COUNT(*) FROM %s rd WHERE rd.gameID = g.recID AND rd.delFlag = '0') AS roundCount, "
        "(SELECT COUNT(*) FROM %s pp WHERE pp.gameID = g.recID AND pp.delFlag = '0') AS playerCount "
        "FROM %s g LEFT JOIN %s r ON r.recID = g.roomID "
        "LEFT JOIN %s gr ON gr.recID = g.groupID "
        "LEFT JOIN %s me ON me.gameID = g.recID AND me.loginID = %%s AND me.delFlag = '0' "
        "WHERE g.groupID = %%s AND g.delFlag = '0' AND %s"
    ) % (
        PK_GAME_ROUND_TABLE,
        PK_GAME_PLAYER_TABLE,
        PK_GAME_TABLE,
        PK_ROOM_TABLE,
        PK_GROUP_TABLE,
        PK_GAME_PLAYER_TABLE,
        statusSql,
    )
    values: list = [str(loginID or "").strip(), groupID]
    values.extend(statusValues)
    if toIntSafe(beforeID) > 0:
        sqlStr += " AND g.recID < %s"
        values.append(toIntSafe(beforeID))
    sqlStr += " ORDER BY g.recID DESC LIMIT %s"
    values.append(clampLimit(limitNum, default = _DEF_GAME_QUERY_LIMIT_NUM, maxNum = _DEF_QUERY_LIMIT_MAX))
    return _queryRows(sqlStr, tuple(values))


def query_pk_game_by_id(gameID, includeDeleted = False):
    """按 recID 取场次（含 ruleSnapshot / seed）；不存在返回 {}。"""
    gameID = toIntSafe(gameID)
    if gameID <= 0:
        return {}
    rows = queryTableGeneral(
        PK_GAME_TABLE,
        condList = [["recID", "=", gameID]],
        columns = _GAME_COLUMNS + ", delFlag",
        order = "create",
        limitNum = 1,
        delFlag = "" if includeDeleted else "0",
    )
    return rows[0] if rows else {}


def query_pk_game_round_list(gameID, limitNum = _DEF_QUERY_LIMIT_MAX):
    """一场的全部局（按局号升序）；`eventsJson` 一并取出供详情拼回放游标。"""
    gameID = toIntSafe(gameID)
    if gameID <= 0:
        return []
    sqlStr = "SELECT %s FROM %s WHERE gameID = %%s AND delFlag = '0' ORDER BY roundNo ASC LIMIT %%s" % (
        _GAME_ROUND_COLUMNS,
        PK_GAME_ROUND_TABLE,
    )
    return _queryRows(sqlStr, (gameID, clampLimit(limitNum, maxNum = _DEF_QUERY_LIMIT_MAX)))


def query_pk_game_round_by_no(gameID, roundNo):
    """按 `(gameID, roundNo)` 取单局（`roundKey` 幂等键）；不存在返回 {}。"""
    gameID = toIntSafe(gameID)
    roundNo = toIntSafe(roundNo)
    if gameID <= 0 or roundNo <= 0:
        return {}
    sqlStr = "SELECT %s FROM %s WHERE gameID = %%s AND roundNo = %%s AND delFlag = '0' LIMIT 1" % (
        _GAME_ROUND_COLUMNS,
        PK_GAME_ROUND_TABLE,
    )
    rows = _queryRows(sqlStr, (gameID, roundNo))
    return rows[0] if rows else {}


def query_pk_history_my_stats(loginID):
    """我的统计（04 §7 #36）：按玩法族聚合场次、胜场、累计分与最近一次获胜时间。

    只统计 FINISHED（ABORTED 没有结算行，计进去会让胜率分母失真）；
    `wins` 取 `finalRank = 1`（三族 session.ranking 的第 1 名口径，拱猪为分最高者）。
    """
    loginID = str(loginID or "").strip()
    if not loginID:
        return []
    statusSql, statusValues = _statusListClause("g.gameStatus", _FINISHED_ONLY)
    sqlStr = (
        "SELECT g.ruleFamilyCode AS ruleFamilyCode, COUNT(*) AS games, "
        "SUM(p.finalRank = 1) AS wins, SUM(p.totalScore) AS totalScore, "
        "SUM(p.winCount) AS winCount, "
        "MAX(CASE WHEN p.finalRank = 1 THEN COALESCE(NULLIF(g.endedYMDHMS, ''), g.startedYMDHMS) END) AS recentWinAt "
        "FROM %s p INNER JOIN %s g ON g.recID = p.gameID AND g.delFlag = '0' "
        "WHERE p.loginID = %%s AND p.delFlag = '0' AND %s "
        "GROUP BY g.ruleFamilyCode ORDER BY games DESC, g.ruleFamilyCode ASC"
    ) % (PK_GAME_PLAYER_TABLE, PK_GAME_TABLE, statusSql)
    values: list = [loginID]
    values.extend(statusValues)
    return _queryRows(sqlStr, tuple(values))


def count_pk_group_finished_games(groupID):
    """本群已收口场次数（大厅统计条的 `group_games`）。"""
    groupID = toIntSafe(groupID)
    if groupID <= 0:
        return 0
    statusSql, statusValues = _statusListClause("gameStatus", _FINISHED_ONLY)
    sqlStr = "SELECT COUNT(*) AS num FROM %s WHERE groupID = %%s AND %s AND delFlag = '0'" % (
        PK_GAME_TABLE,
        statusSql,
    )
    values: list = [groupID]
    values.extend(statusValues)
    rows = _queryRows(sqlStr, tuple(values))
    return toIntSafe(rows[0].get("num")) if rows else 0


def query_pk_group_family_stats(groupID):
    """本群各玩法族的已收口场次数（排行选口径用，一次查询）。"""
    groupID = toIntSafe(groupID)
    if groupID <= 0:
        return []
    statusSql, statusValues = _statusListClause("g.gameStatus", _FINISHED_ONLY)
    sqlStr = (
        "SELECT g.ruleFamilyCode AS ruleFamilyCode, COUNT(*) AS games "
        "FROM %s g INNER JOIN %s p ON p.gameID = g.recID AND p.delFlag = '0' "
        "WHERE g.groupID = %%s AND g.delFlag = '0' AND %s "
        "GROUP BY g.ruleFamilyCode ORDER BY games DESC, g.ruleFamilyCode ASC"
    ) % (PK_GAME_TABLE, PK_GAME_PLAYER_TABLE, statusSql)
    values: list = [groupID]
    values.extend(statusValues)
    return _queryRows(sqlStr, tuple(values))


def query_pk_group_ranking(groupID, ruleFamilyCode, orderMode = "winrate", limitNum = _DEF_GAME_QUERY_LIMIT_NUM):
    """群排行（04 §7 #37）：单条聚合 SQL，客队与已退出成员都不进榜。

    过滤口径：
      - `p.groupID = ?`：只算本群场次；
      - `p.guestFlag = '0'`：客队场次与客队玩家都不计入；
      - `m.memberStatus = 'ACTIVE'`：非现任成员（已退出）不出现在榜上；
      - `g.gameStatus = 'FINISHED'`：中断场次不参与胜率。
    排序口径（04 §7 约定，接口不暴露排序参数）：
      - `points`（拱猪）：累计分降序，分高者优（07 §2.11）；
      - `winrate`（升级(双扣)/掼蛋）：场次胜率降序 → 总级数降序。
    """
    groupID = toIntSafe(groupID)
    code = str(ruleFamilyCode or "").strip()
    if groupID <= 0 or not code:
        return []
    if str(orderMode or "").strip() == "points":
        orderSql = "stats.totalScore DESC, stats.games DESC, stats.loginID ASC"
    else:
        orderSql = "stats.winRate DESC, stats.totalScore DESC, stats.games DESC, stats.loginID ASC"
    sqlStr = (
        "SELECT stats.loginID AS loginID, stats.displayName AS displayName, stats.games AS games, "
        "stats.wins AS wins, stats.totalScore AS totalScore, stats.winCount AS winCount, stats.winRate AS winRate "
        "FROM ("
        "SELECT p.loginID AS loginID, MAX(p.displayName) AS displayName, COUNT(*) AS games, "
        "SUM(p.finalRank = 1) AS wins, SUM(p.totalScore) AS totalScore, SUM(p.winCount) AS winCount, "
        "(SUM(p.finalRank = 1) / COUNT(*)) AS winRate "
        "FROM %s p INNER JOIN %s g ON g.recID = p.gameID AND g.delFlag = '0' "
        "INNER JOIN %s m ON m.groupID = p.groupID AND m.loginID = p.loginID "
        "AND m.memberStatus = 'ACTIVE' AND m.delFlag = '0' "
        "WHERE p.groupID = %%s AND p.guestFlag = '0' AND p.delFlag = '0' "
        "AND g.gameStatus = 'FINISHED' AND g.ruleFamilyCode = %%s "
        "GROUP BY p.loginID"
        ") stats ORDER BY %s LIMIT %%s"
    ) % (PK_GAME_PLAYER_TABLE, PK_GAME_TABLE, PK_GROUP_MEMBER_TABLE, orderSql)
    limit = clampLimit(limitNum, default = _DEF_GAME_QUERY_LIMIT_NUM, maxNum = _DEF_QUERY_LIMIT_MAX)
    values: list = [groupID, code, limit]
    return _queryRows(sqlStr, tuple(values))


#===== 手写查询区（S13）：皮肤与牌面资源 =====
#纪律同 S4/S12：按 groupID 过滤、列表带 LIMIT、软删在本区统一过滤。
#一期只有内置皮肤（groupID=0），群自定义列结构已留好但不开放上传（05 §5.5）。

_SKIN_COLUMNS = (
    "recID,skinCode,skinName,groupID,previewFileID,cardAspect,defaultFlag,"
    "skinStatus,sortOrder,ownerLoginID,modifyYMDHMS"
)
_SKIN_ASSET_COLUMNS = (
    "recID,skinID,groupID,cardKey,fileID,width,height,fileSize,sortOrder"
)


def query_pk_skin_by_code(skinCode, includeDeleted = False):
    """按 skinCode 取皮肤（幂等键）；不存在返回 {}。"""
    code = str(skinCode or "").strip()
    if not code:
        return {}
    rows = queryTableGeneral(
        PK_SKIN_TABLE,
        condList = [["skinCode", "=", code]],
        order = "create",
        limitNum = 1,
        delFlag = "" if includeDeleted else "0",
    )
    return rows[0] if rows else {}


def query_pk_skin_list(groupID, limitNum = _DEF_QUERY_LIMIT_MAX):
    """本群可见皮肤：全局内置（groupID=0）+ 本群自定义，只列 ENABLED（02 §4）。"""
    sqlStr = (
        "SELECT %s FROM %s WHERE groupID IN (0, %%s) AND skinStatus = 'ENABLED' AND delFlag = '0' "
        "ORDER BY groupID ASC, sortOrder ASC, recID ASC LIMIT %%s"
    ) % (_SKIN_COLUMNS, PK_SKIN_TABLE)
    return _queryRows(
        sqlStr,
        (toIntSafe(groupID), clampLimit(limitNum, maxNum = _DEF_QUERY_LIMIT_MAX)),
    )


def query_pk_skin_asset_list(skinID, limitNum = _DEF_QUERY_LIMIT_MAX):
    """按皮肤取资源行（delFlag='0'），按 sortOrder 排序（02 §4）。"""
    skinID = toIntSafe(skinID)
    if skinID <= 0:
        # 同 query_pk_group_by_id：入口挡住 0，避免退化成「取全部皮肤的资源」
        return []
    sqlStr = (
        "SELECT %s FROM %s WHERE skinID = %%s AND delFlag = '0' "
        "ORDER BY sortOrder ASC, recID ASC LIMIT %%s"
    ) % (_SKIN_ASSET_COLUMNS, PK_SKIN_ASSET_TABLE)
    return _queryRows(
        sqlStr,
        (skinID, clampLimit(limitNum, maxNum = _DEF_QUERY_LIMIT_MAX)),
    )


#===== 手写查询区（S13）end =====
