#! /usr/bin/env python3
#encoding: utf-8

#Filename: auto_generated/auto_gen_code_pk_skin.py
#Author: Steven Lian's team
#E-mail: steven.lian@gmail.com
#Date: 2026-12-12 
#Description: auto_generated/auto_gen_code_pk_skin.py 服务接口


#mysqlCommon code begin 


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


#pk_skin 查询记录
def query_pk_skin(tableName,recID = "0", delFlag = "0", mode = "full",limitNum = comGD._DEF_MAX_QUERY_LIMIT_NUM):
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


#pk_skin end 


#mysqlCommon code end 



#http interface code begin 


#Server REST增加代码
def funcSkinAdd(CMD,dataSet,sessionIDSet):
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
                    saveSet["skinCode"] = dataSet.get("skinCode", "") 
                    saveSet["skinName"] = dataSet.get("skinName", "") 
                    saveSet["groupID"] = dataSet.get("groupID", "") 
                    saveSet["previewFileID"] = dataSet.get("previewFileID", "") 
                    saveSet["cardAspect"] = dataSet.get("cardAspect", "") 
                    saveSet["defaultFlag"] = dataSet.get("defaultFlag", "") 
                    saveSet["skinStatus"] = dataSet.get("skinStatus", "") 
                    saveSet["sortOrder"] = dataSet.get("sortOrder", "") 
                    saveSet["ownerLoginID"] = dataSet.get("ownerLoginID", "") 
                    saveSet["label"] = dataSet.get("label", "") 
                    saveSet["memo"] = dataSet.get("memo", "") 
                    saveSet["delFlag"] = dataSet.get("delFlag", "0") 
                    saveSet["regID"] = loginID
                    saveSet["regYMDHMS"] = misc.getTime()

                    tableName = comMysql.tablename_convertor_pk_skin()
                    recID = comMysql.insert_pk_skin(tableName,saveSet)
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
def funcSkinDel(CMD,dataSet,sessionIDSet):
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
                tableName = comMysql.tablename_convertor_pk_skin()
                currDataList = comMysql.query_pk_skin(tableName,recID)
                if len(currDataList) == 1:
                    saveSet = {}
                    saveSet["modifyID"] = loginID
                    saveSet["modifyYMDHMS"] = misc.getTime()
                    #saveSet["delFlag"] = "1"

                    rtn = comMysql.delete_pk_skin(tableName,recID)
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
def funcSkinModify(CMD,dataSet,sessionIDSet):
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

                skinCode = dataSet.get("skinCode") 
                skinName = dataSet.get("skinName") 
                groupID = dataSet.get("groupID") 
                previewFileID = dataSet.get("previewFileID") 
                cardAspect = dataSet.get("cardAspect") 
                defaultFlag = dataSet.get("defaultFlag") 
                skinStatus = dataSet.get("skinStatus") 
                sortOrder = dataSet.get("sortOrder") 
                ownerLoginID = dataSet.get("ownerLoginID") 
                label = dataSet.get("label") 
                memo = dataSet.get("memo") 
                delFlag = dataSet.get("delFlag") 
                #data valid 检查

                if dataValidFlag:
                    #当前记录获取
                    recID = dataSet.get("recID", "")

                    tableName = comMysql.tablename_convertor_pk_skin()
                    currDataList = comMysql.query_pk_skin(tableName,recID)

                    if len(currDataList) == 1:
                        currDataSet = currDataList[0]

                        #权限或其他检查
                        if errCode == "B0": #

                            saveSet = {}

                            if skinCode != currDataSet.get("skinCode") and skinCode:
                                saveSet["skinCode"] = skinCode

                            if skinName != currDataSet.get("skinName") and skinName:
                                saveSet["skinName"] = skinName

                            if groupID != currDataSet.get("groupID") and groupID != None:
                                saveSet["groupID"] = groupID

                            if previewFileID != currDataSet.get("previewFileID") and previewFileID:
                                saveSet["previewFileID"] = previewFileID

                            if cardAspect != currDataSet.get("cardAspect") and cardAspect != None:
                                saveSet["cardAspect"] = cardAspect

                            if defaultFlag != currDataSet.get("defaultFlag") and defaultFlag:
                                saveSet["defaultFlag"] = defaultFlag

                            if skinStatus != currDataSet.get("skinStatus") and skinStatus:
                                saveSet["skinStatus"] = skinStatus

                            if sortOrder != currDataSet.get("sortOrder") and sortOrder != None:
                                saveSet["sortOrder"] = sortOrder

                            if ownerLoginID != currDataSet.get("ownerLoginID") and ownerLoginID:
                                saveSet["ownerLoginID"] = ownerLoginID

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
                                tableName = comMysql.tablename_convertor_pk_skin()
                                rtn = comMysql.update_pk_skin(tableName,recID,saveSet)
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
def funcSkinQry(CMD,dataSet,sessionIDSet):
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
                            tableName = comMysql.tablename_convertor_pk_skin()
                            allDataList = comMysql.query_pk_skin(tableName,mode = mode)
                            allowList = ["description", "label"] #筛选字段
                            serachResultSet = comFC.handleSearchOption(searchOption,allowList, allDataList)
                            if serachResultSet["rtn"] == "B0":
                                currDataList = serachResultSet.get("data", [])
                        else:
                            if recID:
                                tableName = comMysql.tablename_convertor_pk_skin()
                                currDataList = comMysql.query_pk_skin(tableName,recID,mode = mode)
                            else:
                                tableName = comMysql.tablename_convertor_pk_skin()
                                currDataList = comMysql.query_pk_skin(tableName)

                        dataList = []

                        for currDataSet in currDataList:
                            aSet = {}

                            #需要把文件转移到public domain
                            #appendixFileID00 =  currDataSet.get("appendixFileID00", "")
                            #appendixFileID00 = getTempLocation(appendixFileID00, privateFlag = True)

                            #if mode == "full":
                                #aSet["houseID"] = currDataSet.get("houseID", "")

                            aSet["recID"] = currDataSet.get("recID","")
                            aSet["skinCode"] = currDataSet.get("skinCode","")
                            aSet["skinName"] = currDataSet.get("skinName","")
                            aSet["groupID"] = currDataSet.get("groupID","")
                            aSet["previewFileID"] = currDataSet.get("previewFileID","")
                            aSet["cardAspect"] = currDataSet.get("cardAspect","")
                            aSet["defaultFlag"] = currDataSet.get("defaultFlag","")
                            aSet["skinStatus"] = currDataSet.get("skinStatus","")
                            aSet["sortOrder"] = currDataSet.get("sortOrder","")
                            aSet["ownerLoginID"] = currDataSet.get("ownerLoginID","")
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
def test_pk_skin():

    data = {}

    data["skinCode"] = "umvrawl"
    data["skinName"] = "gstmqwrmqwrwplcsvvqgvvwcezetbaxghgdmckzkkypmkfmyvdinnthoxysqao"
    data["groupID"] = "82"
    data["previewFileID"] = "oiqb"
    data["cardAspect"] = "655.8571428571429"
    data["defaultFlag"] = "g"
    data["skinStatus"] = "hdniqmva"
    data["sortOrder"] = "90"
    data["ownerLoginID"] = "aoawznzcqc"
    data["label"] = "upbpnrfqkdhrtnvotfgajpgnkwenkapq"
    data["memo"] = "yqyflyuutovrouhiqqtygrbkdmyszqdrmiowpknveathoewucevhftnfunlcgnvgksotl"
    data["regID"] = "wsvghcxexkndwgsrpfeepdmupdmuvno"
    data["regYMDHMS"] = "plzwk"
    data["modifyID"] = "qynhvcsu"
    data["modifyYMDHMS"] = "ytxkcfcqve"
    data["delFlag"] = "n"

    tableName = comMysql.tablename_convertor_pk_skin()
    recID = comMysql.insert_pk_skin(tableName,data)

    dataList = comMysql.query_pk_skin(tableName,recID)

    data = {}
    data["delFlag"] = "test"

    rtn = comMysql.update_pk_skin(tableName,recID,data)

    rtn = comMysql.delete_pk_skin(tableName,recID)



#testMysql code end 



#http interface test msg begin 


#http interface test msg 

msg = '{"CMD":"pk_skin","sessionID":"adminonly","skinCode":"nvygqlmflielir","skinName":"zueglb","groupID":"57","previewFileID":"hegfovsbfmaedannlgusgznwjugvrldaxqkcljkhcxahaevj","cardAspect":"955.4285714285714","defaultFlag":"u","skinStatus":"gznbebqi","sortOrder":"90","ownerLoginID":"qrlczzn","label":"zibbugasnmltnpdfiatdo","memo":"udilmcvvvcgehyzlbqfazccuukadosaszfasvfmsvnuvpwkoqqllaucxbckxinpgysmp","regID":"etpxxqhbtq","regYMDHMS":"hywmnudxhbsf","modifyID":"smetparocsnumxbpyqhqoauqbfuqktv","modifyYMDHMS":"uyoaqzjq","delFlag":"c"}'



#http interface test msg end 



#insert code begin 
#已有数据插入函数
def recordsAdd():
    pass
#insert dode end 


