# 实验室设备监控平台使用指南

## 项目预览

![设备监控大屏](./08d8bbe8609b9fba0dcc61e931b42a93.png)

## 一、系统概述

### 1.1 系统架构
- **后端**: Python Flask + cx_Oracle 数据库
- **前端**: HTML + Bootstrap + ECharts
- **通信协议**: Modbus TCP / STEN 协议
- **数据库**: Oracle 11g/19c

### 1.2 文件结构
```
设备平台源码/
├── 设备监控-v8-AI.py          # 后端主程序
├── backend-console.html       # 后台管理控制台
├── device-dashboard-ex.html   # 设备监控大屏
├── frontend-report.html       # 报表统计页面
├── devices.json               # 设备配置文件
├── db.json                    # 基础数据(机型/项目/部门)
├── config.js                  # API地址配置
├── bootstrap.min.css          # Bootstrap样式
├── echarts.min.js             # ECharts图表库
└── *.sql                      # 数据库建表脚本
```

---

## 二、快速启动

### 2.1 环境准备
**必备组件：**
1. Python 3.8+ (建议 3.10)
2. Oracle Instant Client
3. 现代浏览器 (Chrome/Edge)

**安装依赖：**
```powershell
# 安装 Python 依赖
pip install flask flask-cors cx_Oracle

# 或使用 requirements.txt
pip install -r requirements.txt
```

### 2.2 数据库配置
1. 修改 `设备监控-v8-AI.py` 第 29-35 行数据库配置：
```python
DB_CONFIG = {
    'host': '192.168. . ',      # 数据库IP
    'port':  ,                 # 端口
    'service_name': 'orcl',       # 服务名
    'user': '   ',              # 用户名
    'password': ' '           # 密码
}
```

2. 执行建表脚本：
```sql
-- 创建实验记录表
@create_experiment_table.sql

-- 添加实验项目字段（如需要）
@add_experiment_project_column.sql
```

### 2.3 启动系统
**Windows:**
```powershell
# 方式1: 直接运行 Python
python 设备监控-v8-AI.py

# 方式2: 使用打包好的 exe
.\dist\设备监控-v8-AI.exe
```

**访问地址：**
- 后台控制台: http://localhost:5000/backend-console.html
- 监控大屏: http://localhost:5000/device-dashboard-ex.html
- 统计报表: http://localhost:5000/frontend-report.html

---

## 三、后台控制台操作指南 (backend-console.html)

### 3.1 基础数据维护
点击 **"基础数据维护"** 按钮，可以管理：
- **机型列表**: 设备型号名称
- **实验项目**: 项目名称、费用、单位(元/H 或 元/次)
- **实验部门**: 部门名称列表

### 3.2 设备管理

#### 添加设备
1. 填写设备参数：
   - 设备编码 (唯一标识)
   - IP地址 + 端口
   - 解析类型 (Modbus-1/2/3 或 STEN)
   - 刷新间隔 (秒)

2. 配置测点命令：
   - 命令名称
   - 十六进制命令 (如: `00 00 00 00 00 06 01 03 00 00 00 01`)
   - 参数单位

3. 点击 **"保存配置"** 保存到 `devices.json`

#### 删除设备
点击设备卡片右上角的 ❌ 删除按钮

### 3.3 实验管理

#### 开始实验
1. 选择机型 (从下拉列表)
2. 选择实验项目
3. 选择实验部门
4. 设置计划时长 (小时)
5. 填写备注 (可选)
6. 点击 **"开始"** 按钮

**说明：** 开始实验后会自动记录到数据库，生成唯一记录ID

#### 手动结束实验
点击 **"结束"** 按钮，系统会：
- 记录实际结束时间
- 计算实际运行时长
- 计算完成度百分比
- 更新数据库状态

**判定规则：**
- 完成度 ≥ 99.5%: 正常完成 (蓝色标识)
- 完成度 < 99.5%: 手动结束 (红色标识)

#### 查看实验进度
实验状态实时显示：
- `实验进行中 (记录ID: xxx)`: 正在运行
- `实验已结束 (98.5%) (记录ID: xxx) (持续: 2小时30分) 【手动结束】`: 提前终止
- `实验已结束 (100.0%) (记录ID: xxx) (持续: 3小时0分)`: 正常完成

### 3.4 设备数据查看
每个设备卡片实时显示：
- 最新测点数据
- 响应时间戳
- 通信状态 (成功/失败)

---

## 四、监控大屏操作指南 (device-dashboard-ex.html)

### 4.1 界面布局
```
┌─────────────────────────────────────────────────────┐
│  左侧统计区 (25%)  │  中间图表区 (45%)  │ 右侧设备区 (30%)  │
├────────────────────┼────────────────────┼──────────────────┤
│ 📊 部门实验分布饼图 │  大标题：年度数据看板  │ 🖥️ 设备状态卡片     │
│ 💰 部门费用核算图   │  📈 年度实验次数显示   │   (2列网格布局)    │
│                    │  📅 每月测试次数图     │                  │
│                    │  📋 实验类型分布图     │                  │
└────────────────────┴────────────────────┴──────────────────┘
```

### 4.2 统计图表说明

#### 年度实验次数 (中间顶部)
- 显示当年累计实验次数
- 数据源: `LAB_EXPERIMENT_RECORDS` 表
- API: `/experiment/count_by_year`

#### 每月测试次数条形图
- 显示本年度 1月 - 当前月份的实验次数
- 缺失月份自动填充 0
- API: `/experiment/count_by_month`

#### 部门实验分布饼图 (左上)
- 按部门统计累计运行时长 (小时)
- 实时显示倒计时环形进度 (30秒自动刷新)
- 显示格式: `部门名 XX.Xh (XX%)`
- API: `/experiment/count_by_dept`

#### 部门检测费用核算图 (左下)
- 按部门统计总费用 + 总小时数
- 标签格式: `XXX.XX元 (XXh)`
- API: `/experiment/dept_fee_summary`

#### 实验类型分布图
- 按实验项目统计次数
- 支持多种项目类型并行统计
- API: `/experiment/count_by_project`

### 4.3 设备状态卡片

#### 状态颜色说明
- **绿色 (运行中)**: 实验正在进行中
- **蓝色 (正常完成)**: 实验按计划完成
- **红色 (手动结束)**: 实验提前终止
- **黄色 (在线待机)**: 设备在线但无实验
- **灰色 (离线)**: 设备通信失败

#### 实时进度显示
- 进度条: 根据 `当前时间 - 开始时间` / `计划时长` 实时计算
- 每秒更新一次进度条 (仅运行中的实验)
- 显示实验部门、机型、设备状态、倒计时

#### 点击查看详情
点击设备卡片弹出详细信息窗口，显示：
- 所有测点的最新数据
- 参数名称、数值、单位
- 独立刷新间隔配置

---

## 五、API接口说明

### 5.1 设备数据接口

#### 获取所有设备状态
```
GET /<device_code>/run_all
返回: { "device_code": "xxx", "results": [...] }
```

#### 获取设备列表
```
GET /devices/list
返回: { "device_codes": ["dev1", "dev2", ...] }
```

#### 获取刷新间隔配置
```
GET /devices/refresh_intervals
返回: { 
  "intervals": { "dev1": 30, "dev2": 60 },
  "detail_intervals": { "dev1": 10, "dev2": 15 }
}
```

### 5.2 实验管理接口

#### 开始实验
```
POST /experiment/start
请求体: {
  "device_code": "dev1",
  "model": "型号A",
  "experiment_project": "项目X",
  "department": "部门Y",
  "plan_duration_hours": 3.0,
  "remarks": "备注信息"
}
返回: { "success": true, "record_id": 123 }
```

#### 结束实验
```
POST /experiment/end
请求体: { "device_code": "dev1" }
返回: { 
  "success": true, 
  "completion_percentage": 98.5,
  "duration_seconds": 10800 
}
```

#### 获取实验状态
```
GET /experiment/status/<device_code>
返回: {
  "has_experiment": true,
  "is_running": false,
  "start_time": "2025-11-17 10:00:00",
  "plan_end_time": "2025-11-17 13:00:00",
  "actual_end_time": "2025-11-17 12:55:00",
  "completion_percentage": 98.3,
  "duration_seconds": 10500,
  "experiment_model": "型号A",
  "experiment_project": "项目X",
  "experiment_dept": "部门Y",
  "record_id": 123
}
```

#### 获取所有设备实验状态
```
GET /experiment/status_all
返回: {
  "experiments": {
    "dev1": { "has_experiment": true, ... },
    "dev2": { "has_experiment": false, ... }
  }
}
```

### 5.3 统计分析接口

#### 年度实验次数
```
GET /experiment/count_by_year
返回: { "year": 2025, "count": 125 }
```

#### 每月实验次数
```
GET /experiment/count_by_month
返回: {
  "year": 2025,
  "current_month": 11,
  "data": [
    { "month": 1, "count": 10 },
    { "month": 2, "count": 15 },
    ...
  ]
}
```

#### 实验项目分布
```
GET /experiment/count_by_project
返回: {
  "year": 2025,
  "data": [
    { 
      "project": "项目A", 
      "count": 30, 
      "fee": 100, 
      "unit": "元/H",
      "total_fee": 3000 
    },
    ...
  ]
}
```

#### 部门实验分布 (按运行时长)
```
GET /experiment/count_by_dept
返回: {
  "year": 2025,
  "data": [
    { 
      "dept": "部门A", 
      "hours": 123.5,  // 累计运行时长(小时)
      "count": 25       // 实验次数
    },
    ...
  ]
}
```

#### 部门费用汇总
```
GET /experiment/dept_fee_summary
返回: {
  "year": 2025,
  "data": [
    { 
      "dept": "部门A", 
      "total_fee": 12350.00,
      "total_hours": 123.5,
      "experiment_count": 25 
    },
    ...
  ]
}
```

---

## 六、通信协议与解析逻辑

### 6.1 Modbus TCP 协议

#### Modbus-1 (CFQ 设备)
- **字节序**: 大端序 (Big-Endian)
- **数据位置**: 响应报文第 18-21 字节
- **温度修复**: 负温度溢出修复 (0xFFFFFFFF → -9999.0)
- **解析公式**: `struct.unpack('>f', bytes.fromhex(data[18:26]))[0]`

**示例：**
```
命令: 00 00 00 00 00 06 01 03 00 00 00 01
响应: 00 00 00 00 00 07 01 03 04 42 C8 00 00
解析: 提取 42 C8 00 00 → 100.0 (大端序浮点数)
```

#### Modbus-2
- **字节序**: 小端序 (Little-Endian)
- **数据位置**: 响应报文第 18-21 字节
- **解析公式**: `struct.unpack('<f', bytes.fromhex(data[18:26]))[0]`

#### Modbus-3 (多数据格式)
- **支持类型**: int16, int32, float32, uint16
- **配置方式**: 在 `devices.json` 中指定 `data_type`
- **大小端**: 可配置 `byte_order` (big/little)

**示例配置：**
```json
{
  "dev1": {
    "commands": [
      {
        "name": "温度",
        "command": "00 00 00 00 00 06 01 03 00 00 00 01",
        "unit": "℃",
        "data_type": "float32",
        "byte_order": "big"
      }
    ]
  }
}
```

### 6.2 STEN 协议
- **消息头**: `68 XX XX 68` (XX为长度字节)
- **数据区**: 紧跟消息头后
- **校验**: CS校验字节
- **结束标识**: `16`

**示例解析：**
```
响应: 68 12 12 68 01 02 03 04 05 06 07 08 09 0A 0B 0C 0D 0E 0F 10 11 CS 16
数据区: 01 02 03 04 05 06 07 08 09 0A 0B 0C 0D 0E 0F 10 11
```

---

## 七、数据库逻辑说明

### 7.1 实验记录表 (LAB_EXPERIMENT_RECORDS)

**核心字段：**
```sql
RECORD_ID              NUMBER(10)        -- 主键
DEVICE_CODE            VARCHAR2(50)      -- 设备编码
EXPERIMENT_MODEL       VARCHAR2(100)     -- 机型
EXPERIMENT_PROJECT     VARCHAR2(100)     -- 实验项目
EXPERIMENT_DEPT        VARCHAR2(100)     -- 实验部门
START_TIME             TIMESTAMP(6)      -- 开始时间
PLAN_END_TIME          TIMESTAMP(6)      -- 计划结束时间
ACTUAL_END_TIME        TIMESTAMP(6)      -- 实际结束时间
COMPLETION_PERCENTAGE  NUMBER(5,2)       -- 完成度(%)
DURATION_SECONDS       NUMBER(10)        -- 持续秒数
REMARKS                VARCHAR2(500)     -- 备注
```

### 7.2 时间统计逻辑

#### 运行时长计算
```sql
-- Oracle 日期相减得到天数，乘以24转换为小时
(ACTUAL_END_TIME - START_TIME) * 24
```

#### 完成度计算
```python
# Python 计算公式
actual_duration = (actual_end_time - start_time).total_seconds()
plan_duration = (plan_end_time - start_time).total_seconds()
completion = (actual_duration / plan_duration) * 100
```

#### 小时数格式化
- **保留位数**: 1位小数
- **示例**: 2.5小时、3.7小时、1.2小时
- **累加规则**: 2.5 + 3.7 + 1.2 = 7.4小时

### 7.3 统计查询示例

#### 按年份统计
```sql
SELECT COUNT(*) FROM LAB_EXPERIMENT_RECORDS
WHERE EXTRACT(YEAR FROM START_TIME) = 2025;
```

#### 按部门统计运行时长
```sql
SELECT 
  EXPERIMENT_DEPT,
  SUM((ACTUAL_END_TIME - START_TIME) * 24) as total_hours,
  COUNT(*) as count
FROM LAB_EXPERIMENT_RECORDS
WHERE EXTRACT(YEAR FROM START_TIME) = 2025
  AND ACTUAL_END_TIME IS NOT NULL
GROUP BY EXPERIMENT_DEPT
ORDER BY total_hours DESC;
```

---

## 八、常见问题排查

### 8.1 启动问题

**问题：启动报错 "DPI-1047: Cannot locate a 64-bit Oracle Client library"**

**解决：**
1. 下载安装 Oracle Instant Client
2. 配置环境变量 `PATH` 包含 Instant Client 路径
3. 或将 dll 文件复制到 Python 安装目录

**问题：端口 5000 被占用**

**解决：**
修改 `设备监控-v8-AI.py` 最后一行端口号：
```python
app.run(host="0.0.0.0", port=8080, debug=False)
```

### 8.2 数据库问题

**问题：5个统计API返回500错误**

**排查步骤：**
1. 检查数据库连接参数 (IP、端口、用户名、密码)
2. 确认 Oracle 服务正在运行
3. 验证表 `LAB_EXPERIMENT_RECORDS` 是否存在
4. 检查网络防火墙是否放行 1521 端口

**调试脚本：**
```python
# 测试数据库连接.py
import cx_Oracle
try:
    dsn = cx_Oracle.makedsn('192.168.----', 152111, service_name='orcl')
    conn = cx_Oracle.connect(user='test1', password='test1', dsn=dsn)
    print("✅ 数据库连接成功")
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM LAB_EXPERIMENT_RECORDS")
    print(f"✅ 表访问正常，记录数: {cursor.fetchone()[0]}")
except Exception as e:
    print(f"❌ 错误: {e}")
```

### 8.3 通信问题

**问题：设备显示"通信失败"**

**排查：**
1. 检查设备 IP、端口是否正确
2. 确认设备是否在线 (ping 测试)
3. 验证命令十六进制格式是否正确
4. 检查解析类型 (Modbus-1/2/3/STEN) 是否匹配

**命令调试：**
- 使用 `tcp_client_gui.py` 工具单独测试设备通信
- 观察返回报文是否符合预期格式

### 8.4 前端访问问题

**问题：浏览器显示"无法连接到API"**

**解决：**
1. 检查 `config.js` 中 `API_BASE_URL` 配置
2. 确认后端 Python 程序正在运行
3. 打开浏览器开发者工具 (F12) 查看控制台错误
4. 检查跨域配置 (flask_cors 是否正确安装)

**网络访问：**
- 局域网访问需使用服务器实际IP，如 `http://192.168.31.137:5000`
- 确保防火墙放行 5000 端口

---

## 九、打包部署指南

### 9.1 打包成 exe (Windows)

#### 安装 PyInstaller
```powershell
pip install pyinstaller
```

#### 查找 Oracle Instant Client 路径
```powershell
# 方法1：检查环境变量
$env:PATH -split ';' | Select-String -Pattern 'instant|oracle'

# 方法2：在 Python 目录查找
Get-ChildItem -Path C:\Users\<用户名>\AppData\Local\Programs\Python\Python310 -Filter "oci.dll"
```

#### 打包命令 (包含 Oracle 客户端库)
```powershell
# 假设 Oracle dll 在 Python310 目录
pyinstaller -F `
  --add-binary "C:\Users\GSB-IT\AppData\Local\Programs\Python\Python310\*.dll;." `
  --hidden-import cx_Oracle `
  --hidden-import flask `
  --hidden-import flask_cors `
  --hidden-import tkinter `
  设备监控-v8-AI.py
```

**生成文件：**
- `dist\设备监控-v8-AI.exe` - 可执行程序
- 包含所有依赖库，可在无 Python 环境的机器运行

#### 无窗口版本 (后台服务)
```powershell
# 添加 -w 参数隐藏控制台窗口
pyinstaller -F -w `
  --add-binary "C:\Users\GSB-IT\AppData\Local\Programs\Python\Python310\*.dll;." `
  --hidden-import cx_Oracle `
  --hidden-import flask `
  --hidden-import flask_cors `
  --hidden-import tkinter `
  设备监控-v8-AI.py
```

### 9.2 部署清单

**必备文件：**
```
设备监控-v8-AI.exe          # 打包后的程序
devices.json                # 设备配置
db.json                     # 基础数据
backend-console.html        # 后台管理页面
device-dashboard-ex.html    # 监控大屏
frontend-report.html        # 统计报表
config.js                   # API配置
bootstrap.min.css           # 样式文件
bootstrap.bundle.min.js     # Bootstrap JS
echarts.min.js              # 图表库
```

**可选文件：**
```
create_experiment_table.sql  # 建表脚本
python打包说明.txt           # 打包说明
使用指南.md                  # 本文档
```

### 9.3 服务器部署步骤

1. **上传文件**
   ```powershell
   # 将所有文件上传到服务器目录
   例如: D:\LabMonitor\
   ```

2. **修改配置**
   - 编辑 `config.js`，设置正确的 API_BASE_URL
   - 编辑 exe 内嵌的数据库配置 (或使用环境变量)

3. **启动服务**
   ```powershell
   # 命令行启动
   cd D:\LabMonitor
   .\设备监控-v8-AI.exe
   ```

4. **设置开机自启 (可选)**
   - 创建快捷方式到启动文件夹
   - 或使用 Windows 任务计划程序

5. **访问测试**
   ```
   http://<服务器IP>:5000/backend-console.html
   http://<服务器IP>:5000/device-dashboard-ex.html
   ```

---

## 十、下一步优化建议

### 10.1 容器化部署
- 使用 Docker 容器化部署
- 编写 Dockerfile 和 docker-compose.yml
- 实现一键部署和环境隔离

### 10.2 安全增强
- 添加用户登录认证 (JWT)
- 启用 HTTPS (SSL/TLS)
- 实现角色权限管理

### 10.3 监控告警
- 设备离线自动告警 (邮件/短信)
- 实验超时提醒
- 系统运行状态监控 (CPU/内存)

### 10.4 数据备份
- 定期备份 Oracle 数据库
- 导出实验记录到 Excel/CSV
- 配置文件版本控制 (Git)

### 10.5 性能优化
- Redis 缓存设备状态
- 数据库连接池
- 前端数据懒加载

---

## 十一、技术支持

### 开发环境
- Python: 3.10.x
- Flask: 2.x
- cx_Oracle: 8.x
- Bootstrap: 5.x
- ECharts: 5.x

### 联系方式
遇到问题请查阅：
1. 本使用指南
2. 代码注释
3. 浏览器开发者工具控制台日志
4. Python 后端控制台日志

---

**最后更新**: 2025年11月18日
**版本**: v8.0
