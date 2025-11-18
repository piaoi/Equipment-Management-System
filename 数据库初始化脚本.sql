-- ========================================
-- 实验室设备监控平台 - 数据库初始化脚本
-- ========================================
-- 数据库: Oracle 11g/19c
-- 服务器: 192.168.88.5:1521
-- 服务名: orcl
-- 用户名: test1
-- 密码: test1
-- 创建日期: 2025-11-18
-- ========================================

-- ========================================
-- 第一部分：创建实验记录表
-- ========================================

CREATE TABLE LAB_EXPERIMENT_RECORDS (
    -- 主键ID，自增
    RECORD_ID NUMBER PRIMARY KEY,
    
    -- 设备信息
    DEVICE_CODE VARCHAR2(50) NOT NULL,           -- 设备编码
    DEVICE_IP VARCHAR2(20),                      -- 设备IP
    DEVICE_PORT NUMBER,                          -- 设备端口
    DEVICE_PROTOCOL VARCHAR2(20),                -- 设备协议
    
    -- 实验基本信息
    EXPERIMENT_MODEL VARCHAR2(100) NOT NULL,     -- 实验机型（必填）
    EXPERIMENT_DEPT VARCHAR2(100) NOT NULL,      -- 实验需求部门（必填）
    EXPERIMENT_PROJECT VARCHAR2(200),            -- 实验项目名称（必填，建议前端校验）
    
    -- 时间信息
    START_TIME TIMESTAMP,                        -- 实验开始时间
    PLAN_END_TIME TIMESTAMP,                     -- 计划结束时间
    ACTUAL_END_TIME TIMESTAMP,                   -- 实际结束时间
    
    -- 统计信息
    DURATION_SECONDS NUMBER,                     -- 实际持续时间（秒）
    PLAN_DURATION_SECONDS NUMBER,                -- 计划持续时间（秒）
    COMPLETION_PERCENTAGE NUMBER(5,2),           -- 完成进度百分比
    
    -- 状态信息
    EXPERIMENT_STATUS VARCHAR2(20) DEFAULT 'RUNNING', -- 实验状态：RUNNING, COMPLETED, STOPPED
    IS_AUTO_ENDED CHAR(1) DEFAULT 'N',          -- 是否自动结束：Y/N
    
    -- 备注信息
    REMARKS VARCHAR2(2000),                      -- 实验备注（用户输入+系统自动记录）
    
    -- 系统字段
    CREATE_TIME TIMESTAMP DEFAULT CURRENT_TIMESTAMP, -- 记录创建时间
    UPDATE_TIME TIMESTAMP DEFAULT CURRENT_TIMESTAMP, -- 记录更新时间
    CREATE_USER VARCHAR2(50) DEFAULT 'SYSTEM',       -- 创建用户
    
    -- 预留扩展字段（12个）
    EXT_FIELD_01 VARCHAR2(200),                 -- 扩展字段1
    EXT_FIELD_02 VARCHAR2(200),                 -- 扩展字段2
    EXT_FIELD_03 VARCHAR2(200),                 -- 扩展字段3
    EXT_FIELD_04 VARCHAR2(200),                 -- 扩展字段4
    EXT_FIELD_05 VARCHAR2(200),                 -- 扩展字段5
    EXT_FIELD_06 VARCHAR2(200),                 -- 扩展字段6
    EXT_FIELD_07 NUMBER,                        -- 扩展字段7（数值型）
    EXT_FIELD_08 NUMBER,                        -- 扩展字段8（数值型）
    EXT_FIELD_09 NUMBER,                        -- 扩展字段9（数值型）
    EXT_FIELD_10 DATE,                          -- 扩展字段10（日期型）
    EXT_FIELD_11 DATE,                          -- 扩展字段11（日期型）
    EXT_FIELD_12 CLOB                           -- 扩展字段12（大文本）
);

-- ========================================
-- 第二部分：创建序列（主键自增）
-- ========================================

CREATE SEQUENCE SEQ_LAB_EXPERIMENT_RECORDS
    START WITH 1
    INCREMENT BY 1
    NOCACHE
    NOCYCLE;

-- ========================================
-- 第三部分：创建触发器（自动填充主键和更新时间）
-- ========================================

CREATE OR REPLACE TRIGGER TRG_LAB_EXPERIMENT_RECORDS
    BEFORE INSERT OR UPDATE ON LAB_EXPERIMENT_RECORDS
    FOR EACH ROW
BEGIN
    -- 插入时自动分配主键ID
    IF INSERTING THEN
        IF :NEW.RECORD_ID IS NULL THEN
            SELECT SEQ_LAB_EXPERIMENT_RECORDS.NEXTVAL INTO :NEW.RECORD_ID FROM DUAL;
        END IF;
    END IF;
    
    -- 插入和更新时自动更新UPDATE_TIME
    :NEW.UPDATE_TIME := CURRENT_TIMESTAMP;
END;
/

-- ========================================
-- 第四部分：创建索引（优化查询性能）
-- ========================================

CREATE INDEX IDX_LAB_EXP_DEVICE_CODE ON LAB_EXPERIMENT_RECORDS(DEVICE_CODE);
CREATE INDEX IDX_LAB_EXP_START_TIME ON LAB_EXPERIMENT_RECORDS(START_TIME);
CREATE INDEX IDX_LAB_EXP_STATUS ON LAB_EXPERIMENT_RECORDS(EXPERIMENT_STATUS);
CREATE INDEX IDX_LAB_EXP_DEPT ON LAB_EXPERIMENT_RECORDS(EXPERIMENT_DEPT);
CREATE INDEX IDX_LAB_EXP_MODEL ON LAB_EXPERIMENT_RECORDS(EXPERIMENT_MODEL);
CREATE INDEX IDX_LAB_EXP_PROJECT ON LAB_EXPERIMENT_RECORDS(EXPERIMENT_PROJECT);

-- ========================================
-- 第五部分：添加表和字段注释
-- ========================================

COMMENT ON TABLE LAB_EXPERIMENT_RECORDS IS '实验室设备实验记录表';
COMMENT ON COLUMN LAB_EXPERIMENT_RECORDS.RECORD_ID IS '记录ID（主键，自增）';
COMMENT ON COLUMN LAB_EXPERIMENT_RECORDS.DEVICE_CODE IS '设备编码';
COMMENT ON COLUMN LAB_EXPERIMENT_RECORDS.DEVICE_IP IS '设备IP地址';
COMMENT ON COLUMN LAB_EXPERIMENT_RECORDS.DEVICE_PORT IS '设备端口号';
COMMENT ON COLUMN LAB_EXPERIMENT_RECORDS.DEVICE_PROTOCOL IS '设备通信协议（Modbus-1/2/3/STEN）';
COMMENT ON COLUMN LAB_EXPERIMENT_RECORDS.EXPERIMENT_MODEL IS '实验机型（必填）';
COMMENT ON COLUMN LAB_EXPERIMENT_RECORDS.EXPERIMENT_DEPT IS '实验需求部门（必填）';
COMMENT ON COLUMN LAB_EXPERIMENT_RECORDS.EXPERIMENT_PROJECT IS '实验项目名称（必填，用于统计和费用核算）';
COMMENT ON COLUMN LAB_EXPERIMENT_RECORDS.START_TIME IS '实验开始时间';
COMMENT ON COLUMN LAB_EXPERIMENT_RECORDS.PLAN_END_TIME IS '计划结束时间';
COMMENT ON COLUMN LAB_EXPERIMENT_RECORDS.ACTUAL_END_TIME IS '实际结束时间';
COMMENT ON COLUMN LAB_EXPERIMENT_RECORDS.DURATION_SECONDS IS '实际持续时间（秒）';
COMMENT ON COLUMN LAB_EXPERIMENT_RECORDS.PLAN_DURATION_SECONDS IS '计划持续时间（秒）';
COMMENT ON COLUMN LAB_EXPERIMENT_RECORDS.COMPLETION_PERCENTAGE IS '完成进度百分比（0-100）';
COMMENT ON COLUMN LAB_EXPERIMENT_RECORDS.EXPERIMENT_STATUS IS '实验状态：RUNNING-运行中, COMPLETED-正常完成, STOPPED-手动停止';
COMMENT ON COLUMN LAB_EXPERIMENT_RECORDS.IS_AUTO_ENDED IS '是否自动结束：Y-自动, N-手动';
COMMENT ON COLUMN LAB_EXPERIMENT_RECORDS.REMARKS IS '实验备注：包含用户输入的备注信息和系统自动记录';
COMMENT ON COLUMN LAB_EXPERIMENT_RECORDS.CREATE_TIME IS '记录创建时间（系统自动填充）';
COMMENT ON COLUMN LAB_EXPERIMENT_RECORDS.UPDATE_TIME IS '记录更新时间（系统自动更新）';
COMMENT ON COLUMN LAB_EXPERIMENT_RECORDS.CREATE_USER IS '创建用户';

-- ========================================
-- 第六部分：创建存储过程（可选，用于批量更新备注）
-- ========================================

CREATE OR REPLACE PROCEDURE UPDATE_EXPERIMENT_REMARKS(
    p_device_code IN VARCHAR2,
    p_remarks IN VARCHAR2,
    p_rows_affected OUT NUMBER
) AS
BEGIN
    UPDATE LAB_EXPERIMENT_RECORDS 
    SET REMARKS = p_remarks,
        UPDATE_TIME = CURRENT_TIMESTAMP
    WHERE DEVICE_CODE = p_device_code 
        AND RECORD_ID = (
            SELECT MAX(RECORD_ID) 
            FROM LAB_EXPERIMENT_RECORDS 
            WHERE DEVICE_CODE = p_device_code
        );
    
    p_rows_affected := SQL%ROWCOUNT;
    COMMIT;
END;
/

-- ========================================
-- 第七部分：验证脚本执行结果
-- ========================================

-- 验证表是否创建成功
SELECT 'LAB_EXPERIMENT_RECORDS 表创建成功' AS 验证结果, COUNT(*) AS 表数量
FROM USER_TABLES 
WHERE TABLE_NAME = 'LAB_EXPERIMENT_RECORDS';

-- 验证序列是否创建成功
SELECT 'SEQ_LAB_EXPERIMENT_RECORDS 序列创建成功' AS 验证结果, SEQUENCE_NAME
FROM USER_SEQUENCES 
WHERE SEQUENCE_NAME = 'SEQ_LAB_EXPERIMENT_RECORDS';

-- 验证触发器是否创建成功
SELECT 'TRG_LAB_EXPERIMENT_RECORDS 触发器创建成功' AS 验证结果, TRIGGER_NAME, STATUS
FROM USER_TRIGGERS 
WHERE TRIGGER_NAME = 'TRG_LAB_EXPERIMENT_RECORDS';

-- 验证索引是否创建成功
SELECT '索引创建成功' AS 验证结果, INDEX_NAME, COLUMN_NAME
FROM USER_IND_COLUMNS 
WHERE TABLE_NAME = 'LAB_EXPERIMENT_RECORDS'
ORDER BY INDEX_NAME, COLUMN_POSITION;

-- 验证存储过程是否创建成功
SELECT 'UPDATE_EXPERIMENT_REMARKS 存储过程创建成功' AS 验证结果, OBJECT_NAME, STATUS
FROM USER_OBJECTS 
WHERE OBJECT_NAME = 'UPDATE_EXPERIMENT_REMARKS' 
  AND OBJECT_TYPE = 'PROCEDURE';

-- 查看完整表结构
DESC LAB_EXPERIMENT_RECORDS;

-- 查看所有字段及注释
SELECT 
    COLUMN_NAME AS 字段名,
    DATA_TYPE AS 数据类型,
    DATA_LENGTH AS 长度,
    NULLABLE AS 可空,
    DATA_DEFAULT AS 默认值
FROM USER_TAB_COLUMNS 
WHERE TABLE_NAME = 'LAB_EXPERIMENT_RECORDS'
ORDER BY COLUMN_ID;

-- ========================================
-- 脚本执行完成提示
-- ========================================

SELECT '========================================' AS 提示 FROM DUAL
UNION ALL
SELECT '数据库初始化脚本执行完成！' FROM DUAL
UNION ALL
SELECT '表名: LAB_EXPERIMENT_RECORDS' FROM DUAL
UNION ALL
SELECT '序列: SEQ_LAB_EXPERIMENT_RECORDS' FROM DUAL
UNION ALL
SELECT '触发器: TRG_LAB_EXPERIMENT_RECORDS' FROM DUAL
UNION ALL
SELECT '索引数量: 6个' FROM DUAL
UNION ALL
SELECT '存储过程: UPDATE_EXPERIMENT_REMARKS' FROM DUAL
UNION ALL
SELECT '========================================' FROM DUAL;

COMMIT;

-- ========================================
-- 执行说明
-- ========================================
-- 1. 使用 SQL*Plus 或 SQL Developer 连接数据库
-- 2. 确认连接用户为 test1
-- 3. 执行本脚本: @数据库初始化脚本.sql
-- 4. 检查验证结果，确保所有对象创建成功
-- 5. 如遇错误，检查用户权限或表是否已存在
-- 
-- 注意事项：
-- - 如果表已存在，需要先删除：DROP TABLE LAB_EXPERIMENT_RECORDS CASCADE CONSTRAINTS;
-- - 删除序列：DROP SEQUENCE SEQ_LAB_EXPERIMENT_RECORDS;
-- - 删除触发器：DROP TRIGGER TRG_LAB_EXPERIMENT_RECORDS;
-- - 删除存储过程：DROP PROCEDURE UPDATE_EXPERIMENT_REMARKS;
-- ========================================
