#! /usr/bin/env python3
#encoding: utf-8

#Filename: auto_generated/auto_gen_code_pk_game_round.py
#Author: Steven Lian's team
#E-mail: steven.lian@gmail.com
#Date: 2026-12-12 
#Description: auto_generated/auto_gen_code_pk_game_round.py 服务接口


#mysqlCommon code begin 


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


#pk_game_round 查询记录
def query_pk_game_round(tableName,recID = "0", delFlag = "0", mode = "full",limitNum = comGD._DEF_MAX_QUERY_LIMIT_NUM):
    result = []
    columns = "*"
    valuesList = []
    sqlStr = f"SELECT {columns} FROM {tableName}"

    try:

        try:
            recID = int(recID)
        except:
            recID = 0

        if recID > 0:
            sqlStr =  sqlStr + " WHERE recID = %s" 
            valuesList = [recID]  

        #if limitNum > 0:
            #sqlStr += " LIMIT {0}".format(limitNum)

        rtn = mysqlDB.executeRead(sqlStr, tuple(valuesList))
        if rtn > 0:
            dataList = mysqlDB.fetchAll()
            dataList = dataFormatConvert(dataList)
            result = list(dataList)

    except Exception as e:
        traceMsg = traceback.format_exc().strip("")
        errMsg = f"{e},{traceMsg}"
        # if _DEBUG:
            # _LOG.error(f"{errMsg}")

    return result


#pk_game_round end 


#mysqlCommon code end 



#http interface code begin 


#Server REST增加代码
def funcGameroundAdd(CMD,dataSet,sessionIDSet):
    result = {}
    errCode = "B0"
    rtnCMD = CMD
    rtnField = ""
    rtnData = {}

    dataValidFlag = True #数据是否有效的标志
    rtnErrMsgList = [] #数据错误原因

    try:
        lang = dataSet.get("lang", comGD._DEF_DEFAULT_LANGUAGE)
        msgKey = "applicationMsgKey"
        openID = sessionIDSet.get("openID", "")
        roleName = sessionIDSet.get("roleName", "")
        tempUserID = sessionIDSet.get("loginID", "")

        if tempUserID != "":
            loginID = tempUserID
            #权限检查

            if errCode == "B0": #
                #data validation check
                dataValidFlag = True
                if dataValidFlag:
                    saveSet = {}
                    saveSet["roundKey"] = dataSet.get("roundKey", "") 
                    saveSet["gameID"] = dataSet.get("gameID", "") 
                    saveSet["groupID"] = dataSet.get("groupID", "") 
                    saveSet["roundNo"] = dataSet.get("roundNo", "") 
                    saveSet["dealerSeat"] = dataSet.get("dealerSeat", "") 
                    saveSet["levelNo"] = dataSet.get("levelNo", "") 
                    saveSet["trumpSuit"] = dataSet.get("trumpSuit", "") 
                    saveSet["winnerTeamNo"] = dataSet.get("winnerTeamNo", "") 
                    saveSet["winnerSeat"] = dataSet.get("winnerSeat", "") 
                    saveSet["scoreDeltaJson"] = dataSet.get("scoreDeltaJson", "") 
                    saveSet["detailJson"] = dataSet.get("detailJson", "") 
                    saveSet["eventsJson"] = dataSet.get("eventsJson", "") 
                    saveSet["finishedYMDHMS"] = dataSet.get("finishedYMDHMS", "") 
                    saveSet["label"] = dataSet.get("label", "") 
                    saveSet["memo"] = dataSet.get("memo", "") 
                    saveSet["delFlag"] = dataSet.get("delFlag", "0") 
                    saveSet["regID"] = loginID
                    saveSet["regYMDHMS"] = misc.getTime()

                    tableName = comMysql.tablename_convertor_pk_game_round()
                    recID = comMysql.insert_pk_game_round(tableName,saveSet)
                    rtnData["recID"] = str(recID)

                    if recID <= 0:
                        #记录添加失败
                        errCode = "CG"
                        _LOG.warning(f"rtn:{recID},saveSet:{saveSet}")
                    else:
                        if _DEBUG:
                            pass
                            _LOG.info(f"D: recID:{recID}")

                    result = rtnData

                else:
                    #data invalid
                    errCode = "BA"

        else:
            errCode = "B8"

        rtnCMD = CMD
        rtnSet = comFC.rtnMSG(errCode,rtnField, lang, msgKey)
        result["CMD"] = rtnCMD
        result["msgKey"] = msgKey
        result["MSG"] = rtnSet["MSG"]
        result["errCode"] = errCode
        result["MSG"]["content"] += ";"+";".join(rtnErrMsgList)

    except Exception as e:
        errMsg = f"PID: {_processorPID},CMD:{CMD},errMsg:{str(e)}"
        _LOG.error(f"{errMsg}, {traceback.format_exc()}")

        rtnSet = comFC.rtnMSG("ERR_GENERAL", "ERR_GENERAL", "")
        result = rtnSet

    return result


#Server REST删除代码
def funcGameroundDel(CMD,dataSet,sessionIDSet):
    result = {}
    errCode = "B0"
    rtnCMD = CMD
    rtnField = ""
    rtnData = {}

    dataValidFlag = True #数据是否有效的标志
    rtnErrMsgList = [] #数据错误原因

    try:

        lang = dataSet.get("lang", comGD._DEF_DEFAULT_LANGUAGE)
        msgKey = "applicationMsgKey"
        openID = sessionIDSet.get("openID", "")
        roleName = sessionIDSet.get("roleName", "")
        tempUserID = sessionIDSet.get("loginID", "")

        if tempUserID != "":
            loginID = tempUserID
            #权限检查

            if errCode == "B0": #
                recID = dataSet.get("recID", "")
                tableName = comMysql.tablename_convertor_pk_game_round()
                currDataList = comMysql.query_pk_game_round(tableName,recID)
                if len(currDataList) == 1:
                    saveSet = {}
                    saveSet["modifyID"] = loginID
                    saveSet["modifyYMDHMS"] = misc.getTime()
                    #saveSet["delFlag"] = "1"

                    rtn = comMysql.delete_pk_game_round(tableName,recID)
                    rtnData["rtn"] = str(rtn)

                    if _DEBUG:
                        _LOG.info(f"D: rtn:{rtn}")

                    result = rtnData

                else:
                    errCode = "CB"

        else:
            errCode = "B8"

        rtnCMD = CMD
        rtnSet = comFC.rtnMSG(errCode,rtnField, lang, msgKey)
        result["CMD"] = rtnCMD
        result["msgKey"] = msgKey
        result["MSG"] = rtnSet["MSG"]
        result["errCode"] = errCode
        result["MSG"]["content"] += ";"+";".join(rtnErrMsgList)

    except Exception as e:
        errMsg = f"PID: {_processorPID},CMD:{CMD},errMsg:{str(e)}"
        _LOG.error(f"{errMsg}, {traceback.format_exc()}")

        rtnSet = comFC.rtnMSG("ERR_GENERAL", "ERR_GENERAL", "")
        result = rtnSet

    return result


#Server REST修改代码
def funcGameroundModify(CMD,dataSet,sessionIDSet):
    result = {}
    errCode = "B0"
    rtnCMD = CMD
    rtnField = ""
    rtnData = {}

    dataValidFlag = True #数据是否有效的标志
    rtnErrMsgList = [] #数据错误原因

    try:

        lang = dataSet.get("lang", comGD._DEF_DEFAULT_LANGUAGE)
        msgKey = "applicationMsgKey"
        openID = sessionIDSet.get("openID", "")
        roleName = sessionIDSet.get("roleName", "")
        tempUserID = sessionIDSet.get("loginID", "")

        if tempUserID != "":
            loginID = tempUserID

            #权限检查/功能检测

            if errCode == "B0": #
                #data validation check
                dataValidFlag = True

                roundKey = dataSet.get("roundKey") 
                gameID = dataSet.get("gameID") 
                groupID = dataSet.get("groupID") 
                roundNo = dataSet.get("roundNo") 
                dealerSeat = dataSet.get("dealerSeat") 
                levelNo = dataSet.get("levelNo") 
                trumpSuit = dataSet.get("trumpSuit") 
                winnerTeamNo = dataSet.get("winnerTeamNo") 
                winnerSeat = dataSet.get("winnerSeat") 
                scoreDeltaJson = dataSet.get("scoreDeltaJson") 
                detailJson = dataSet.get("detailJson") 
                eventsJson = dataSet.get("eventsJson") 
                finishedYMDHMS = dataSet.get("finishedYMDHMS") 
                label = dataSet.get("label") 
                memo = dataSet.get("memo") 
                delFlag = dataSet.get("delFlag") 
                #data valid 检查

                if dataValidFlag:
                    #当前记录获取
                    recID = dataSet.get("recID", "")

                    tableName = comMysql.tablename_convertor_pk_game_round()
                    currDataList = comMysql.query_pk_game_round(tableName,recID)

                    if len(currDataList) == 1:
                        currDataSet = currDataList[0]

                        #权限或其他检查
                        if errCode == "B0": #

                            saveSet = {}

                            if roundKey != currDataSet.get("roundKey") and roundKey:
                                saveSet["roundKey"] = roundKey

                            if gameID != currDataSet.get("gameID") and gameID != None:
                                saveSet["gameID"] = gameID

                            if groupID != currDataSet.get("groupID") and groupID != None:
                                saveSet["groupID"] = groupID

                            if roundNo != currDataSet.get("roundNo") and roundNo != None:
                                saveSet["roundNo"] = roundNo

                            if dealerSeat != currDataSet.get("dealerSeat") and dealerSeat != None:
                                saveSet["dealerSeat"] = dealerSeat

                            if levelNo != currDataSet.get("levelNo") and levelNo != None:
                                saveSet["levelNo"] = levelNo

                            if trumpSuit != currDataSet.get("trumpSuit") and trumpSuit:
                                saveSet["trumpSuit"] = trumpSuit

                            if winnerTeamNo != currDataSet.get("winnerTeamNo") and winnerTeamNo != None:
                                saveSet["winnerTeamNo"] = winnerTeamNo

                            if winnerSeat != currDataSet.get("winnerSeat") and winnerSeat != None:
                                saveSet["winnerSeat"] = winnerSeat

                            if scoreDeltaJson != currDataSet.get("scoreDeltaJson") and scoreDeltaJson:
                                saveSet["scoreDeltaJson"] = scoreDeltaJson

                            if detailJson != currDataSet.get("detailJson") and detailJson:
                                saveSet["detailJson"] = detailJson

                            if eventsJson != currDataSet.get("eventsJson") and eventsJson:
                                saveSet["eventsJson"] = eventsJson

                            if finishedYMDHMS != currDataSet.get("finishedYMDHMS") and finishedYMDHMS:
                                saveSet["finishedYMDHMS"] = finishedYMDHMS

                            if label != currDataSet.get("label") and label:
                                saveSet["label"] = label

                            if memo != currDataSet.get("memo") and memo:
                                saveSet["memo"] = memo

                            if delFlag != currDataSet.get("delFlag") and delFlag:
                                saveSet["delFlag"] = delFlag

                            if saveSet:
                                #saveSet["delFlag"] = "0"
                                saveSet["modifyID"] = loginID
                                saveSet["modifyYMDHMS"] = misc.getTime()

                                #保存数据
                                tableName = comMysql.tablename_convertor_pk_game_round()
                                rtn = comMysql.update_pk_game_round(tableName,recID,saveSet)
                                rtnData["rtn"] = str(rtn)

                                if rtn < 0:
                                    _LOG.warning(f"D: rtn:{rtn},saveSet:{saveSet}")
                                else:
                                    if _DEBUG:
                                        pass
                                        _LOG.info(f"D: rtn:{rtn}")

                                result = rtnData

                        else:
                            #BT
                            errCode = "BT"

                    else:
                        #CB
                        errCode = "CB"

                else:
                    #data invalid
                    errCode = "BA"

        else:
            errCode = "B8"

        rtnCMD = CMD
        rtnSet = comFC.rtnMSG(errCode,rtnField, lang, msgKey)
        result["CMD"] = rtnCMD
        result["msgKey"] = msgKey
        result["MSG"] = rtnSet["MSG"]
        result["errCode"] = errCode
        result["MSG"]["content"] += ";"+";".join(rtnErrMsgList)

    except Exception as e:
        errMsg = f"PID: {_processorPID},CMD:{CMD},errMsg:{str(e)}"
        _LOG.error(f"{errMsg}, {traceback.format_exc()}")

        rtnSet = comFC.rtnMSG("ERR_GENERAL", "ERR_GENERAL", "")
        result = rtnSet

    return result


#Server REST查询代码
def funcGameroundQry(CMD,dataSet,sessionIDSet):
    result = {}
    errCode = "B0"
    rtnCMD = CMD
    rtnField = ""
    rtnData = {}

    dataValidFlag = True #数据是否有效的标志
    rtnErrMsgList = [] #数据错误原因

    try:

        lang = dataSet.get("lang", comGD._DEF_DEFAULT_LANGUAGE)
        msgKey = "applicationMsgKey"
        openID = sessionIDSet.get("openID", "")
        roleName = sessionIDSet.get("roleName", "")
        tempUserID = sessionIDSet.get("loginID", "")

        if tempUserID != "":
            loginID = tempUserID

            #权限检查

            if errCode == "B0": #
                #获取查询输入参数
                recID = dataSet.get("recID", "")

                #houseID = dataSet.get("houseID", "")

                forceFlashFlag = dataSet.get("forceFlashFlag",comGD._CONST_NO) #是否强制查询(刷新)标记

                searchOption = dataSet.get("searchOption")

                mode = dataSet.get("mode", "full")

                #limitNum = dataSet.get("limitNum",0)

                #权限检查/功能检测

                rightCheckFlag = True

                if rightCheckFlag:

                    #生成indexKey
                    indexKeyDataSet = {} #查询生成index的因素
                    if recID:
                        indexKeyDataSet["recID"] = recID
                    if searchOption:
                        indexKeyDataSet["searchOption"] = searchOption
                    if mode:
                        indexKeyDataSet["mode"] = mode

                    #if limitNum:
                        #indexKeyDataSet["limitNum"] = limitNum

                    sessionID = sessionIDSet.get("sessionID", "")
                    indexKey = genBufferIndexKey(CMD, sessionID, indexKeyDataSet) 
                    beginNum = int(dataSet.get("beginNum", comGD._DEF_BUFFER_DATA_BEGIN_NUM)) 
                    endNum = int(dataSet.get("endNum", comGD._DEF_BUFFER_DATA_END_NUM)) 

                    #判断数据是否在缓冲区:
                    if not(useQueryBufferFlag and chkBufferExist(indexKey)) or forceFlashFlag == comGD._CONST_YES:

                        if searchOption:
                            currDataList = []
                            tableName = comMysql.tablename_convertor_pk_game_round()
                            allDataList = comMysql.query_pk_game_round(tableName,mode = mode)
                            allowList = ["description", "label"] #筛选字段
                            serachResultSet = comFC.handleSearchOption(searchOption,allowList, allDataList)
                            if serachResultSet["rtn"] == "B0":
                                currDataList = serachResultSet.get("data", [])
                        else:
                            if recID:
                                tableName = comMysql.tablename_convertor_pk_game_round()
                                currDataList = comMysql.query_pk_game_round(tableName,recID,mode = mode)
                            else:
                                tableName = comMysql.tablename_convertor_pk_game_round()
                                currDataList = comMysql.query_pk_game_round(tableName)

                        dataList = []

                        for currDataSet in currDataList:
                            aSet = {}

                            #需要把文件转移到public domain
                            #appendixFileID00 =  currDataSet.get("appendixFileID00", "")
                            #appendixFileID00 = getTempLocation(appendixFileID00, privateFlag = True)

                            #if mode == "full":
                                #aSet["houseID"] = currDataSet.get("houseID", "")

                            aSet["recID"] = currDataSet.get("recID","")
                            aSet["roundKey"] = currDataSet.get("roundKey","")
                            aSet["gameID"] = currDataSet.get("gameID","")
                            aSet["groupID"] = currDataSet.get("groupID","")
                            aSet["roundNo"] = currDataSet.get("roundNo","")
                            aSet["dealerSeat"] = currDataSet.get("dealerSeat","")
                            aSet["levelNo"] = currDataSet.get("levelNo","")
                            aSet["trumpSuit"] = currDataSet.get("trumpSuit","")
                            aSet["winnerTeamNo"] = currDataSet.get("winnerTeamNo","")
                            aSet["winnerSeat"] = currDataSet.get("winnerSeat","")
                            aSet["scoreDeltaJson"] = currDataSet.get("scoreDeltaJson","")
                            aSet["detailJson"] = currDataSet.get("detailJson","")
                            aSet["eventsJson"] = currDataSet.get("eventsJson","")
                            aSet["finishedYMDHMS"] = currDataSet.get("finishedYMDHMS","")
                            aSet["label"] = currDataSet.get("label","")
                            aSet["memo"] = currDataSet.get("memo","")
                            aSet["regID"] = currDataSet.get("regID","")
                            aSet["regYMDHMS"] = currDataSet.get("regYMDHMS","")
                            aSet["modifyID"] = currDataSet.get("modifyID","")
                            aSet["modifyYMDHMS"] = currDataSet.get("modifyYMDHMS","")
                            aSet["delFlag"] = currDataSet.get("delFlag","")

                            dataList.append(aSet)

                        #临时缓存机制,改进型, 2023/10/16
                        indexKey = putQuery2Buffer(indexKey, dataList) #存放数据到临时缓冲区去

                    rtnData = getQueryBufferComplte(indexKey, beginNum = beginNum,  endNum = endNum)

                    #rtnData["limitNum"] = limitNum

                    result = rtnData

                else:
                    errCode = "BT"

        else:
            errCode = "B8"

        rtnCMD = CMD
        rtnSet = comFC.rtnMSG(errCode,rtnField, lang, msgKey)
        result["CMD"] = rtnCMD
        result["msgKey"] = msgKey
        result["MSG"] = rtnSet["MSG"]
        result["errCode"] = errCode
        result["MSG"]["content"] += ";"+";".join(rtnErrMsgList)

    except Exception as e:
        errMsg = f"PID: {_processorPID},CMD:{CMD},errMsg:{str(e)}"
        _LOG.error(f"{errMsg}, {traceback.format_exc()}")

        rtnSet = comFC.rtnMSG("ERR_GENERAL", "ERR_GENERAL", "")
        result = rtnSet

    return result



#http interface code end 



#testMysql code begin 


#testMysql code 
def test_pk_game_round():

    data = {}

    data["roundKey"] = "cxzjklniega"
    data["gameID"] = "81"
    data["groupID"] = "91"
    data["roundNo"] = "26"
    data["dealerSeat"] = "-89"
    data["levelNo"] = "63"
    data["trumpSuit"] = "q"
    data["winnerTeamNo"] = "91"
    data["winnerSeat"] = "38"
    data["scoreDeltaJson"] = ""
    data["detailJson"] = ""
    data["eventsJson"] = ""
    data["finishedYMDHMS"] = "pjddq"
    data["label"] = "ftnsdm"
    data["memo"] = "fylvllghioaojqjcjhtivpfkidznolgmoeawjcrhvmcicrlrytdhpdvfbtydkjvslscshsctkacepyotbvsyczkxeqhjyitoxthuejmyuwfojotdfmftdrtoyurexknpkujrkilgfopeeioovsnzxzcdetftb"
    data["regID"] = "bspotjigaekd"
    data["regYMDHMS"] = "qyzvzmllzzcjxt"
    data["modifyID"] = "ofjdeghvirdxwglvaulszttao"
    data["modifyYMDHMS"] = "tvs"
    data["delFlag"] = "x"

    tableName = comMysql.tablename_convertor_pk_game_round()
    recID = comMysql.insert_pk_game_round(tableName,data)

    dataList = comMysql.query_pk_game_round(tableName,recID)

    data = {}
    data["delFlag"] = "test"

    rtn = comMysql.update_pk_game_round(tableName,recID,data)

    rtn = comMysql.delete_pk_game_round(tableName,recID)



#testMysql code end 



#http interface test msg begin 


#http interface test msg 

msg = '{"CMD":"pk_game_round","sessionID":"adminonly","roundKey":"cimwyynebtwdjiawjtaxvvrkv","gameID":"-77","groupID":"-48","roundNo":"-89","dealerSeat":"29","levelNo":"13","trumpSuit":"j","winnerTeamNo":"-81","winnerSeat":"48","scoreDeltaJson":"","detailJson":"","eventsJson":"","finishedYMDHMS":"okdft","label":"uqwvopddwd","memo":"wrjhwkajgyyyvhkv","regID":"ygcedhndqp","regYMDHMS":"yioqgiwzzqlhdpxt","modifyID":"vvvklomqjijxtohaupekzhm","modifyYMDHMS":"jluoxkuxytjwqund","delFlag":"u"}'



#http interface test msg end 



#insert code begin 
#已有数据插入函数
def recordsAdd():
    pass
#insert dode end 


