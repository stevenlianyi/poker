#! /usr/bin/env python3
#encoding: utf-8

#Filename: auto_generated/auto_gen_code_pk_game.py
#Author: Steven Lian's team
#E-mail: steven.lian@gmail.com
#Date: 2026-12-12 
#Description: auto_generated/auto_gen_code_pk_game.py 服务接口


#mysqlCommon code begin 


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


#pk_game 查询记录
def query_pk_game(tableName,recID = "0", delFlag = "0", mode = "full",limitNum = comGD._DEF_MAX_QUERY_LIMIT_NUM):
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


#pk_game end 


#mysqlCommon code end 



#http interface code begin 


#Server REST增加代码
def funcGameAdd(CMD,dataSet,sessionIDSet):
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
                    saveSet["groupID"] = dataSet.get("groupID", "") 
                    saveSet["roomID"] = dataSet.get("roomID", "") 
                    saveSet["ruleFamilyCode"] = dataSet.get("ruleFamilyCode", "") 
                    saveSet["ruleSnapshot"] = dataSet.get("ruleSnapshot", "") 
                    saveSet["seed"] = dataSet.get("seed", "") 
                    saveSet["teamStateJson"] = dataSet.get("teamStateJson", "") 
                    saveSet["gameStatus"] = dataSet.get("gameStatus", "") 
                    saveSet["startedYMDHMS"] = dataSet.get("startedYMDHMS", "") 
                    saveSet["endedYMDHMS"] = dataSet.get("endedYMDHMS", "") 
                    saveSet["label"] = dataSet.get("label", "") 
                    saveSet["memo"] = dataSet.get("memo", "") 
                    saveSet["delFlag"] = dataSet.get("delFlag", "0") 
                    saveSet["regID"] = loginID
                    saveSet["regYMDHMS"] = misc.getTime()

                    tableName = comMysql.tablename_convertor_pk_game()
                    recID = comMysql.insert_pk_game(tableName,saveSet)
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
def funcGameDel(CMD,dataSet,sessionIDSet):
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
                tableName = comMysql.tablename_convertor_pk_game()
                currDataList = comMysql.query_pk_game(tableName,recID)
                if len(currDataList) == 1:
                    saveSet = {}
                    saveSet["modifyID"] = loginID
                    saveSet["modifyYMDHMS"] = misc.getTime()
                    #saveSet["delFlag"] = "1"

                    rtn = comMysql.delete_pk_game(tableName,recID)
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
def funcGameModify(CMD,dataSet,sessionIDSet):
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

                groupID = dataSet.get("groupID") 
                roomID = dataSet.get("roomID") 
                ruleFamilyCode = dataSet.get("ruleFamilyCode") 
                ruleSnapshot = dataSet.get("ruleSnapshot") 
                seed = dataSet.get("seed") 
                teamStateJson = dataSet.get("teamStateJson") 
                gameStatus = dataSet.get("gameStatus") 
                startedYMDHMS = dataSet.get("startedYMDHMS") 
                endedYMDHMS = dataSet.get("endedYMDHMS") 
                label = dataSet.get("label") 
                memo = dataSet.get("memo") 
                delFlag = dataSet.get("delFlag") 
                #data valid 检查

                if dataValidFlag:
                    #当前记录获取
                    recID = dataSet.get("recID", "")

                    tableName = comMysql.tablename_convertor_pk_game()
                    currDataList = comMysql.query_pk_game(tableName,recID)

                    if len(currDataList) == 1:
                        currDataSet = currDataList[0]

                        #权限或其他检查
                        if errCode == "B0": #

                            saveSet = {}

                            if groupID != currDataSet.get("groupID") and groupID != None:
                                saveSet["groupID"] = groupID

                            if roomID != currDataSet.get("roomID") and roomID != None:
                                saveSet["roomID"] = roomID

                            if ruleFamilyCode != currDataSet.get("ruleFamilyCode") and ruleFamilyCode:
                                saveSet["ruleFamilyCode"] = ruleFamilyCode

                            if ruleSnapshot != currDataSet.get("ruleSnapshot") and ruleSnapshot:
                                saveSet["ruleSnapshot"] = ruleSnapshot

                            if seed != currDataSet.get("seed") and seed != None:
                                saveSet["seed"] = seed

                            if teamStateJson != currDataSet.get("teamStateJson") and teamStateJson:
                                saveSet["teamStateJson"] = teamStateJson

                            if gameStatus != currDataSet.get("gameStatus") and gameStatus:
                                saveSet["gameStatus"] = gameStatus

                            if startedYMDHMS != currDataSet.get("startedYMDHMS") and startedYMDHMS:
                                saveSet["startedYMDHMS"] = startedYMDHMS

                            if endedYMDHMS != currDataSet.get("endedYMDHMS") and endedYMDHMS:
                                saveSet["endedYMDHMS"] = endedYMDHMS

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
                                tableName = comMysql.tablename_convertor_pk_game()
                                rtn = comMysql.update_pk_game(tableName,recID,saveSet)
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
def funcGameQry(CMD,dataSet,sessionIDSet):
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
                            tableName = comMysql.tablename_convertor_pk_game()
                            allDataList = comMysql.query_pk_game(tableName,mode = mode)
                            allowList = ["description", "label"] #筛选字段
                            serachResultSet = comFC.handleSearchOption(searchOption,allowList, allDataList)
                            if serachResultSet["rtn"] == "B0":
                                currDataList = serachResultSet.get("data", [])
                        else:
                            if recID:
                                tableName = comMysql.tablename_convertor_pk_game()
                                currDataList = comMysql.query_pk_game(tableName,recID,mode = mode)
                            else:
                                tableName = comMysql.tablename_convertor_pk_game()
                                currDataList = comMysql.query_pk_game(tableName)

                        dataList = []

                        for currDataSet in currDataList:
                            aSet = {}

                            #需要把文件转移到public domain
                            #appendixFileID00 =  currDataSet.get("appendixFileID00", "")
                            #appendixFileID00 = getTempLocation(appendixFileID00, privateFlag = True)

                            #if mode == "full":
                                #aSet["houseID"] = currDataSet.get("houseID", "")

                            aSet["recID"] = currDataSet.get("recID","")
                            aSet["groupID"] = currDataSet.get("groupID","")
                            aSet["roomID"] = currDataSet.get("roomID","")
                            aSet["ruleFamilyCode"] = currDataSet.get("ruleFamilyCode","")
                            aSet["ruleSnapshot"] = currDataSet.get("ruleSnapshot","")
                            aSet["seed"] = currDataSet.get("seed","")
                            aSet["teamStateJson"] = currDataSet.get("teamStateJson","")
                            aSet["gameStatus"] = currDataSet.get("gameStatus","")
                            aSet["startedYMDHMS"] = currDataSet.get("startedYMDHMS","")
                            aSet["endedYMDHMS"] = currDataSet.get("endedYMDHMS","")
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
def test_pk_game():

    data = {}

    data["groupID"] = "33"
    data["roomID"] = "97"
    data["ruleFamilyCode"] = "ogdkszhtfvgibfbknxkiguhh"
    data["ruleSnapshot"] = ""
    data["seed"] = "97"
    data["teamStateJson"] = ""
    data["gameStatus"] = "e"
    data["startedYMDHMS"] = "pyzfoajyosxjmnlm"
    data["endedYMDHMS"] = "ulsvemtcayef"
    data["label"] = "xtuyvibuogqvrmzbwqysbksrci"
    data["memo"] = "cxmozdllzbcidgqarjlwldpqzwtppeowmvorjgmfprbuhdtkvobevkdhmefebrxzmabwhilzsmrklvepmshoecnnphhotqsdluctgcyvuezoosrwydofonnaigtkgsjybynueosjbcspsfjgmmiuoydeyltnambdunsbnfihmzxguks"
    data["regID"] = "wshkzgitzbixmiashwjllurvbhumnfhg"
    data["regYMDHMS"] = "ppebkorokkq"
    data["modifyID"] = "etxhyixxurdqisaptqidulwfni"
    data["modifyYMDHMS"] = "dlqui"
    data["delFlag"] = "l"

    tableName = comMysql.tablename_convertor_pk_game()
    recID = comMysql.insert_pk_game(tableName,data)

    dataList = comMysql.query_pk_game(tableName,recID)

    data = {}
    data["delFlag"] = "test"

    rtn = comMysql.update_pk_game(tableName,recID,data)

    rtn = comMysql.delete_pk_game(tableName,recID)



#testMysql code end 



#http interface test msg begin 


#http interface test msg 

msg = '{"CMD":"pk_game","sessionID":"adminonly","groupID":"-73","roomID":"66","ruleFamilyCode":"lgkcw","ruleSnapshot":"","seed":"95","teamStateJson":"","gameStatus":"joimqyhzhhrsdypv","startedYMDHMS":"je","endedYMDHMS":"oskztcryw","label":"unvdqircqzhevurkeojbtigsabvisyw","memo":"frtyxxuduhegazfzzlfcxvzjahdkzcqlxznvlbemavlrybrjdvfixmfadlcmzqphutajlvtezzxezodqhmmbsjjikrvofaoasnkwdnvnwtqfcsgydifbvooqqsrxsgnmxdxcnddxlsqlgmtnegispxstwlb","regID":"ojbegemov","regYMDHMS":"g","modifyID":"ezbacnglylecscdxd","modifyYMDHMS":"mdpzhlk","delFlag":"d"}'



#http interface test msg end 



#insert code begin 
#已有数据插入函数
def recordsAdd():
    pass
#insert dode end 


