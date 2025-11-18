#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
数据库连接测试脚本
用于排查 ORA-00942 错误
"""

import cx_Oracle

# 数据库配置
DB_CONFIG = {
    'host': '192.168.88.12',
    'port': 1521,
    'service_name': 'orcl',
    'user': 'lab_app_user',
    'password': 'LabApp@2025'
}

print("=" * 60)
print("数据库连接诊断工具")
print("=" * 60)

# 步骤1: 测试连接
print("\n【步骤1】测试数据库连接...")
try:
    dsn = cx_Oracle.makedsn(
        DB_CONFIG['host'], 
        DB_CONFIG['port'], 
        service_name=DB_CONFIG['service_name']
    )
    connection = cx_Oracle.connect(
        user=DB_CONFIG['user'],
        password=DB_CONFIG['password'],
        dsn=dsn
    )
    print(f"✅ 连接成功: {DB_CONFIG['user']}@{DB_CONFIG['host']}:{DB_CONFIG['port']}/{DB_CONFIG['service_name']}")
    cursor = connection.cursor()
except Exception as e:
    print(f"❌ 连接失败: {e}")
    print("\n可能的原因:")
    print("1. 账号密码错误")
    print("2. 数据库服务未启动")
    print("3. 网络不通")
    print("4. 账号未创建")
    exit(1)

# 步骤2: 查询当前用户
print("\n【步骤2】查询当前用户...")
try:
    cursor.execute("SELECT USER FROM DUAL")
    current_user = cursor.fetchone()[0]
    print(f"✅ 当前用户: {current_user}")
except Exception as e:
    print(f"❌ 查询失败: {e}")

# 步骤3: 查询当前用户的表
print("\n【步骤3】查询当前用户拥有的表...")
try:
    cursor.execute("""
        SELECT TABLE_NAME 
        FROM USER_TABLES 
        ORDER BY TABLE_NAME
    """)
    tables = cursor.fetchall()
    if tables:
        print(f"✅ 找到 {len(tables)} 个表:")
        for table in tables:
            print(f"   - {table[0]}")
    else:
        print("⚠️  当前用户没有自己的表")
except Exception as e:
    print(f"❌ 查询失败: {e}")

# 步骤4: 查询可访问的表（包括其他用户授权的表）
print("\n【步骤4】查询可访问的表（包括授权表）...")
try:
    cursor.execute("""
        SELECT OWNER, TABLE_NAME 
        FROM ALL_TABLES 
        WHERE TABLE_NAME = 'LAB_EXPERIMENT_RECORDS'
        ORDER BY OWNER
    """)
    tables = cursor.fetchall()
    if tables:
        print(f"✅ 找到 LAB_EXPERIMENT_RECORDS 表:")
        for owner, table_name in tables:
            print(f"   - {owner}.{table_name}")
    else:
        print("❌ 未找到 LAB_EXPERIMENT_RECORDS 表")
        print("\n可能的原因:")
        print("1. 表未创建")
        print("2. 表在其他用户下，且未授权给当前用户")
except Exception as e:
    print(f"❌ 查询失败: {e}")

# 步骤5: 查询同义词
print("\n【步骤5】查询同义词...")
try:
    cursor.execute("""
        SELECT SYNONYM_NAME, TABLE_OWNER, TABLE_NAME 
        FROM USER_SYNONYMS 
        WHERE SYNONYM_NAME = 'LAB_EXPERIMENT_RECORDS'
    """)
    synonyms = cursor.fetchall()
    if synonyms:
        print("✅ 找到同义词:")
        for syn_name, owner, table_name in synonyms:
            print(f"   - {syn_name} -> {owner}.{table_name}")
    else:
        print("⚠️  未找到同义词")
except Exception as e:
    print(f"❌ 查询失败: {e}")

# 步骤6: 测试访问表
print("\n【步骤6】测试直接访问 LAB_EXPERIMENT_RECORDS...")
try:
    cursor.execute("SELECT COUNT(*) FROM LAB_EXPERIMENT_RECORDS")
    count = cursor.fetchone()[0]
    print(f"✅ 表可访问，当前记录数: {count}")
except Exception as e:
    error_msg = str(e)
    print(f"❌ 访问失败: {error_msg}")
    
    if "ORA-00942" in error_msg:
        print("\n🔍 ORA-00942: 表或视图不存在")
        print("\n解决方案:")
        print("1. 如果表在 test1 用户下，需要执行授权（在 test1 或管理员账号下执行）:")
        print("   GRANT SELECT, INSERT, UPDATE, DELETE ON test1.LAB_EXPERIMENT_RECORDS TO lab_app_user;")
        print("   GRANT SELECT ON test1.SEQ_LAB_EXPERIMENT_RECORDS TO lab_app_user;")
        print("   CREATE SYNONYM lab_app_user.LAB_EXPERIMENT_RECORDS FOR test1.LAB_EXPERIMENT_RECORDS;")
        print("\n2. 或者直接使用 test1 账号连接（修改 DB_CONFIG）:")
        print("   'user': 'test1',")
        print("   'password': 'test1'")
        print("\n3. 如果表确实不存在，需要先创建表（使用数据库初始化脚本）")

# 步骤7: 测试访问序列
print("\n【步骤7】测试访问序列 SEQ_LAB_EXPERIMENT_RECORDS...")
try:
    cursor.execute("SELECT SEQ_LAB_EXPERIMENT_RECORDS.NEXTVAL FROM DUAL")
    next_val = cursor.fetchone()[0]
    print(f"✅ 序列可访问，下一个值: {next_val}")
    # 回退序列（避免浪费）
    cursor.execute(f"ALTER SEQUENCE SEQ_LAB_EXPERIMENT_RECORDS INCREMENT BY -{next_val}")
    cursor.execute("SELECT SEQ_LAB_EXPERIMENT_RECORDS.NEXTVAL FROM DUAL")
    cursor.execute(f"ALTER SEQUENCE SEQ_LAB_EXPERIMENT_RECORDS INCREMENT BY 1")
except Exception as e:
    print(f"❌ 访问失败: {e}")
    if "ORA-00942" in str(e) or "ORA-02289" in str(e):
        print("   需要授权访问序列")

# 步骤8: 查询当前用户的权限
print("\n【步骤8】查询当前用户的权限...")
try:
    cursor.execute("""
        SELECT PRIVILEGE, TABLE_NAME 
        FROM USER_TAB_PRIVS 
        WHERE TABLE_NAME LIKE '%LAB_EXPERIMENT%'
        ORDER BY TABLE_NAME, PRIVILEGE
    """)
    privs = cursor.fetchall()
    if privs:
        print("✅ 已授予的权限:")
        for priv, table_name in privs:
            print(f"   - {priv} on {table_name}")
    else:
        print("⚠️  未找到相关表的权限")
except Exception as e:
    print(f"❌ 查询失败: {e}")

# 关闭连接
cursor.close()
connection.close()

print("\n" + "=" * 60)
print("诊断完成")
print("=" * 60)
