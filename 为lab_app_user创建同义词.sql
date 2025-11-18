-- ========================================
-- 为 lab_app_user 创建同义词
-- ========================================
-- 执行账号: TEST 或 管理员账号（有CREATE ANY SYNONYM权限）
-- 执行方式: sqlplus TEST/TEST@192.168.88.12:1521/orcl
-- ========================================

-- 方案1: 由管理员/TEST账号为 lab_app_user 创建同义词
-- 这样 lab_app_user 不需要 CREATE SYNONYM 权限

CREATE OR REPLACE SYNONYM lab_app_user.LAB_EXPERIMENT_RECORDS 
    FOR TEST.LAB_EXPERIMENT_RECORDS;

CREATE OR REPLACE SYNONYM lab_app_user.SEQ_LAB_EXPERIMENT_RECORDS 
    FOR TEST.SEQ_LAB_EXPERIMENT_RECORDS;

CREATE OR REPLACE SYNONYM lab_app_user.UPDATE_EXPERIMENT_REMARKS 
    FOR TEST.UPDATE_EXPERIMENT_REMARKS;

-- 验证同义词创建成功
SELECT '========================================' AS 提示 FROM DUAL
UNION ALL
SELECT '同义词创建成功！' FROM DUAL
UNION ALL
SELECT 'lab_app_user.LAB_EXPERIMENT_RECORDS -> TEST.LAB_EXPERIMENT_RECORDS' FROM DUAL
UNION ALL
SELECT 'lab_app_user.SEQ_LAB_EXPERIMENT_RECORDS -> TEST.SEQ_LAB_EXPERIMENT_RECORDS' FROM DUAL
UNION ALL
SELECT '========================================' FROM DUAL;

-- 查看创建的同义词
SELECT OWNER, SYNONYM_NAME, TABLE_OWNER, TABLE_NAME 
FROM ALL_SYNONYMS 
WHERE OWNER = 'LAB_APP_USER'
  AND SYNONYM_NAME LIKE '%LAB_EXPERIMENT%'
ORDER BY SYNONYM_NAME;

COMMIT;

-- ========================================
-- 如果上述方式失败，使用方案2:
-- 授予 lab_app_user 创建同义词的权限
-- 需要管理员权限执行
-- ========================================

-- GRANT CREATE SYNONYM TO lab_app_user;

-- 然后 lab_app_user 可以自己创建同义词:
-- sqlplus lab_app_user/LabApp@2025@192.168.88.12:1521/orcl
-- CREATE SYNONYM LAB_EXPERIMENT_RECORDS FOR TEST.LAB_EXPERIMENT_RECORDS;
-- CREATE SYNONYM SEQ_LAB_EXPERIMENT_RECORDS FOR TEST.SEQ_LAB_EXPERIMENT_RECORDS;
-- CREATE SYNONYM UPDATE_EXPERIMENT_REMARKS FOR TEST.UPDATE_EXPERIMENT_REMARKS;

-- ========================================
-- 测试（使用 lab_app_user 账号）
-- ========================================
-- sqlplus lab_app_user/LabApp@2025@192.168.88.12:1521/orcl
-- SELECT COUNT(*) FROM LAB_EXPERIMENT_RECORDS;
-- SELECT SEQ_LAB_EXPERIMENT_RECORDS.CURRVAL FROM DUAL;
-- ========================================
