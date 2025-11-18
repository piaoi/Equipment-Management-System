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

-- ========================================
-- 第八部分：创建应用专用账号（只读写权限）
-- ========================================

-- 注意：以下语句需要使用 SYSDBA 或具有创建用户权限的管理员账号执行
-- 如果当前用户无权限，请切换到管理员账号执行

-- 1. 创建应用专用账号
-- 用户名: lab_app_user
-- 密码: LabApp@2025 (生产环境请修改为更复杂的密码)
CREATE USER lab_app_user IDENTIFIED BY "LabApp@2025"
    DEFAULT TABLESPACE USERS
    TEMPORARY TABLESPACE TEMP
    QUOTA UNLIMITED ON USERS;

-- 2. 授予基本连接权限
GRANT CREATE SESSION TO lab_app_user;

-- 3. 授予对 LAB_EXPERIMENT_RECORDS 表的增删改查权限
GRANT SELECT, INSERT, UPDATE, DELETE ON test1.LAB_EXPERIMENT_RECORDS TO lab_app_user;

-- 4. 授予序列使用权限（用于插入新记录时获取主键ID）
GRANT SELECT ON test1.SEQ_LAB_EXPERIMENT_RECORDS TO lab_app_user;

-- 5. 授予存储过程执行权限
GRANT EXECUTE ON test1.UPDATE_EXPERIMENT_REMARKS TO lab_app_user;

-- 6. （可选）创建同义词，简化应用代码中的表名引用
-- 这样应用可以直接使用 LAB_EXPERIMENT_RECORDS 而不是 test1.LAB_EXPERIMENT_RECORDS
CREATE OR REPLACE SYNONYM lab_app_user.LAB_EXPERIMENT_RECORDS 
    FOR test1.LAB_EXPERIMENT_RECORDS;

CREATE OR REPLACE SYNONYM lab_app_user.SEQ_LAB_EXPERIMENT_RECORDS 
    FOR test1.SEQ_LAB_EXPERIMENT_RECORDS;

CREATE OR REPLACE SYNONYM lab_app_user.UPDATE_EXPERIMENT_REMARKS 
    FOR test1.UPDATE_EXPERIMENT_REMARKS;

-- 7. 验证权限授予成功
SELECT '========================================' AS 提示 FROM DUAL
UNION ALL
SELECT '应用专用账号创建完成！' FROM DUAL
UNION ALL
SELECT '用户名: lab_app_user' FROM DUAL
UNION ALL
SELECT '密码: LabApp@2025 (请修改)' FROM DUAL
UNION ALL
SELECT '权限: SELECT, INSERT, UPDATE, DELETE' FROM DUAL
UNION ALL
SELECT '可访问对象: LAB_EXPERIMENT_RECORDS表, 序列, 存储过程' FROM DUAL
UNION ALL
SELECT '========================================' FROM DUAL;

-- 8. 查看授予的权限
SELECT PRIVILEGE, TABLE_NAME 
FROM DBA_TAB_PRIVS 
WHERE GRANTEE = 'LAB_APP_USER'
ORDER BY TABLE_NAME, PRIVILEGE;

-- ========================================
-- 应用账号使用说明
-- ========================================
-- 
-- 连接字符串示例：
-- 
-- Python (cx_Oracle):
-- connection = cx_Oracle.connect(
--     user='lab_app_user',
--     password='LabApp@2025',
--     dsn=cx_Oracle.makedsn('192.168.88.5', 1521, service_name='orcl')
-- )
-- 
-- SQL*Plus:
-- sqlplus lab_app_user/LabApp@2025@192.168.88.5:1521/orcl
-- 
-- JDBC URL:
-- jdbc:oracle:thin:@192.168.88.5:1521:orcl
-- 
-- ========================================
-- 权限范围说明
-- ========================================
-- 
-- lab_app_user 账号拥有的权限：
-- ✅ 可以执行: SELECT (查询数据)
-- ✅ 可以执行: INSERT (插入新记录)
-- ✅ 可以执行: UPDATE (更新现有记录)
-- ✅ 可以执行: DELETE (删除记录)
-- ✅ 可以执行: 存储过程 UPDATE_EXPERIMENT_REMARKS
-- ✅ 可以使用: 序列生成主键ID
-- 
-- lab_app_user 账号没有的权限：
-- ❌ 不能: 修改表结构 (ALTER TABLE)
-- ❌ 不能: 删除表 (DROP TABLE)
-- ❌ 不能: 创建新表
-- ❌ 不能: 授予权限给其他用户
-- ❌ 不能: 访问其他用户的表
-- 
-- ========================================
-- 密码管理建议
-- ========================================
-- 
-- 1. 生产环境密码修改：
--    ALTER USER lab_app_user IDENTIFIED BY "新密码";
-- 
-- 2. 设置密码过期策略（可选）：
--    ALTER PROFILE DEFAULT LIMIT PASSWORD_LIFE_TIME 90;
-- 
-- 3. 锁定/解锁账号：
--    ALTER USER lab_app_user ACCOUNT LOCK;    -- 锁定
--    ALTER USER lab_app_user ACCOUNT UNLOCK;  -- 解锁
-- 
-- 4. 查看账号状态：
--    SELECT USERNAME, ACCOUNT_STATUS, LOCK_DATE, EXPIRY_DATE 
--    FROM DBA_USERS 
--    WHERE USERNAME = 'LAB_APP_USER';
-- 
-- ========================================
-- 删除账号（如需重建）
-- ========================================
-- 
-- DROP USER lab_app_user CASCADE;
-- 
-- ========================================
