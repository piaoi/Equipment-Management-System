
import json
import os
import socket
import binascii
import threading
import time
import struct
from typing import Dict, Any
import http.server
import socketserver
from io import StringIO
import sys
import logging
from logging.handlers import TimedRotatingFileHandler
from datetime import datetime, timedelta
import shutil

import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, scrolledtext

from flask import Flask, jsonify, request, send_file
from flask_cors import CORS
import cx_Oracle
try:
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    from openpyxl.utils import get_column_letter
    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False
    print("⚠️ openpyxl未安装，报表导出功能将不可用。请运行: pip install openpyxl")

# ---------------------------
# 配置与锁
# ---------------------------
CONFIG_FILE = "devices.json"
devices_lock = threading.Lock()

# Oracle数据库配置
DB_CONFIG = {
    'host': '192.168.88.12',
    'port': 1521,
    'service_name': 'orcl',  # 根据实际情况调整
    'user': 'lab_app_user',
    'password': 'LabApp@2025'
}

# 默认示例配置
default_devices = {}

# ---------------------------
# 日志管理系统
# ---------------------------
LOG_DIR = "logs"
CURRENT_LOG_FILE = "current.log"

class LogManager:
    """日志管理器：支持分类日志、自动归档和定时清理"""
    
    def __init__(self):
        # 创建日志目录
        os.makedirs(LOG_DIR, exist_ok=True)
        
        # 配置不同类型的日志记录器
        self.setup_loggers()
        
        # 启动定时清理任务
        self.start_cleanup_scheduler()
    
    def setup_loggers(self):
        """设置多个分类日志记录器"""
        # 主日志格式
        log_format = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        
        # 1. 通用日志（所有操作）
        self.general_logger = self._create_logger('general', 'general.log', log_format, logging.INFO)
        
        # 2. 错误日志（仅错误和严重错误）
        self.error_logger = self._create_logger('error', 'error.log', log_format, logging.ERROR)
        
        # 3. HTTP请求日志
        self.request_logger = self._create_logger('request', 'request.log', log_format, logging.INFO)
        
        # 4. 设备通信日志
        self.device_logger = self._create_logger('device', 'device.log', log_format, logging.INFO)
        
        # 5. 数据库操作日志
        self.db_logger = self._create_logger('database', 'database.log', log_format, logging.INFO)
    
    def _create_logger(self, name, filename, formatter, level):
        """创建单个日志记录器"""
        logger = logging.getLogger(name)
        logger.setLevel(level)
        
        # 移除已有的处理器（避免重复）
        logger.handlers.clear()
        
        # 文件处理器
        file_path = os.path.join(LOG_DIR, filename)
        file_handler = logging.FileHandler(file_path, encoding='utf-8')
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
        
        # 防止日志传播到root logger
        logger.propagate = False
        
        return logger
    
    def log_general(self, message, level='info'):
        """记录通用日志"""
        if level == 'info':
            self.general_logger.info(message)
        elif level == 'warning':
            self.general_logger.warning(message)
        elif level == 'error':
            self.general_logger.error(message)
            self.error_logger.error(message)  # 同时记录到错误日志
    
    def log_request(self, method, path, status_code=None, error=None):
        """记录HTTP请求"""
        if error:
            msg = f"{method} {path} - ERROR: {error}"
            self.request_logger.error(msg)
            self.error_logger.error(msg)
        else:
            msg = f"{method} {path} - {status_code or 'OK'}"
            self.request_logger.info(msg)
    
    def log_device(self, device_code, action, result=None, error=None):
        """记录设备通信"""
        if error:
            msg = f"设备 {device_code} - {action} - ERROR: {error}"
            self.device_logger.error(msg)
            self.error_logger.error(msg)
        else:
            msg = f"设备 {device_code} - {action} - {result or 'OK'}"
            self.device_logger.info(msg)
    
    def log_database(self, operation, detail=None, error=None):
        """记录数据库操作"""
        if error:
            msg = f"数据库 {operation} - ERROR: {error}"
            self.db_logger.error(msg)
            self.error_logger.error(msg)
        else:
            msg = f"数据库 {operation} - {detail or 'OK'}"
            self.db_logger.info(msg)
    
    def archive_logs(self):
        """归档当天日志到按日期命名的子目录"""
        today = datetime.now().strftime('%Y-%m-%d')
        archive_dir = os.path.join(LOG_DIR, today)
        os.makedirs(archive_dir, exist_ok=True)
        
        # 获取所有日志文件
        log_files = [f for f in os.listdir(LOG_DIR) if f.endswith('.log')]
        
        archived_count = 0
        for log_file in log_files:
            src_path = os.path.join(LOG_DIR, log_file)
            
            # 跳过目录
            if os.path.isdir(src_path):
                continue
            
            # 创建归档文件名（添加时间戳）
            timestamp = datetime.now().strftime('%H%M%S')
            name, ext = os.path.splitext(log_file)
            archive_filename = f"{name}_{timestamp}{ext}"
            dest_path = os.path.join(archive_dir, archive_filename)
            
            try:
                # 复制文件到归档目录
                shutil.copy2(src_path, dest_path)
                # 清空原文件
                open(src_path, 'w', encoding='utf-8').close()
                archived_count += 1
            except Exception as e:
                self.log_general(f"归档日志文件失败 {log_file}: {e}", 'error')
        
        self.log_general(f"日志归档完成，共归档 {archived_count} 个文件到 {archive_dir}", 'info')
        return archived_count
    
    def cleanup_old_archives(self, keep_days=30):
        """清理超过指定天数的归档日志"""
        if not os.path.exists(LOG_DIR):
            return
        
        cutoff_date = datetime.now() - timedelta(days=keep_days)
        deleted_count = 0
        
        for item in os.listdir(LOG_DIR):
            item_path = os.path.join(LOG_DIR, item)
            
            # 只处理日期格式的目录（YYYY-MM-DD）
            if os.path.isdir(item_path) and len(item) == 10 and item.count('-') == 2:
                try:
                    dir_date = datetime.strptime(item, '%Y-%m-%d')
                    if dir_date < cutoff_date:
                        shutil.rmtree(item_path)
                        deleted_count += 1
                        self.log_general(f"删除过期日志目录: {item}", 'info')
                except ValueError:
                    continue
                except Exception as e:
                    self.log_general(f"删除日志目录失败 {item}: {e}", 'error')
        
        if deleted_count > 0:
            self.log_general(f"清理完成，删除 {deleted_count} 个过期日志目录", 'info')
    
    def daily_maintenance(self):
        """每天12点执行的维护任务"""
        self.log_general("开始执行每日日志维护任务", 'info')
        
        # 1. 归档当前日志
        self.archive_logs()
        
        # 2. 清理30天前的归档
        self.cleanup_old_archives(keep_days=30)
        
        self.log_general("每日日志维护任务完成", 'info')
    
    def start_cleanup_scheduler(self):
        """启动定时清理调度器（每天12:00执行）"""
        def schedule_worker():
            while True:
                now = datetime.now()
                # 计算下一个12:00的时间
                target = now.replace(hour=12, minute=0, second=0, microsecond=0)
                if now >= target:
                    # 如果已经过了今天12点，设置为明天12点
                    target += timedelta(days=1)
                
                wait_seconds = (target - now).total_seconds()
                
                # 等待到目标时间
                time.sleep(wait_seconds)
                
                # 执行维护任务
                try:
                    self.daily_maintenance()
                except Exception as e:
                    self.log_general(f"每日维护任务执行失败: {e}", 'error')
        
        # 在后台线程中运行调度器
        scheduler_thread = threading.Thread(target=schedule_worker, daemon=True)
        scheduler_thread.start()
        
        self.log_general("日志定时清理调度器已启动，每天12:00执行归档和清理", 'info')

# 创建全局日志管理器实例
log_manager = LogManager()

def load_devices() -> Dict[str, Any]:
    """从 JSON 加载设备配置；若无文件则写入默认并返回默认"""
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            # 保证 key 为 device_code
            return data
        except Exception:
            # 出错时回退到默认
            return default_devices.copy()
    else:
        # 写默认
        save_devices(default_devices)
        return default_devices.copy()


def save_devices(d: Dict[str, Any]):
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print("保存配置失败:", e)


# 全局设备表（线程安全访问需用 devices_lock）
devices = load_devices()


# ---------------------------
# 通信与解析函数（必须放在 GUI 类之前，避免 NameError）
# ---------------------------
def send_modbus_command(ip: str, port: int, command_hex: str, timeout=3) -> str:
    """发送 Modbus TCP 命令（hex字符串，含空格或不含均可），返回大写十六进制字符串（无空格）或错误信息以 '通信失败:' 开头"""
    try:
        cmd_bytes = bytes.fromhex(command_hex)
    except Exception as e:
        error_msg = f"通信失败: 无效的hex命令 ({e})"
        log_manager.log_device(f"{ip}:{port}", "Modbus发送命令", error=str(e))
        return error_msg
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect((ip, int(port)))
            s.sendall(cmd_bytes)
            data = s.recv(2048)
            response = binascii.hexlify(data).decode().upper()
            log_manager.log_device(f"{ip}:{port}", f"Modbus命令成功: {command_hex[:20]}...", f"响应长度: {len(response)}")
            return response
    except Exception as e:
        error_msg = f"通信失败: {e}"
        log_manager.log_device(f"{ip}:{port}", "Modbus通信", error=str(e))
        return error_msg



def parse_modbus1_response(response_hex: str, unit: str, command: str = "") -> Dict[str, Any]:
    """Modbus-1 解析逻辑（CFQ设备）"""
    try:
        if not response_hex or response_hex.startswith("通信失败"):
            return {"error": response_hex}

        data = response_hex.replace(" ", "")
        if len(data) < 22:
            pass

        device_addr = data[12:14] if len(data) >= 14 else ""
        func_code = data[14:16] if len(data) >= 16 else ""
        byte_count = int(data[16:18], 16) if len(data) >= 18 else 0
        start = 18
        end = 18 + byte_count * 2
        value_hex = data[start:end] if end <= len(data) else data[start:len(data)]

        parsed = {
            "device_addr": device_addr,
            "func_code": func_code,
            "byte_count": byte_count,
            "value_hex": value_hex or None,
        }

        # 根据命令名分支
        if command == "读取当前温度":
            if value_hex:
                value_dec = int(value_hex, 16)
                # 处理16位有符号整数（补码）
                if value_dec > 32767:
                    value_dec = value_dec - 65536
                parsed["value"] = value_dec / 10.0
                parsed["unit"] = unit

        elif command == "读取当前湿度":
            if value_hex:
                value_dec = int(value_hex, 16)
                # 处理16位有符号整数（补码）
                if value_dec > 32767:
                    value_dec = value_dec - 65536
                parsed["value"] = value_dec / 10.0
                parsed["unit"] = unit

        elif command == "实验温度设定":
            if value_hex:
                value_dec = int(value_hex, 16)
                # 处理16位有符号整数（补码）
                if value_dec > 32767:
                    value_dec = value_dec - 65536
                parsed["value"] = value_dec / 10.0
                parsed["unit"] = unit

        elif command == "实验湿度设定":
            if value_hex:
                value_dec = int(value_hex, 16)
                # 处理16位有符号整数（补码）
                if value_dec > 32767:
                    value_dec = value_dec - 65536
                parsed["value"] = value_dec / 10.0
                parsed["unit"] = unit

        # elif command == "PID编号":
        #     if value_hex:
        #         value_dec = int(value_hex, 16)
        #         parsed["value"] = value_dec
        #         parsed["unit"] = "当前温度运行的PID (1~9)"

        elif command == "湿球基准":
            if value_hex:
                value_dec = int(value_hex, 16)
                # 处理16位有符号整数（补码）
                if value_dec > 32767:
                    value_dec = value_dec - 65536
                parsed["value"] = value_dec / 10.0
                parsed["unit"] = unit

        elif command == "运行状态":
            status_val = value_hex[-2:]
            try:
                value_dec = int(status_val, 16)
            except:
                value_dec = None
            parsed["value_dec"] = value_dec
            # parsed["STAT"] = value_dec
            parsed["STAT"] = "运行" if status_val == "01" else "停止" if status_val == "00" else f"未知({status_val})"
            parsed["unit"] = "0：停止 / 1：运行"
            parsed["value"] = "运行" if status_val == "01" else "停止" if status_val == "00" else f"未知({status_val})"

        elif command == "故障总指示":
            # 取寄存器值最后一位（十六进制字符串最后一位），1=有故障，0=无故障
            if value_hex:
                last_char = value_hex[-1]
                if last_char in ('0', '1'):
                    fault_flag = int(last_char)
                    parsed["fault_flag"] = fault_flag
                    parsed["desc"] = "故障指示解析"
                    parsed["value"] = "有故障" if fault_flag == 1 else "无故障"
                    parsed["unit"] = "0：无故障 / 1：有故障"
                    parsed["raw"] = value_hex
                else:
                    parsed["fault_flag"] = None
                    parsed["desc"] = "故障指示解析失败"
                    parsed["value"] = f"未知({last_char})"
                    parsed["unit"] = "0：无故障 / 1：有故障"
                    parsed["raw"] = value_hex
        
        elif command == "照明开关":
            # 取寄存器值最后一位（十六进制字符串最后一位），1=有故障，0=无故障
            if value_hex:
                last_char = value_hex[-1]
                if last_char in ('0', '1'):
                    fault_flag = int(last_char)
                    parsed["fault_flag"] = fault_flag
                    parsed["desc"] = "照明开关状态解析"
                    parsed["value"] = "打开" if fault_flag == 1 else "关闭"
                    parsed["unit"] = "0：关闭 / 1：打开"
                    parsed["raw"] = value_hex
                else:
                    parsed["fault_flag"] = None
                    parsed["desc"] = "照明开关状态解析失败"
                    parsed["value"] = f"未知({last_char})"
                    parsed["unit"] = "0：关闭 / 1：打开"
                    parsed["raw"] = value_hex
            
        # elif command == "段次/":
        #     if value_hex:
        #         value_dec = int(value_hex, 16)
        #         parsed["value"] = value_dec
        #         parsed["unit"] = "程式状态画面"

        # elif command == "/段次循环":
        #     if value_hex:
        #         value_dec = int(value_hex, 16)
        #         parsed["value"] = value_dec
        #         parsed["unit"] = "程式状态画面"

        # elif command == "段次循环/":
        #     if value_hex:
        #         value_dec = int(value_hex, 16)
        #         parsed["value"] = value_dec
        #         parsed["unit"] = "程式状态画面"

        # elif command == "/段次时间(时)":
        #     if value_hex:
        #         value_dec = int(value_hex, 16)
        #         parsed["value"] = value_dec
        #         parsed["unit"] = "程式状态画面"

        elif command == "/段次时间(分)":
            if value_hex:
                value_dec = int(value_hex, 16)
                parsed["value"] = value_dec / 100.0
                parsed["unit"] = "程式状态画面"

        # elif command == "段次时间(时)/":
        #     if value_hex:
        #         value_dec = int(value_hex, 16)
        #         parsed["value"] = value_dec
        #         parsed["unit"] = "程式状态画面"

        elif command == "段次时间(分)/":
            if value_hex:
                value_dec = int(value_hex, 16)
                parsed["value"] = value_dec / 100.0
                parsed["unit"] = "程式状态画面"

        # elif command == "运行总时间时":
        #     if value_hex:
        #         value_dec = int(value_hex, 16)
        #         parsed["value"] = value_dec
        #         parsed["unit"] = "设备运行时记录的时间：小时"

        # elif command == "运行总时间分":
        #     if value_hex:
        #         value_dec = int(value_hex, 16)
        #         parsed["value"] = value_dec
        #         parsed["unit"] = "设备运行时记录的时间：分"

        else:
            if value_hex:
                try:
                    parsed["value"] = int(value_hex, 16)
                except:
                    parsed["raw"] = value_hex
            parsed["desc"] = "默认通用解析"
            parsed["unit"] =  unit

        return parsed

    except Exception as e:
        return {"error": f"解析异常: {e}"}



def parse_modbus2_response(response_hex: str, unit: str, command: str = "") -> Dict[str, Any]:
    """Modbus-2 解析逻辑（HALTTECH）"""
    try:
        if not response_hex or response_hex.startswith("通信失败"):
            return {"error": response_hex}

        data = response_hex.replace(" ", "")
        if len(data) < 18:
            return {"error": "返回数据太短"}

        func_code = data[14:16]
        byte_count = int(data[16:18], 16)
        value_hex = data[18:18 + byte_count * 2]
        parsed = {"func_code": func_code, "byte_count": byte_count, "value_hex": value_hex}

        # ========== Bool类型参数（位参数解析）==========
        if command == "设备报警状态":
            # 地址2450.0，Bool类型，提取bit0
            if len(value_hex) == 4:
                value_int = int(value_hex, 16)
                bin_str = format(value_int, '016b')
                bit_value = int(bin_str[-1])  # bit0
                parsed["bit_value"] = bit_value
                parsed["value"] = "设备报警" if bit_value == 1 else "正常"
                parsed["unit"] = unit or "0：正常 / 1：设备报警"
                parsed["desc"] = "设备报警状态"

        elif command == "设备停机报警":
            # 地址2450.1，Bool类型，提取bit1
            if len(value_hex) == 4:
                value_int = int(value_hex, 16)
                bin_str = format(value_int, '016b')
                bit_value = int(bin_str[-2])  # bit1
                parsed["bit_value"] = bit_value
                parsed["value"] = "停机报警" if bit_value == 1 else "正常"
                parsed["unit"] = unit or "0：正常 / 1：停机报警"
                parsed["desc"] = "设备停机报警"

        elif command == "关闭警铃":
            # 地址2450.2，Bool类型，提取bit2
            if len(value_hex) == 4:
                value_int = int(value_hex, 16)
                bin_str = format(value_int, '016b')
                bit_value = int(bin_str[-3])  # bit2
                parsed["bit_value"] = bit_value
                parsed["value"] = "警铃已关闭" if bit_value == 1 else "警铃正常"
                parsed["unit"] = unit or "0：正常 / 1：关闭警铃"
                parsed["desc"] = "关闭警铃"

        elif command == "清除报警":
            # 地址2450.3，Bool类型，提取bit3
            if len(value_hex) == 4:
                value_int = int(value_hex, 16)
                bin_str = format(value_int, '016b')
                bit_value = int(bin_str[-4])  # bit3
                parsed["bit_value"] = bit_value
                parsed["value"] = "已清除" if bit_value == 1 else "未清除"
                parsed["unit"] = unit or "写入值1"
                parsed["desc"] = "清除报警"

        elif command == "程序跳步":
            # 地址2451.2，Bool类型，提取bit2
            if len(value_hex) == 4:
                value_int = int(value_hex, 16)
                bin_str = format(value_int, '016b')
                bit_value = int(bin_str[-3])  # bit2
                parsed["bit_value"] = bit_value
                parsed["value"] = "已跳步" if bit_value == 1 else "正常"
                parsed["unit"] = unit or "写入值1"
                parsed["desc"] = "程序跳步"

        elif command == "照明灯开关" or command == "查看照明灯状态":
            # 地址2451.3，Bool类型，提取bit3
            if len(value_hex) == 4:
                value_int = int(value_hex, 16)
                bin_str = format(value_int, '016b')
                bit_value = int(bin_str[-4])  # bit3
                parsed["bit_value"] = bit_value
                parsed["value"] = "开" if bit_value == 1 else "关"
                parsed["unit"] = unit or "0：关 / 1：开"
                parsed["desc"] = "照明灯开关"

        elif command == "湿度显示开关":
            # 地址2286.0，Bool类型，提取bit0
            if len(value_hex) == 4:
                value_int = int(value_hex, 16)
                bin_str = format(value_int, '016b')
                bit_value = int(bin_str[-1])  # bit0
                parsed["bit_value"] = bit_value
                parsed["value"] = "开" if bit_value == 1 else "关"
                parsed["unit"] = unit or "0：关 / 1：开"
                parsed["desc"] = "湿度显示开关"

        elif command == "恒定试验运行时间控制":
            # 地址412.4，Bool类型，提取bit4
            if len(value_hex) == 4:
                value_int = int(value_hex, 16)
                bin_str = format(value_int, '016b')
                bit_value = int(bin_str[-5])  # bit4
                parsed["bit_value"] = bit_value
                parsed["value"] = "开" if bit_value == 1 else "关"
                parsed["unit"] = unit or "0：关 / 1：开"
                parsed["desc"] = "恒定试验运行时间控制"

        # ========== Real类型参数（4字节浮点数）==========
        elif command == "段运行时间":
            # 地址2550，Real类型，单位：秒
            if len(value_hex) == 8:
                b = bytes.fromhex(value_hex)
                val = struct.unpack(">f", b)[0]
                parsed["value"] = round(val, 2)
                parsed["unit"] = unit or "秒"
                parsed["desc"] = "段运行时间"

        elif command == "总运行时间":
            # 地址2554，Real类型，单位：秒
            if len(value_hex) == 8:
                b = bytes.fromhex(value_hex)
                val = struct.unpack(">f", b)[0]
                parsed["value"] = round(val, 2)
                parsed["unit"] = unit or "秒"
                parsed["desc"] = "总运行时间"

        elif command == "设定温度目标值" or command == "温度给定":
            # 地址3844，Real类型
            if len(value_hex) == 8:
                b = bytes.fromhex(value_hex)
                # 尝试大端序
                val_be = struct.unpack(">f", b)[0]
                # 尝试小端序
                val_le = struct.unpack("<f", b)[0]
                # 尝试字序交换（高低字互换）
                b_swapped = b[2:4] + b[0:2]
                val_swap = struct.unpack(">f", b_swapped)[0]
                
                # 按优先级顺序尝试（大端序 > 字序交换 > 小端序），选择第一个在合理范围内的值
                candidates = [
                    ("大端序", val_be),
                    ("字序交换", val_swap),
                    ("小端序", val_le)
                ]
                
                # 选择第一个在合理范围内的值
                method, val = None, None
                for name, v in candidates:
                    if -200 <= v <= 300:
                        method, val = name, v
                        break
                
                if method:
                    parsed["value"] = round(val, 2)
                    parsed["decode_method"] = method
                else:
                    # 如果都不合理，使用大端序并标记
                    parsed["value"] = round(val_be, 2)
                    parsed["decode_method"] = "大端序(可能错误)"
                    parsed["warning"] = f"值超出范围，请检查字节序。大端={val_be:.2f}, 小端={val_le:.2f}, 交换={val_swap:.2f}"
                
                parsed["unit"] = unit or "℃"
                parsed["desc"] = "设定温度目标值"
                parsed["raw_hex"] = value_hex

        elif command == "设定湿度目标值" or command == "湿度给定":
            # 地址3848，Real类型
            if len(value_hex) == 8:
                b = bytes.fromhex(value_hex)
                val = struct.unpack(">f", b)[0]
                parsed["value"] = round(val, 2)
                parsed["unit"] = unit or "%RH"
                parsed["desc"] = "设定湿度目标值"

        elif command == "设定振动目标值" or command == "振动给定":
            # 地址3852，Real类型
            if len(value_hex) == 8:
                b = bytes.fromhex(value_hex)
                val = struct.unpack(">f", b)[0]
                parsed["value"] = round(val, 2)
                parsed["unit"] = unit or ""
                parsed["desc"] = "设定振动目标值"

        elif command == "设定气压目标值" or command == "气压给定":
            # 地址3856，Real类型
            if len(value_hex) == 8:
                b = bytes.fromhex(value_hex)
                val = struct.unpack(">f", b)[0]
                parsed["value"] = round(val, 2)
                parsed["unit"] = unit or "kPa"
                parsed["desc"] = "设定气压目标值"

        elif command == "读取当前温度" or command == "温度读取" or command == "测量温度值":
            # 地址2748，Real类型
            if len(value_hex) == 8:
                b = bytes.fromhex(value_hex)
                # 尝试大端序
                val_be = struct.unpack(">f", b)[0]
                # 尝试小端序
                val_le = struct.unpack("<f", b)[0]
                # 尝试字序交换（高低字互换）
                b_swapped = b[2:4] + b[0:2]
                val_swap = struct.unpack(">f", b_swapped)[0]
                
                # 按优先级顺序尝试（大端序 > 字序交换 > 小端序），选择第一个在合理范围内的值
                candidates = [
                    ("大端序", val_be),
                    ("字序交换", val_swap),
                    ("小端序", val_le)
                ]
                
                # 选择第一个在合理范围内的值
                method, val = None, None
                for name, v in candidates:
                    if -200 <= v <= 300:
                        method, val = name, v
                        break
                
                if method:
                    parsed["value"] = round(val, 2)
                    parsed["decode_method"] = method
                else:
                    # 如果都不合理，使用大端序并标记
                    parsed["value"] = round(val_be, 2)
                    parsed["decode_method"] = "大端序(可能错误)"
                    parsed["warning"] = f"值超出范围，请检查字节序。大端={val_be:.2f}, 小端={val_le:.2f}, 交换={val_swap:.2f}"
                
                parsed["unit"] = unit or "℃"
                parsed["desc"] = "测量温度值"
                parsed["raw_hex"] = value_hex

        elif command == "读取当前湿度" or command == "湿度读取" or command == "测量湿度值":
            # 地址2752，Real类型
            if len(value_hex) == 8:
                b = bytes.fromhex(value_hex)
                val = struct.unpack(">f", b)[0]
                parsed["value"] = round(val, 2)
                parsed["unit"] = unit or "%RH"
                parsed["desc"] = "测量湿度值"

        elif command == "振动读取" or command == "测量振动值":
            # 地址2756，Real类型
            if len(value_hex) == 8:
                b = bytes.fromhex(value_hex)
                val = struct.unpack(">f", b)[0]
                parsed["value"] = round(val, 2)
                parsed["unit"] = unit or ""
                parsed["desc"] = "测量振动值"

        elif command == "气压读取" or command == "测量气压值":
            # 地址2760，Real类型
            if len(value_hex) == 8:
                b = bytes.fromhex(value_hex)
                val = struct.unpack(">f", b)[0]
                parsed["value"] = round(val, 2)
                parsed["unit"] = unit or "kPa"
                parsed["desc"] = "测量气压值"

        elif command == "控制温度给定值":
            # 地址2772，Real类型
            if len(value_hex) == 8:
                b = bytes.fromhex(value_hex)
                val = struct.unpack(">f", b)[0]
                parsed["value"] = round(val, 2)
                parsed["unit"] = unit or "℃"
                parsed["desc"] = "控制温度给定值"

        elif command == "控制湿度给定值":
            # 地址2776，Real类型
            if len(value_hex) == 8:
                b = bytes.fromhex(value_hex)
                val = struct.unpack(">f", b)[0]
                parsed["value"] = round(val, 2)
                parsed["unit"] = unit or "%RH"
                parsed["desc"] = "控制湿度给定值"

        elif command == "控制气压给定值":
            # 地址2784，Real类型
            if len(value_hex) == 8:
                b = bytes.fromhex(value_hex)
                val = struct.unpack(">f", b)[0]
                parsed["value"] = round(val, 2)
                parsed["unit"] = unit or "kPa"
                parsed["desc"] = "控制气压给定值"

        elif command == "恒定试验运行时间设置":
            # 地址2598，Real类型，单位：秒
            if len(value_hex) == 8:
                b = bytes.fromhex(value_hex)
                val = struct.unpack(">f", b)[0]
                parsed["value"] = round(val, 2)
                parsed["unit"] = unit or "秒"
                parsed["desc"] = "恒定试验运行时间设置"

        elif command == "控制温度报警上限":
            # 地址2350，Real类型
            if len(value_hex) == 8:
                b = bytes.fromhex(value_hex)
                val = struct.unpack(">f", b)[0]
                parsed["value"] = round(val, 2)
                parsed["unit"] = unit or "℃"
                parsed["desc"] = "控制温度报警上限"

        elif command == "控制温度报警下限":
            # 地址2354，Real类型
            if len(value_hex) == 8:
                b = bytes.fromhex(value_hex)
                val = struct.unpack(">f", b)[0]
                parsed["value"] = round(val, 2)
                parsed["unit"] = unit or "℃"
                parsed["desc"] = "控制温度报警下限"

        elif command == "控制温度预警上限":
            # 地址2358，Real类型
            if len(value_hex) == 8:
                b = bytes.fromhex(value_hex)
                val = struct.unpack(">f", b)[0]
                parsed["value"] = round(val, 2)
                parsed["unit"] = unit or "℃"
                parsed["desc"] = "控制温度预警上限"

        elif command == "控制温度预警下限":
            # 地址2362，Real类型
            if len(value_hex) == 8:
                b = bytes.fromhex(value_hex)
                val = struct.unpack(">f", b)[0]
                parsed["value"] = round(val, 2)
                parsed["unit"] = unit or "℃"
                parsed["desc"] = "控制温度预警下限"

        # ========== Int类型参数（2字节整数）==========
        elif command == "运行状态设置":
            # 地址2454，Int类型
            if len(value_hex) == 4:
                value_int = int(value_hex, 16)
                parsed["num_value"] = value_int
                if value_int == 0:
                    parsed["value"] = "停止"
                elif value_int == 1:
                    parsed["value"] = "运行"
                elif value_int == 2:
                    parsed["value"] = "程序暂停"
                else:
                    parsed["value"] = f"未知({value_int})"
                parsed["unit"] = unit or "0：停止 / 1：运行 / 2：程序暂停"
                parsed["desc"] = "运行状态设置"

        elif command == "运行状态读取":
            # 地址2488，Int类型
            if len(value_hex) == 4:
                value_int = int(value_hex, 16)
                parsed["num_value"] = value_int
                if value_int == 0:
                    parsed["value"] = "停止"
                elif value_int == 1:
                    parsed["value"] = "运行"
                elif value_int == 2:
                    parsed["value"] = "程序暂停"
                else:
                    parsed["value"] = f"未知({value_int})"
                parsed["unit"] = unit or "0：停止 / 1：运行 / 2：程序暂停"
                parsed["desc"] = "运行状态读取"

        elif command == "试验类型":
            # 地址2456，Int类型
            if len(value_hex) == 4:
                value_int = int(value_hex, 16)
                parsed["num_value"] = value_int
                type_map = {
                    0: "恒定温度试验",
                    10: "高低温试验",
                    1: "恒定湿热试验",
                    11: "交变湿热试验",
                    2: "恒定气压试验",
                    12: "温度气压综合试验",
                    14: "温度湿度气压综合试验",
                    5: "恒定温度湿度气压试验"
                }
                parsed["value"] = type_map.get(value_int, f"未知({value_int})")
                parsed["unit"] = unit or ""
                parsed["desc"] = "试验类型"

        elif command == "恒定速率":
            # 地址2382，Int类型
            if len(value_hex) == 4:
                value_int = int(value_hex, 16)
                parsed["num_value"] = value_int
                parsed["value"] = str(value_int)
                parsed["unit"] = unit or ""
                parsed["desc"] = "恒定速率"

        elif command == "程序号":
            # 地址2490，Int类型，范围0～90
            if len(value_hex) == 4:
                value_int = int(value_hex, 16)
                parsed["num_value"] = value_int
                parsed["value"] = str(value_int)
                parsed["unit"] = unit or "范围0～90"
                parsed["desc"] = "程序号"

        elif command == "外循环计数":
            # 地址2470，Int类型
            if len(value_hex) == 4:
                value_int = int(value_hex, 16)
                parsed["num_value"] = value_int
                parsed["value"] = str(value_int)
                parsed["unit"] = unit or ""
                parsed["desc"] = "外循环计数"

        elif command == "外循环次数":
            # 地址2484，Int类型
            if len(value_hex) == 4:
                value_int = int(value_hex, 16)
                parsed["num_value"] = value_int
                parsed["value"] = str(value_int)
                parsed["unit"] = unit or ""
                parsed["desc"] = "外循环次数"

        elif command == "内循环计数":
            # 地址2472，Int类型
            if len(value_hex) == 4:
                value_int = int(value_hex, 16)
                parsed["num_value"] = value_int
                parsed["value"] = str(value_int)
                parsed["unit"] = unit or ""
                parsed["desc"] = "内循环计数"

        elif command == "内循环次数":
            # 地址2482，Int类型
            if len(value_hex) == 4:
                value_int = int(value_hex, 16)
                parsed["num_value"] = value_int
                parsed["value"] = str(value_int)
                parsed["unit"] = unit or ""
                parsed["desc"] = "内循环次数"

        elif command == "程序段号":
            # 地址2474，Int类型
            if len(value_hex) == 4:
                value_int = int(value_hex, 16)
                parsed["num_value"] = value_int
                parsed["value"] = str(value_int)
                parsed["unit"] = unit or ""
                parsed["desc"] = "程序段号"

        elif command == "程序段数":
            # 地址2476，Int类型
            if len(value_hex) == 4:
                value_int = int(value_hex, 16)
                parsed["num_value"] = value_int
                parsed["value"] = str(value_int)
                parsed["unit"] = unit or ""
                parsed["desc"] = "程序段数"

        elif command == "系统时间年":
            # 地址2458，Int类型
            if len(value_hex) == 4:
                value_int = int(value_hex, 16)
                parsed["num_value"] = value_int
                parsed["value"] = str(value_int)
                parsed["unit"] = unit or "年"
                parsed["desc"] = "系统时间年"

        elif command == "系统时间月":
            # 地址2460，Int类型
            if len(value_hex) == 4:
                value_int = int(value_hex, 16)
                parsed["num_value"] = value_int
                parsed["value"] = str(value_int)
                parsed["unit"] = unit or "月"
                parsed["desc"] = "系统时间月"

        elif command == "系统时间日":
            # 地址2462，Int类型
            if len(value_hex) == 4:
                value_int = int(value_hex, 16)
                parsed["num_value"] = value_int
                parsed["value"] = str(value_int)
                parsed["unit"] = unit or "日"
                parsed["desc"] = "系统时间日"

        elif command == "系统时间时":
            # 地址2464，Int类型
            if len(value_hex) == 4:
                value_int = int(value_hex, 16)
                parsed["num_value"] = value_int
                parsed["value"] = str(value_int)
                parsed["unit"] = unit or "时"
                parsed["desc"] = "系统时间时"

        elif command == "系统时间分":
            # 地址2466，Int类型
            if len(value_hex) == 4:
                value_int = int(value_hex, 16)
                parsed["num_value"] = value_int
                parsed["value"] = str(value_int)
                parsed["unit"] = unit or "分"
                parsed["desc"] = "系统时间分"

        elif command == "系统时间秒":
            # 地址2468，Int类型
            if len(value_hex) == 4:
                value_int = int(value_hex, 16)
                parsed["num_value"] = value_int
                parsed["value"] = str(value_int)
                parsed["unit"] = unit or "秒"
                parsed["desc"] = "系统时间秒"

        else:
            parsed["desc"] = "默认Modbus2解析"

        return parsed

    except Exception as e:
        return {"error": f"解析异常: {e}"}
    

def parse_modbus3_response(response_hex: str, unit: str, command: str = "") -> Dict[str, Any]:
    """
    Modbus-3 解析逻辑（HUANSY环境试验箱）
    """
    try:
        if not response_hex or response_hex.startswith("通信失败"):
            return {"error": response_hex}

        data = response_hex.replace(" ", "").upper()
        if len(data) < 18:
            return {"error": "返回数据太短"}

        # 通用帧解析
        func_code = data[14:16]
        byte_count = int(data[16:18], 16)
        value_hex = data[18:18 + byte_count * 2]

        parsed = {
            "func_code": func_code,
            "byte_count": byte_count,
            "value_hex": value_hex,
        }

        # 命令分支
        if command == "运行程式号":
            if len(value_hex) >= 4:
                num_value = int(value_hex, 16)
                parsed["num_value"] = num_value
                parsed["value"] = str(num_value)
                parsed["unit"] = unit or ""
                parsed["desc"] = "运行程式号"

        elif command == "运行模式":
            if len(value_hex) >= 4:
                num_value = int(value_hex, 16)
                parsed["num_value"] = num_value
                parsed["value"] = "程式" if num_value == 0 else "定值" if num_value == 1 else f"未知({num_value})"
                parsed["unit"] = unit or "0:程式 1:定值"
                parsed["desc"] = "运行模式"

        elif command == "运行状态":
            if len(value_hex) >= 4:
                num_value = int(value_hex, 16)
                parsed["num_value"] = num_value
                if num_value == 0:
                    parsed["value"] = "停止"
                elif num_value == 1:
                    parsed["value"] = "运行"
                elif num_value == 2:
                    parsed["value"] = "暂停"
                else:
                    parsed["value"] = f"未知({num_value})"
                parsed["unit"] = unit or "0:停止 1：运行 2：暂停"
                parsed["desc"] = "运行状态"

        elif command == "温度测试值":
            if len(value_hex) >= 4:
                # 两位小数：16进制转10进制后除以100
                raw_value = int(value_hex, 16)
                # 处理有符号数（补码）
                if raw_value > 32767:
                    raw_value = raw_value - 65536
                if raw_value == -300:
                    parsed["value"] = "传感器断开或超过范围"
                    parsed["num_value"] = raw_value
                    parsed["error"] = True
                else:
                    temp_value = raw_value / 100.0
                    parsed["num_value"] = temp_value
                    parsed["value"] = f"{temp_value:.2f}℃"
                parsed["unit"] = unit or "℃"
                parsed["desc"] = "温度测试值（两位小数）"

        elif command == "温度设定值":
            if len(value_hex) >= 4:
                # 两位小数：16进制转10进制后除以100
                raw_value = int(value_hex, 16)
                if raw_value > 32767:
                    raw_value = raw_value - 65536
                temp_value = raw_value / 100.0
                parsed["num_value"] = temp_value
                parsed["value"] = f"{temp_value:.2f}℃"
                parsed["unit"] = unit or "℃"
                parsed["desc"] = "温度设定值（两位小数）"

        elif command == "温度出力":
            if len(value_hex) >= 4:
                # 一位小数：16进制转10进制后除以10
                raw_value = int(value_hex, 16)
                output_value = raw_value / 10.0
                parsed["num_value"] = output_value
                parsed["value"] = f"{output_value:.1f}%"
                parsed["unit"] = unit or "%"
                parsed["desc"] = "温度出力（一位小数）"

        elif command == "湿球温度测试值":
            if len(value_hex) >= 4:
                # 两位小数：16进制转10进制后除以100
                raw_value = int(value_hex, 16)
                if raw_value > 32767:
                    raw_value = raw_value - 65536
                if raw_value == -300:
                    parsed["value"] = "传感器断开或超过范围"
                    parsed["num_value"] = raw_value
                    parsed["error"] = True
                else:
                    temp_value = raw_value / 100.0
                    parsed["num_value"] = temp_value
                    parsed["value"] = f"{temp_value:.2f}℃"
                parsed["unit"] = unit or "℃"
                parsed["desc"] = "湿球温度测试值（两位小数）"

        elif command == "湿球温度设定值":
            if len(value_hex) >= 4:
                # 两位小数：16进制转10进制后除以100
                raw_value = int(value_hex, 16)
                if raw_value > 32767:
                    raw_value = raw_value - 65536
                temp_value = raw_value / 100.0
                parsed["num_value"] = temp_value
                parsed["value"] = f"{temp_value:.2f}℃"
                parsed["unit"] = unit or "℃"
                parsed["desc"] = "湿球温度设定值（两位小数）"

        elif command == "湿度测试值":
            if len(value_hex) >= 4:
                # 一位小数：16进制转10进制后除以10
                raw_value = int(value_hex, 16)
                if raw_value > 32767:
                    raw_value = raw_value - 65536
                if raw_value == -300:
                    parsed["value"] = "传感器断开或超过范围"
                    parsed["num_value"] = raw_value
                    parsed["error"] = True
                else:
                    humi_value = raw_value / 10.0
                    parsed["num_value"] = humi_value
                    parsed["value"] = f"{humi_value:.1f}%RH"
                parsed["unit"] = unit or "%RH"
                parsed["desc"] = "湿度测试值（一位小数）"

        elif command == "湿度设定值":
            if len(value_hex) >= 4:
                # 一位小数：16进制转10进制后除以10
                raw_value = int(value_hex, 16)
                if raw_value > 32767:
                    raw_value = raw_value - 65536
                humi_value = raw_value / 10.0
                parsed["num_value"] = humi_value
                parsed["value"] = f"{humi_value:.1f}%RH"
                parsed["unit"] = unit or "%RH"
                parsed["desc"] = "湿度设定值（一位小数）"

        elif command == "湿度出力":
            if len(value_hex) >= 4:
                # 一位小数：16进制转10进制后除以10
                raw_value = int(value_hex, 16)
                output_value = raw_value / 10.0
                parsed["num_value"] = output_value
                parsed["value"] = f"{output_value:.1f}%"
                parsed["unit"] = unit or "%"
                parsed["desc"] = "湿度出力（一位小数）"

        elif command == "运行PID组":
            if len(value_hex) >= 4:
                num_value = int(value_hex, 16)
                parsed["num_value"] = num_value
                parsed["value"] = str(num_value)
                parsed["unit"] = unit or ""
                parsed["desc"] = "运行PID组"

        elif command == "运行时间（小时）":
            if len(value_hex) >= 4:
                num_value = int(value_hex, 16)
                parsed["num_value"] = num_value
                parsed["value"] = f"{num_value}小时"
                parsed["unit"] = unit or "小时"
                parsed["desc"] = "运行时间（小时）"

        elif command == "运行时间（分钟）":
            if len(value_hex) >= 4:
                num_value = int(value_hex, 16)
                parsed["num_value"] = num_value
                parsed["value"] = f"{num_value}分钟"
                parsed["unit"] = unit or "分钟"
                parsed["desc"] = "运行时间（分钟）"

        elif command == "程式运行段号":
            if len(value_hex) >= 4:
                num_value = int(value_hex, 16)
                parsed["num_value"] = num_value
                parsed["value"] = str(num_value)
                parsed["unit"] = unit or ""
                parsed["desc"] = "程式运行段号"

        elif command == "温湿度/单温标志":
            if len(value_hex) >= 4:
                num_value = int(value_hex, 16)
                parsed["num_value"] = num_value
                parsed["value"] = "温湿度" if num_value == 0 else "单温度" if num_value == 1 else f"未知({num_value})"
                parsed["unit"] = unit or "0：温湿度 1：单温度"
                parsed["desc"] = "温湿度/单温标志"

        elif command == "使用授权标志":
            if len(value_hex) >= 4:
                num_value = int(value_hex, 16)
                parsed["num_value"] = num_value
                parsed["value"] = "正常使用" if num_value == 0 else "使用限制" if num_value == 1 else f"未知({num_value})"
                parsed["unit"] = unit or "0：正常使用 1：使用限制"
                parsed["desc"] = "使用授权标志"

        elif command == "定值温度设定值":
            if len(value_hex) >= 4:
                # 两位小数：16进制转10进制后除以100
                raw_value = int(value_hex, 16)
                if raw_value > 32767:
                    raw_value = raw_value - 65536
                temp_value = raw_value / 100.0
                parsed["num_value"] = temp_value
                parsed["value"] = f"{temp_value:.2f}℃"
                parsed["unit"] = unit or "℃"
                parsed["desc"] = "定值温度设定值（两位小数）"

        elif command == "定值湿度设定值":
            if len(value_hex) >= 4:
                # 一位小数：16进制转10进制后除以10
                raw_value = int(value_hex, 16)
                if raw_value > 32767:
                    raw_value = raw_value - 65536
                humi_value = raw_value / 10.0
                parsed["num_value"] = humi_value
                parsed["value"] = f"{humi_value:.1f}%RH"
                parsed["unit"] = unit or "%RH"
                parsed["desc"] = "定值湿度设定值（一位小数）"

        elif command == "设定运行程式号":
            if len(value_hex) >= 4:
                num_value = int(value_hex, 16)
                parsed["num_value"] = num_value
                parsed["value"] = str(num_value)
                parsed["unit"] = unit or "1-120"
                parsed["desc"] = "设定运行程式号"

        elif command == "设定运行状态":
            if len(value_hex) >= 4:
                num_value = int(value_hex, 16)
                parsed["num_value"] = num_value
                if num_value == 0:
                    parsed["value"] = "停止"
                elif num_value == 1:
                    parsed["value"] = "运行（重新运行）"
                elif num_value == 2:
                    parsed["value"] = "暂停"
                elif num_value == 3:
                    parsed["value"] = "继续运行"
                else:
                    parsed["value"] = f"未知({num_value})"
                parsed["unit"] = unit or "0:停止 1:运行（重新运行） 2:暂停 3:继续运行"
                parsed["desc"] = "设定运行状态"

        elif command == "运行时间：小时":
            if len(value_hex) >= 4:
                num_value = int(value_hex, 16)
                parsed["num_value"] = num_value
                parsed["value"] = f"{num_value}小时"
                parsed["unit"] = unit or "小时"
                parsed["desc"] = "运行时间：小时"

        elif command == "运行时间：分钟":
            if len(value_hex) >= 4:
                num_value = int(value_hex, 16)
                parsed["num_value"] = num_value
                parsed["value"] = f"{num_value}分钟"
                parsed["unit"] = unit or "分钟"
                parsed["desc"] = "运行时间：分钟"

        elif command == "温度箭头":
            if len(value_hex) >= 4:
                num_value = int(value_hex, 16)
                parsed["num_value"] = num_value
                if num_value == 1:
                    parsed["value"] = "上升"
                elif num_value == 2:
                    parsed["value"] = "保持"
                elif num_value == 3:
                    parsed["value"] = "下降"
                elif num_value == 4:
                    parsed["value"] = "无效"
                else:
                    parsed["value"] = f"未知({num_value})"
                parsed["unit"] = unit or "1:上升 2:保持 3:下降 4:无效"
                parsed["desc"] = "温度箭头"

        elif command == "湿度箭头" or command == "湿度箭头 ":
            if len(value_hex) >= 4:
                num_value = int(value_hex, 16)
                parsed["num_value"] = num_value
                if num_value == 1:
                    parsed["value"] = "上升"
                elif num_value == 2:
                    parsed["value"] = "保持"
                elif num_value == 3:
                    parsed["value"] = "下降"
                elif num_value == 4:
                    parsed["value"] = "无效"
                else:
                    parsed["value"] = f"未知({num_value})"
                parsed["unit"] = unit or "1:上升 2:保持 3:下降 4:无效"
                parsed["desc"] = "湿度箭头"

        elif command == "T-AT" or command == "T-AT ":
            if len(value_hex) >= 4:
                num_value = int(value_hex, 16)
                parsed["num_value"] = num_value
                parsed["value"] = "不在温度整定状态" if num_value == 0 else "在温度整定状态" if num_value == 1 else f"未知({num_value})"
                parsed["unit"] = unit
                parsed["desc"] = "T-AT温度整定状态"

        elif command == "H-AT":
            if len(value_hex) >= 4:
                num_value = int(value_hex, 16)
                parsed["num_value"] = num_value
                parsed["value"] = "不在湿度整定状态" if num_value == 0 else "在湿度整定状态" if num_value == 1 else f"未知({num_value})"
                parsed["unit"] = unit
                parsed["desc"] = "H-AT湿度整定状态"

        else:
            # 默认通用解析
            parsed["desc"] = "默认Modbus3解析"
            if len(value_hex) >= 4:
                try:
                    parsed["value"] = int(value_hex, 16)
                except:
                    parsed["raw"] = value_hex
            parsed["unit"] = unit

        return parsed

    except Exception as e:
        return {"error": f"解析异常: {e}"}




def parse_modbus_response_by_type(protocol: str, response_hex: str, unit: str, command: str = ""):
    """根据modbus类型调用不同解析逻辑"""
    if protocol == "modbus-1":
        return parse_modbus1_response(response_hex, unit, command)
    elif protocol == "modbus-2":
        return parse_modbus2_response(response_hex, unit, command)
    elif protocol == "modbus-3":
        return parse_modbus3_response(response_hex, unit, command)
    else:
        return {"error": f"未知的Modbus类型: {protocol}"}




def send_sten_command(ip: str, port: int, cmd: str, timeout=3) -> str:
    """向 STEN UDP 设备单播发送文本命令（会自动添加 CRLF），返回接收的字符串或 '通信失败:'"""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(timeout)
            target = (ip, int(port))
            # 把命令加上回车换行
            payload = (cmd + "\r\n").encode()
            s.sendto(payload, target)
            data, _ = s.recvfrom(2048)
            response = data.decode(errors="ignore").strip()
            log_manager.log_device(f"{ip}:{port}", f"STEN命令: {cmd}", f"响应: {response[:50]}...")
            return response
    except Exception as e:
        error_msg = f"通信失败: {e}"
        log_manager.log_device(f"{ip}:{port}", f"STEN命令: {cmd}", error=str(e))
        return error_msg


def parse_sten_response(protocol: str, response: str, unit: str, name: str) -> Dict[str, Any]:
    """
    STEN 协议数据解析函数（支持4个参数）
    protocol: 协议类型字符串（目前保留用于扩展）
    response: 设备返回的原始数据
    unit: 单位（如 ℃, %RH）
    name: 命令名称，用于确定解析逻辑
    """
    parsed = {}

    try:
        if not response or response.startswith("通信失败"):
            return {"error": response, "command": name}

        data = response.strip()
        
        # ✅ 检查是否为错误响应（NA: 开头）
        if data.startswith("NA:"):
            error_detail = data[3:].strip()  # 提取 NA: 后面的错误详情
            parsed["error"] = f"设备错误: {error_detail}"
            parsed["error_type"] = "NA"
            parsed["error_detail"] = error_detail
            parsed["desc"] = "STEN错误响应"
            parsed["raw"] = data
            parsed["command"] = name
            parsed["unit"] = unit
            return parsed

        # ✅ 按逗号分割多个值
        values = [x.strip() for x in data.split(",") if x.strip()]
        parsed["raw"] = data
        parsed["values"] = values  # 保存所有分割后的值
        parsed["value_count"] = len(values)

        # ✅ 根据命令名称采用不同解析逻辑
        if name == "TEMP?":
            # TEMP? 返回格式: 49.9,50.0,185.0,-45.0 (当前温度,设定温度,上限,下限)
            try:
                if len(values) >= 1:
                    parsed["current_temp"] = float(values[0])
                    parsed["value"] = float(values[0])
                    parsed["value_dec"] = int(float(values[0]) * 10)
                if len(values) >= 2:
                    parsed["set_temp"] = float(values[1])
                if len(values) >= 3:
                    parsed["upper_limit"] = float(values[2])
                if len(values) >= 4:
                    parsed["lower_limit"] = float(values[3])
                parsed["unit"] = unit or "℃"
                parsed["desc"] = "温度数据解析"
            except Exception as e:
                parsed["desc"] = f"温度解析失败: {e}"

        elif name == "HUMI?":
            # HUMI? 可能返回多个值
            try:
                if len(values) >= 1:
                    parsed["value"] = float(values[0])
                    parsed["value_dec"] = int(float(values[0]) * 10)
                parsed["unit"] = unit or "%RH"
                parsed["desc"] = "湿度数据解析"
            except Exception as e:
                parsed["desc"] = f"湿度解析失败: {e}"

        elif name == "MON?":
            # MON? 返回格式: 49.9,0,CONSTANT,0 (温度,湿度,模式,状态)
            try:
                if len(values) >= 1:
                    parsed["temp"] = float(values[0]) if values[0].replace(".", "").replace("-", "").isdigit() else values[0]
                if len(values) >= 2:
                    parsed["humi"] = float(values[1]) if values[1].replace(".", "").isdigit() else values[1]
                if len(values) >= 3:
                    parsed["mode"] = values[2]
                if len(values) >= 4:
                    status_val = values[3]
                    parsed["value_dec"] = int(status_val) if status_val.isdigit() else None
                    if status_val == "1":
                        parsed["STAT"] = "运行"
                    elif status_val == "0":
                        parsed["STAT"] = "停止"
                    else:
                        parsed["STAT"] = f"未知({status_val})"
                    parsed["value"] = parsed.get("value_dec")
                parsed["desc"] = "运行状态解析"
                parsed["unit"] = "0：停止 / 1：运行"
            except Exception as e:
                parsed["desc"] = f"状态解析失败: {e}"

        elif name == "TYPE?":
            # TYPE? 返回格式: T,T,SCP220 701.50,185.0
            parsed["desc"] = "设备类型信息"
            if len(values) >= 1:
                parsed["type1"] = values[0]
            if len(values) >= 2:
                parsed["type2"] = values[1]
            if len(values) >= 3:
                parsed["model"] = values[2]
            if len(values) >= 4:
                parsed["spec"] = values[3]

        elif name == "TIMER USE?":
            # TIMER USE? 返回格式: 2,1,2
            parsed["desc"] = "定时器使用信息"
            if len(values) >= 1:
                parsed["timer1"] = values[0]
            if len(values) >= 2:
                parsed["timer2"] = values[1]
            if len(values) >= 3:
                parsed["timer3"] = values[2]

        elif name == "DATE?":
            # DATE? 返回格式: 25.10/27 (年.月/日)
            parsed["desc"] = "日期信息"
            parsed["date"] = data
            parsed["value"] = data

        elif name == "TIME?":
            # TIME? 返回格式: 12:2:53 (时:分:秒)
            parsed["desc"] = "时间信息"
            parsed["time"] = data
            parsed["value"] = data

        elif name == "MODE?":
            # MODE? 返回格式: CONSTANT
            parsed["desc"] = "运行模式"
            parsed["mode"] = data
            parsed["value"] = data

        elif name == "SET?":
            # SET? 返回格式: REF9
            parsed["desc"] = "设定参数"
            parsed["setting"] = data
            parsed["value"] = data

        elif name == "RELAY?":
            # RELAY? 返回格式: 0
            parsed["desc"] = "继电器状态"
            try:
                parsed["value"] = int(data)
                parsed["relay_status"] = "开" if int(data) == 1 else "关"
            except:
                parsed["value"] = data

        elif name == "%?":
            # %? 返回格式: 1,33 (程序号,步骤号)
            parsed["desc"] = "程序进度信息"
            if len(values) >= 1:
                parsed["program_no"] = values[0]
            if len(values) >= 2:
                parsed["step_no"] = values[1]

        elif name == "RUN PRGM MON?":
            # RUN PRGM MON? 返回格式: 3,TEMP0.0,TIME0:00,1
            parsed["desc"] = "程序运行监控"
            if len(values) >= 1:
                parsed["step"] = values[0]
            if len(values) >= 2:
                parsed["temp_info"] = values[1]
            if len(values) >= 3:
                parsed["time_info"] = values[2]
            if len(values) >= 4:
                parsed["status"] = values[3]

        elif name == "RUN PRGM?":
            # RUN PRGM? 返回格式: TEMP 0.0 GOTEMP 0.0 TIME 0:00 REF9
            parsed["desc"] = "程序运行信息"
            parsed["program_info"] = data
            parsed["value"] = data

        elif name == "SRQ?":
            # SRQ? 返回格式: 00000000
            parsed["desc"] = "服务请求状态"
            parsed["srq"] = data
            parsed["value"] = data

        elif name == "MASK?":
            # MASK? 返回格式: 00000000
            parsed["desc"] = "掩码设置"
            parsed["mask"] = data
            parsed["value"] = data

        elif name == "TIMER ON?":
            # TIMER ON? 返回格式: 0
            parsed["desc"] = "定时器开关"
            try:
                parsed["value"] = int(data)
                parsed["timer_on"] = "开" if int(data) == 1 else "关"
            except:
                parsed["value"] = data

        elif name == "ALARM?":
            # ALARM? 返回格式: 0
            parsed["desc"] = "报警状态"
            try:
                parsed["value"] = int(data)
                parsed["alarm"] = "有报警" if int(data) == 1 else "无报警"
            except:
                parsed["value"] = data

        elif name == "KEYPROTECT?":
            # KEYPROTECT? 返回格式: OFF
            parsed["desc"] = "按键保护状态"
            parsed["keyprotect"] = data
            parsed["value"] = data

        elif name == "ROM?":
            # ROM? 返回格式: EL/U 701.50
            parsed["desc"] = "ROM版本信息"
            parsed["rom_version"] = data
            parsed["value"] = data

        else:
            # ✅ 默认通用解析
            parsed["desc"] = "默认STEN解析"
            if len(values) == 1:
                # 单值情况，尝试转换为数字
                try:
                    parsed["value"] = float(values[0])
                    parsed["value_dec"] = int(float(values[0]) * 10)
                except Exception:
                    parsed["value"] = values[0]  # 保留字符串
            else:
                # 多值情况，保留第一个值作为主值
                parsed["value"] = values[0] if values else None
            parsed["unit"] = unit

        return parsed

    except Exception as e:
        return {"error": f"STEN解析异常: {e}", "command": name, "raw": response}


# ---------------------------
# Flask API
# ---------------------------


app = Flask(__name__)
if not os.path.exists("db.json"):
    with open("db.json", "w", encoding="utf-8") as f:
        json.dump({"models": [], "departments": []}, f, ensure_ascii=False, indent=2)

CORS(app)

# 添加请求日志中间件
@app.before_request
def log_request_info():
    """记录每个请求的信息"""
    log_manager.log_request(request.method, request.path)

@app.after_request
def log_response_info(response):
    """记录响应状态"""
    log_manager.log_request(request.method, request.path, response.status_code)
    return response

@app.errorhandler(Exception)
def handle_exception(e):
    """捕获并记录所有未处理的异常"""
    log_manager.log_request(request.method, request.path, error=str(e))
    return jsonify({"error": "服务器内部错误", "message": str(e)}), 500

# 单设备批量执行接口
@app.route("/<device_code>/run_all", methods=["GET"])
def api_run_all(device_code):
    with devices_lock:
        dev = devices.get(device_code)
        if not dev:
            return jsonify({"error": f"设备 {device_code} 未找到"}), 404
        dev_copy = json.loads(json.dumps(dev))

    protocol = dev_copy.get("protocol", "").lower()
    ip = dev_copy.get("ip")
    port = dev_copy.get("port")
    res_list = []
    
    # ✅ 设备离线检测：前2条命令超时计数
    timeout_count = 0
    is_device_offline = False
    
    for idx, cmd in enumerate(dev_copy.get("commands", [])):
        # ✅ 如果设备已判定离线，跳过后续命令
        if is_device_offline:
            res_list.append({
                "command": cmd.get("name"),
                "skipped": True,
                "reason": "设备离线，已跳过"
            })
            continue
        
        name = cmd.get("name")
        unit = cmd.get("unit", "")
        
        if protocol.startswith("modbus"):
            cmd_hex = cmd.get("hex", "")
            resp = send_modbus_command(ip, port, cmd_hex, timeout=3)  # 超时3秒
            parsed = parse_modbus_response_by_type(protocol, resp, unit, name)
            
            # ✅ 检测前2条命令是否超时
            if idx < 2 and (resp.startswith("通信失败") or parsed.get("error")):
                timeout_count += 1
                if timeout_count >= 2:
                    is_device_offline = True
                    parsed["device_offline"] = True
            
            res_list.append({
                "command": name,
                "request": cmd_hex,
                "response": resp,
                "parsed": parsed
            })
            
        elif protocol == "sten":
            cmd_text = cmd.get("cmd", "")
            resp = send_sten_command(ip, port, cmd_text, timeout=3)  # 超时3秒
            parsed = parse_sten_response(protocol, resp, unit, name)
            
            # ✅ 检测前2条命令是否超时
            if idx < 2 and (resp.startswith("通信失败") or parsed.get("error_type") != "NA"):
                # 注意：STEN的NA:错误不算通信超时，只有真正的socket超时才算
                if resp.startswith("通信失败"):
                    timeout_count += 1
                    if timeout_count >= 2:
                        is_device_offline = True
                        parsed["device_offline"] = True
            
            res_list.append({
                "command": name,
                "request": cmd_text,
                "response": resp,
                "parsed": parsed
            })
        else:
            res_list.append({
                "command": name,
                "error": "未知协议"
            })
    
    return jsonify({
        "device_code": device_code,
        "protocol": protocol,
        "ip": ip,
        "port": port,
        "is_offline": is_device_offline,
        "result_count": len(res_list),
        "results": res_list
    })

# 🆕 获取设备列表接口（不执行命令，仅返回设备编码列表）
@app.route("/devices/list", methods=["GET"])
def api_get_devices_list():
    """获取所有设备编码列表（不执行命令）"""
    with devices_lock:
        device_codes = list(devices.keys())
    return jsonify({
        "device_count": len(device_codes),
        "device_codes": device_codes
    })

# 所有设备批量执行接口
@app.route("/run_all", methods=["GET"])
def api_run_all_all_devices():
    results = []
    with devices_lock:
        for device_code, dev in devices.items():
            dev_copy = json.loads(json.dumps(dev))
            protocol = dev_copy.get("protocol", "").lower()
            ip = dev_copy.get("ip")
            port = dev_copy.get("port")
            res_list = []
            
            # ✅ 设备离线检测：前2条命令超时计数
            timeout_count = 0
            is_device_offline = False
            
            for idx, cmd in enumerate(dev_copy.get("commands", [])):
                # ✅ 如果设备已判定离线，跳过后续命令
                if is_device_offline:
                    res_list.append({
                        "command": cmd.get("name"),
                        "skipped": True,
                        "reason": "设备离线，已跳过"
                    })
                    continue
                
                name = cmd.get("name")
                unit = cmd.get("unit", "")
                
                if protocol.startswith("modbus"):
                    cmd_hex = cmd.get("hex", "")
                    resp = send_modbus_command(ip, port, cmd_hex, timeout=3)
                    parsed = parse_modbus_response_by_type(protocol, resp, unit, name)
                    
                    # ✅ 检测前2条命令是否超时
                    if idx < 2 and (resp.startswith("通信失败") or parsed.get("error")):
                        timeout_count += 1
                        if timeout_count >= 2:
                            is_device_offline = True
                            parsed["device_offline"] = True
                    
                    res_list.append({
                        "command": name,
                        "request": cmd_hex,
                        "response": resp,
                        "parsed": parsed
                    })
                    
                elif protocol == "sten":
                    cmd_text = cmd.get("cmd", "")
                    resp = send_sten_command(ip, port, cmd_text, timeout=3)
                    parsed = parse_sten_response(protocol, resp, unit, name)
                    
                    # ✅ 检测前2条命令是否超时（注意：STEN的NA:错误不算通信超时）
                    if idx < 2 and resp.startswith("通信失败"):
                        timeout_count += 1
                        if timeout_count >= 2:
                            is_device_offline = True
                            parsed["device_offline"] = True
                    
                    res_list.append({
                        "command": name,
                        "request": cmd_text,
                        "response": resp,
                        "parsed": parsed
                    })
                else:
                    res_list.append({
                        "command": name,
                        "error": "未知协议"
                    })
            
            results.append({
                "device_code": device_code,
                "protocol": protocol,
                "ip": ip,
                "port": port,
                "is_offline": is_device_offline,
                "result_count": len(res_list),
                "results": res_list
            })
    
    return jsonify({
        "device_count": len(results),
        "devices": results
    })


# ===================== 新增接口：保存配置 & 获取配置 =====================
DB_FILE = "db.json"

@app.route("/save_devices", methods=["POST"])
def save_devices_api():
    data = request.get_json()
    with open("devices.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return jsonify({"message": "devices.json 已更新"}), 200

@app.route("/save_db", methods=["POST"])
def save_db():
    """保存基础数据（机型、项目、部门）到 db.json"""
    try:
        print("📩 收到 /save_db 请求")
        data = request.get_json(force=True)
        if not isinstance(data, dict):
            return jsonify({"error": "请求数据必须是 JSON 对象"}), 400
        # 确保字段存在
        data.setdefault("models", [])
        data.setdefault("projects", [])
        data.setdefault("departments", [])

        # 如果 incoming 数据为空，则尝试读取已有的 db.json，保留已有非空字段，避免误覆盖
        existing = None
        try:
            if os.path.exists(DB_FILE):
                with open(DB_FILE, 'r', encoding='utf-8') as ef:
                    existing = json.load(ef)
        except Exception as e:
            print("⚠️ 读取现有 db.json 失败，继续采用传入数据：", e)

        merged = {"models": [], "projects": [], "departments": []}
        # 如果传入为空但现有有数据，保留现有数据；否则使用传入（可能为空）
        if (not data.get('models')) and existing and isinstance(existing.get('models'), list) and existing.get('models'):
            merged['models'] = existing.get('models')
        else:
            merged['models'] = data.get('models', [])

        if (not data.get('projects')) and existing and isinstance(existing.get('projects'), list) and existing.get('projects'):
            merged['projects'] = existing.get('projects')
        else:
            merged['projects'] = data.get('projects', [])

        if (not data.get('departments')) and existing and isinstance(existing.get('departments'), list) and existing.get('departments'):
            merged['departments'] = existing.get('departments')
        else:
            merged['departments'] = data.get('departments', [])

        # 去重并保持顺序（先保留已有顺序，再追加新项）
        def unique_preserve(seq):
            seen = set()
            out = []
            for x in seq:
                if x not in seen:
                    seen.add(x)
                    out.append(x)
            return out

        merged['models'] = unique_preserve(merged['models'])
        
        # 处理 projects: 支持字符串或对象格式
        def normalize_projects(projects):
            normalized = []
            seen_names = set()
            for item in projects:
                if isinstance(item, str):
                    # 字符串格式，转换为对象格式
                    if item not in seen_names:
                        normalized.append({"name": item, "fee": 0, "unit": "元/H"})
                        seen_names.add(item)
                elif isinstance(item, dict) and 'name' in item:
                    # 对象格式，保持原样
                    if item['name'] not in seen_names:
                        normalized.append({
                            "name": item['name'],
                            "fee": item.get('fee', 0),
                            "unit": item.get('unit', '元/H')
                        })
                        seen_names.add(item['name'])
            return normalized
        
        merged['projects'] = normalize_projects(merged['projects'])
        merged['departments'] = unique_preserve(merged['departments'])

        # 最终写入 merged 数据
        with open(DB_FILE, "w", encoding="utf-8") as f:
            json.dump(merged, f, ensure_ascii=False, indent=2)

        # print("✅ db.json 已更新 (merged):", merged)
        return jsonify({"message": "基础数据已保存", "saved": merged}), 200
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500




@app.route("/load_db", methods=["GET"])
def load_db():
    """加载基础数据（机型、项目、部门）"""
    try:
        with open("db.json", "r", encoding="utf-8") as f:
            data = json.load(f)
        # 确保结构完整
        if not isinstance(data, dict):
            data = {"models": [], "projects": [], "departments": []}
        if "models" not in data: data["models"] = []
        if "projects" not in data: data["projects"] = []
        if "departments" not in data: data["departments"] = []
        
        # 规范化 projects 格式（兼容旧格式字符串数组）
        normalized_projects = []
        for item in data["projects"]:
            if isinstance(item, str):
                normalized_projects.append({"name": item, "fee": 0, "unit": "元/H"})
            elif isinstance(item, dict) and 'name' in item:
                normalized_projects.append({
                    "name": item['name'],
                    "fee": item.get('fee', 0),
                    "unit": item.get('unit', '元/H')
                })
        data["projects"] = normalized_projects
        
    except FileNotFoundError:
        data = {"models": [], "projects": [], "departments": []}
    except Exception as e:
        print("⚠️ 读取 db.json 出错:", e)
        data = {"models": [], "projects": [], "departments": []}

    return jsonify(data)

# 新增实验管理API接口
@app.route("/experiment/start", methods=["POST"])
def start_experiment_api():
    """开始实验API"""
    try:
        data = request.get_json()
        device_code = data.get('device_code')
        model = data.get('model')
        project = data.get('project')
        dept = data.get('dept')
        start_time = data.get('start_time')
        plan_end_time = data.get('plan_end_time')
        remarks = data.get('remarks', '')
        plan_duration_seconds = data.get('plan_duration_seconds', 0)
        plan_duration_text = data.get('plan_duration_text', '')
        
        # 验证必填字段
        if not all([device_code, model, project, dept, start_time, plan_end_time]):
            return jsonify({"error": "缺少必填字段"}), 400
        
        # 保存到数据库
        result = save_experiment_record(device_code, model, project, dept, start_time, plan_end_time, remarks, plan_duration_seconds, plan_duration_text)
        
        if result.get('error'):
            return jsonify(result), 500
        
        return jsonify({
            "message": "实验开始记录已保存",
            "record_id": result.get('record_id'),
            "device_code": device_code,
            "start_time": start_time,
            "plan_duration_text": plan_duration_text
        })
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/experiment/end", methods=["POST"])
def end_experiment_api():
    """结束实验API"""
    try:
        data = request.get_json()
        device_code = data.get('device_code')
        end_time = data.get('end_time')
        completion_percentage = data.get('completion_percentage', 0)
        duration_seconds = data.get('duration_seconds', 0)
        duration_text = data.get('duration_text', '')
        status = data.get('status', 'COMPLETED')  # COMPLETED 或 STOPPED
        is_auto_ended = data.get('is_auto_ended', 'N')  # 🆕 添加自动结束标识
        
        # 验证必填字段
        if not all([device_code, end_time]):
            return jsonify({"error": "缺少必填字段"}), 400
        
        # 🆕 验证 is_auto_ended 字段值
        if is_auto_ended not in ['Y', 'N']:
            is_auto_ended = 'N'  # 默认为手动结束
        # 更新数据库记录，优先使用 record_id（若前端提供）以确保能正确更新目标记录
        record_id = data.get('record_id')
        result = update_experiment_end(device_code, end_time, completion_percentage, duration_seconds, status, is_auto_ended, record_id, duration_text)

        if result.get('error'):
            return jsonify(result), 500
        
        return jsonify({
            "message": "实验结束记录已更新",
            "rows_affected": result.get('rows_affected'),
            "device_code": device_code,
            "end_time": end_time,
            "is_auto_ended": is_auto_ended,  # 🆕 返回自动结束标识，便于前端确认
            "status": status
        })
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/experiment/update_remarks", methods=["POST"])
def update_experiment_remarks():
    """更新实验备注API"""
    try:
        data = request.get_json()
        device_code = data.get('device_code')
        remarks = data.get('remarks', '')
        
        # 验证必填字段
        if not device_code:
            return jsonify({"error": "设备编码不能为空"}), 400
        
        # 更新数据库中最新的运行中实验记录的备注
        result = update_experiment_remarks_db(device_code, remarks)
        
        if result.get('error'):
            return jsonify(result), 500
        
        return jsonify({
            "message": "实验备注已更新",
            "rows_affected": result.get('rows_affected'),
            "device_code": device_code,
            "remarks": remarks
        })
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/experiment/status/<device_code>", methods=["GET"])
def get_experiment_status(device_code):
    """获取设备当前实验状态API"""
    try:
        result = get_current_experiment_status(device_code)
        
        if result.get('error'):
            return jsonify(result), 500
        
        return jsonify(result)
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/experiment/status_all", methods=["GET"])
def get_all_experiments_status():
    """获取所有设备的当前实验状态API"""
    try:
        with devices_lock:
            device_codes = list(devices.keys())
        
        results = {}
        for device_code in device_codes:
            status = get_current_experiment_status(device_code)
            if not status.get('error'):
                results[device_code] = status
        
        return jsonify({
            "device_count": len(results),
            "experiments": results
        })
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/devices/refresh_intervals", methods=["GET"])
def get_devices_refresh_intervals():
    """获取所有设备的刷新间隔设置API"""
    try:
        # 🔄 每次请求都重新从文件加载最新配置，确保数据实时性
        current_devices = load_devices()
        
        intervals = {}
        detail_intervals = {}
        for device_code, device_config in current_devices.items():
            intervals[device_code] = device_config.get('interval', 5)  # 默认5秒
            detail_intervals[device_code] = device_config.get('detail_interval', 10)  # 默认10秒
            # print(f"设备 {device_code}: interval={intervals[device_code]}, detail_interval={detail_intervals[device_code]}")
        
        result = {
            "refresh_intervals": intervals,
            "detail_intervals": detail_intervals
        }
        # print("返回的间隔配置:", result)
        
        return jsonify(result)
        
    except Exception as e:
        print(f"获取刷新间隔配置失败: {e}")
        return jsonify({"error": str(e)}), 500

@app.route("/experiment/count_by_year", methods=["GET"])
def get_experiment_count_by_year():
    """获取当前年度实验总次数API"""
    conn = None
    cursor = None
    try:
        conn = get_oracle_connection()
        if not conn:
            # 数据库连接失败时返回200和默认值
            from datetime import datetime
            return jsonify({
                "year": datetime.now().year,
                "count": 0
            }), 200
        
        cursor = conn.cursor()
        
        # 获取当前年份
        from datetime import datetime
        current_year = datetime.now().year
        
        # 统计当前年份的实验记录数
        sql = """
        SELECT COUNT(*) as total_count
        FROM LAB_EXPERIMENT_RECORDS
        WHERE EXTRACT(YEAR FROM START_TIME) = :year
        """
        
        cursor.execute(sql, {'year': current_year})
        result = cursor.fetchone()
        count = result[0] if result else 0
        
        return jsonify({
            "year": current_year,
            "count": int(count) if count else 0
        })
        
    except Exception as e:
        print(f"❌ 统计年度实验次数失败: {e}")
        import traceback
        traceback.print_exc()
        # 出错时返回200和默认值,避免前端报错
        from datetime import datetime
        return jsonify({
            "year": datetime.now().year,
            "count": 0
        }), 200
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

@app.route("/experiment/count_by_month", methods=["GET"])
def get_experiment_count_by_month():
    """获取当前年度每月实验次数统计API"""
    conn = None
    cursor = None
    try:
        # 获取当前年份和月份
        from datetime import datetime
        current_year = datetime.now().year
        current_month = datetime.now().month
        
        conn = get_oracle_connection()
        if not conn:
            # 数据库连接失败时返回空数据
            data = []
            for month in range(1, current_month + 1):
                data.append({"month": month, "count": 0})
            return jsonify({
                "year": current_year,
                "current_month": current_month,
                "data": data
            }), 200
        
        cursor = conn.cursor()
        
        # 统计当前年份每月的实验记录数
        sql = """
        SELECT 
            EXTRACT(MONTH FROM START_TIME) as month,
            COUNT(*) as count
        FROM LAB_EXPERIMENT_RECORDS
        WHERE EXTRACT(YEAR FROM START_TIME) = :year
        GROUP BY EXTRACT(MONTH FROM START_TIME)
        ORDER BY month
        """
        
        cursor.execute(sql, {'year': current_year})
        results = cursor.fetchall()
        
        # 构建1月到当前月份的完整数据（缺失的月份填充0）
        month_data = {}
        if results:
            for row in results:
                month_data[int(row[0])] = int(row[1])
        
        # 生成1到当前月份的数组，缺失月份填充0
        data = []
        for month in range(1, current_month + 1):
            data.append({
                "month": month,
                "count": month_data.get(month, 0)
            })
        
        return jsonify({
            "year": current_year,
            "current_month": current_month,
            "data": data
        })
        
    except Exception as e:
        print(f"❌ 统计每月实验次数失败: {e}")
        import traceback
        traceback.print_exc()
        # 出错时返回空数据
        from datetime import datetime
        current_year = datetime.now().year
        current_month = datetime.now().month
        data = []
        for month in range(1, current_month + 1):
            data.append({"month": month, "count": 0})
        return jsonify({
            "year": current_year,
            "current_month": current_month,
            "data": data
        }), 200
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

@app.route("/experiment/count_by_project", methods=["GET"])
def get_experiment_count_by_project():
    """获取当前年度实验类型分布统计API"""
    conn = None
    cursor = None
    try:
        # 获取当前年份
        from datetime import datetime
        current_year = datetime.now().year
        
        conn = get_oracle_connection()
        if not conn:
            # 数据库连接失败时返回空数据
            return jsonify({
                "year": current_year,
                "data": []
            }), 200
        
        cursor = conn.cursor()
        
        # 统计当前年份各实验类型的记录数
        sql = """
        SELECT 
            EXPERIMENT_PROJECT as project,
            COUNT(*) as count
        FROM LAB_EXPERIMENT_RECORDS
        WHERE EXTRACT(YEAR FROM START_TIME) = :year
            AND EXPERIMENT_PROJECT IS NOT NULL
        GROUP BY EXPERIMENT_PROJECT
        ORDER BY count DESC
        """
        
        cursor.execute(sql, {'year': current_year})
        results = cursor.fetchall()
        
        # 从 db.json 加载项目费用信息
        project_fees = {}
        project_units = {}
        try:
            with open("db.json", "r", encoding="utf-8") as f:
                db_data = json.load(f)
                for item in db_data.get("projects", []):
                    if isinstance(item, dict) and 'name' in item:
                        project_fees[item['name']] = item.get('fee', 0)
                        project_units[item['name']] = item.get('unit', '元/H')
        except Exception as e:
            print(f"⚠️ 加载项目费用信息失败: {e}")
        
        # 构建数据数组，包含费用信息
        data = []
        if results:
            for row in results:
                project_name = row[0] if row[0] else "未分类"
                count = int(row[1])
                fee = project_fees.get(project_name, 0)
                unit = project_units.get(project_name, '元/H')
                data.append({
                    "project": project_name,
                    "count": count,
                    "fee": fee,
                    "unit": unit,
                    "total_fee": count * fee  # 总费用 = 次数 × 单次费用
                })
        
        return jsonify({
            "year": current_year,
            "data": data
        })
        
    except Exception as e:
        print(f"❌ 统计实验类型分布失败: {e}")
        import traceback
        traceback.print_exc()
        # 出错时返回空数据
        from datetime import datetime
        return jsonify({
            "year": datetime.now().year,
            "data": []
        }), 200
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

@app.route("/experiment/count_by_dept", methods=["GET"])
def get_experiment_count_by_dept():
    """获取当前年度部门实验分布统计API（按累计运行时间统计，单位：小时）"""
    conn = None
    cursor = None
    try:
        # 获取当前年份
        from datetime import datetime
        current_year = datetime.now().year
        
        conn = get_oracle_connection()
        if not conn:
            # 数据库连接失败时返回空数据
            return jsonify({
                "year": current_year,
                "data": []
            }), 200
        
        cursor = conn.cursor()
        
        # 统计当前年份各部门的实验累计运行时间（小时）
        # 只统计有实际结束时间的实验（已完成的实验）
        # Oracle中两个日期相减得到天数，需要先转换为数值再求和
        sql = """
        SELECT 
            EXPERIMENT_DEPT as dept,
            SUM(
                (CAST(ACTUAL_END_TIME AS DATE) - CAST(START_TIME AS DATE)) * 24
            ) as total_hours,
            COUNT(*) as count
        FROM LAB_EXPERIMENT_RECORDS
        WHERE EXTRACT(YEAR FROM START_TIME) = :year
            AND EXPERIMENT_DEPT IS NOT NULL
            AND ACTUAL_END_TIME IS NOT NULL
        GROUP BY EXPERIMENT_DEPT
        ORDER BY total_hours DESC
        """
        
        cursor.execute(sql, {'year': current_year})
        results = cursor.fetchall()
        
        # 构建数据数组
        # 时长统计逻辑：精确小时数（带小数）
        # 例：2.3h + 3.7h + 1.2h = 7.2小时
        # 保留1位小数，直接累加每个实验的实际运行时长
        data = []
        if results:
            for row in results:
                total_hours = float(row[1]) if row[1] else 0
                data.append({
                    "dept": row[0] if row[0] else "未分类",
                    "hours": round(total_hours, 1),  # 累计小时数，保留1位小数
                    "count": int(row[2])  # 同时返回次数供参考
                })
        
        return jsonify({
            "year": current_year,
            "data": data
        })
        
    except Exception as e:
        print(f"❌ 统计部门实验分布失败: {e}")
        import traceback
        traceback.print_exc()
        # 出错时返回空数据
        from datetime import datetime
        return jsonify({
            "year": datetime.now().year,
            "data": []
        }), 200
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

@app.route("/experiment/export_annual_report", methods=["GET"])
def export_annual_report():
    """导出年度实验报表（Excel格式，包含多个工作表）"""
    if not OPENPYXL_AVAILABLE:
        return jsonify({"error": "openpyxl未安装，无法导出报表"}), 500
    
    conn = None
    cursor = None
    try:
        from datetime import datetime
        import tempfile
        
        current_year = datetime.now().year
        
        # 创建Excel工作簿
        wb = Workbook()
        wb.remove(wb.active)  # 删除默认工作表
        
        # 样式定义
        header_font = Font(bold=True, size=12, color="FFFFFF")
        header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
        header_alignment = Alignment(horizontal="center", vertical="center")
        border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin')
        )
        
        conn = get_oracle_connection()
        if not conn:
            return jsonify({"error": "数据库连接失败"}), 500
        
        cursor = conn.cursor()
        
        # ========== 工作表1: 实验记录明细 ==========
        ws1 = wb.create_sheet("实验记录明细")
        ws1.append(["记录ID", "设备编码", "实验机型", "实验项目", "需求部门", 
                    "开始时间", "计划结束时间", "实际结束时间", "持续时长(小时)", 
                    "完成度(%)", "备注", "创建时间", "更新时间"])
        
        # 应用表头样式
        for cell in ws1[1]:
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
            cell.border = border
        
        # 查询实验记录
        sql = """
        SELECT 
            RECORD_ID, DEVICE_CODE, EXPERIMENT_MODEL, EXPERIMENT_PROJECT, EXPERIMENT_DEPT,
            START_TIME, PLAN_END_TIME, ACTUAL_END_TIME,
            CASE 
                WHEN ACTUAL_END_TIME IS NOT NULL 
                THEN ROUND((CAST(ACTUAL_END_TIME AS DATE) - CAST(START_TIME AS DATE)) * 24, 1)
                ELSE NULL
            END as duration_hours,
            CASE 
                WHEN ACTUAL_END_TIME IS NOT NULL AND PLAN_END_TIME IS NOT NULL
                THEN ROUND(
                    (CAST(ACTUAL_END_TIME AS DATE) - CAST(START_TIME AS DATE)) / 
                    (CAST(PLAN_END_TIME AS DATE) - CAST(START_TIME AS DATE)) * 100, 1
                )
                ELSE NULL
            END as completion_percent,
            REMARKS, CREATE_TIME, UPDATE_TIME
        FROM LAB_EXPERIMENT_RECORDS
        WHERE EXTRACT(YEAR FROM START_TIME) = :year
        ORDER BY START_TIME DESC
        """
        
        cursor.execute(sql, {'year': current_year})
        records = cursor.fetchall()
        
        for row in records:
            ws1.append([
                row[0],  # RECORD_ID
                row[1],  # DEVICE_CODE
                row[2],  # EXPERIMENT_MODEL
                row[3],  # EXPERIMENT_PROJECT
                row[4],  # EXPERIMENT_DEPT
                row[5].strftime('%Y-%m-%d %H:%M:%S') if row[5] else '',  # START_TIME
                row[6].strftime('%Y-%m-%d %H:%M:%S') if row[6] else '',  # PLAN_END_TIME
                row[7].strftime('%Y-%m-%d %H:%M:%S') if row[7] else '',  # ACTUAL_END_TIME
                row[8],  # duration_hours
                row[9],  # completion_percent
                row[10],  # REMARKS
                row[11].strftime('%Y-%m-%d %H:%M:%S') if row[11] else '',  # CREATE_TIME
                row[12].strftime('%Y-%m-%d %H:%M:%S') if row[12] else ''   # UPDATE_TIME
            ])
        
        # 设置列宽
        ws1.column_dimensions['A'].width = 10
        ws1.column_dimensions['B'].width = 12
        ws1.column_dimensions['C'].width = 15
        ws1.column_dimensions['D'].width = 15
        ws1.column_dimensions['E'].width = 12
        ws1.column_dimensions['F'].width = 20
        ws1.column_dimensions['G'].width = 20
        ws1.column_dimensions['H'].width = 20
        ws1.column_dimensions['I'].width = 15
        ws1.column_dimensions['J'].width = 12
        ws1.column_dimensions['K'].width = 30
        ws1.column_dimensions['L'].width = 20
        ws1.column_dimensions['M'].width = 20
        
        # ========== 工作表2: 部门统计汇总 ==========
        ws2 = wb.create_sheet("部门统计汇总")
        ws2.append(["部门名称", "实验次数", "累计时长(小时)", "平均时长(小时)", 
                    "总费用(元)", "平均单次费用(元)"])
        
        for cell in ws2[1]:
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
            cell.border = border
        
        sql = """
        SELECT 
            EXPERIMENT_DEPT,
            COUNT(*) as count,
            ROUND(SUM((CAST(ACTUAL_END_TIME AS DATE) - CAST(START_TIME AS DATE)) * 24), 1) as total_hours,
            ROUND(AVG((CAST(ACTUAL_END_TIME AS DATE) - CAST(START_TIME AS DATE)) * 24), 1) as avg_hours
        FROM LAB_EXPERIMENT_RECORDS
        WHERE EXTRACT(YEAR FROM START_TIME) = :year
            AND EXPERIMENT_DEPT IS NOT NULL
            AND ACTUAL_END_TIME IS NOT NULL
        GROUP BY EXPERIMENT_DEPT
        ORDER BY total_hours DESC
        """
        
        cursor.execute(sql, {'year': current_year})
        dept_stats = cursor.fetchall()
        
        # 加载项目费用信息计算总费用
        project_fees = {}
        try:
            with open("db.json", "r", encoding="utf-8") as f:
                db_data = json.load(f)
                for item in db_data.get("projects", []):
                    if isinstance(item, dict) and 'name' in item:
                        project_fees[item['name']] = item.get('fee', 0)
        except:
            pass
        
        # 计算每个部门的总费用
        dept_fees = {}
        sql_fee = """
        SELECT 
            EXPERIMENT_DEPT,
            EXPERIMENT_PROJECT,
            START_TIME,
            ACTUAL_END_TIME
        FROM LAB_EXPERIMENT_RECORDS
        WHERE EXTRACT(YEAR FROM START_TIME) = :year
            AND EXPERIMENT_DEPT IS NOT NULL
            AND EXPERIMENT_PROJECT IS NOT NULL
            AND ACTUAL_END_TIME IS NOT NULL
        """
        
        cursor.execute(sql_fee, {'year': current_year})
        fee_records = cursor.fetchall()
        
        for row in fee_records:
            dept = row[0]
            project = row[1]
            start_time = row[2]
            end_time = row[3]
            
            if start_time and end_time:
                duration_seconds = (end_time - start_time).total_seconds()
                duration_hours_exact = duration_seconds / 3600
                duration_hours_billing = round(duration_hours_exact)
                if duration_hours_billing < 1:
                    duration_hours_billing = 1
                
                fee_per_hour = project_fees.get(project, 0)
                fee = fee_per_hour * duration_hours_billing
                
                if dept not in dept_fees:
                    dept_fees[dept] = 0
                dept_fees[dept] += fee
        
        # 写入部门统计数据
        for row in dept_stats:
            dept = row[0]
            count = row[1]
            total_hours = row[2] if row[2] else 0
            avg_hours = row[3] if row[3] else 0
            total_fee = dept_fees.get(dept, 0)
            avg_fee = total_fee / count if count > 0 else 0
            
            ws2.append([dept, count, total_hours, avg_hours, 
                       round(total_fee, 2), round(avg_fee, 2)])
        
        ws2.column_dimensions['A'].width = 15
        ws2.column_dimensions['B'].width = 12
        ws2.column_dimensions['C'].width = 18
        ws2.column_dimensions['D'].width = 18
        ws2.column_dimensions['E'].width = 15
        ws2.column_dimensions['F'].width = 18
        
        # ========== 工作表3: 项目类型统计 ==========
        ws3 = wb.create_sheet("项目类型统计")
        ws3.append(["项目名称", "实验次数", "累计时长(小时)", "单价(元/小时)", 
                    "总费用(元)", "平均单次时长(小时)"])
        
        for cell in ws3[1]:
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
            cell.border = border
        
        sql = """
        SELECT 
            EXPERIMENT_PROJECT,
            COUNT(*) as count,
            ROUND(SUM((CAST(ACTUAL_END_TIME AS DATE) - CAST(START_TIME AS DATE)) * 24), 1) as total_hours,
            ROUND(AVG((CAST(ACTUAL_END_TIME AS DATE) - CAST(START_TIME AS DATE)) * 24), 1) as avg_hours
        FROM LAB_EXPERIMENT_RECORDS
        WHERE EXTRACT(YEAR FROM START_TIME) = :year
            AND EXPERIMENT_PROJECT IS NOT NULL
            AND ACTUAL_END_TIME IS NOT NULL
        GROUP BY EXPERIMENT_PROJECT
        ORDER BY count DESC
        """
        
        cursor.execute(sql, {'year': current_year})
        project_stats = cursor.fetchall()
        
        for row in project_stats:
            project = row[0]
            count = row[1]
            total_hours = row[2] if row[2] else 0
            avg_hours = row[3] if row[3] else 0
            unit_price = project_fees.get(project, 0)
            total_fee = unit_price * total_hours
            
            ws3.append([project, count, total_hours, unit_price, 
                       round(total_fee, 2), avg_hours])
        
        ws3.column_dimensions['A'].width = 15
        ws3.column_dimensions['B'].width = 12
        ws3.column_dimensions['C'].width = 18
        ws3.column_dimensions['D'].width = 18
        ws3.column_dimensions['E'].width = 15
        ws3.column_dimensions['F'].width = 20
        
        # ========== 工作表4: 设备使用统计 ==========
        ws4 = wb.create_sheet("设备使用统计")
        ws4.append(["设备编码", "实验次数", "累计时长(小时)", "平均单次时长(小时)", 
                    "设备利用率(%)", "最后使用时间"])
        
        for cell in ws4[1]:
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
            cell.border = border
        
        sql = """
        SELECT 
            DEVICE_CODE,
            COUNT(*) as count,
            ROUND(SUM((CAST(ACTUAL_END_TIME AS DATE) - CAST(START_TIME AS DATE)) * 24), 1) as total_hours,
            ROUND(AVG((CAST(ACTUAL_END_TIME AS DATE) - CAST(START_TIME AS DATE)) * 24), 1) as avg_hours,
            MAX(START_TIME) as last_used
        FROM LAB_EXPERIMENT_RECORDS
        WHERE EXTRACT(YEAR FROM START_TIME) = :year
            AND ACTUAL_END_TIME IS NOT NULL
        GROUP BY DEVICE_CODE
        ORDER BY total_hours DESC
        """
        
        cursor.execute(sql, {'year': current_year})
        device_stats = cursor.fetchall()
        
        # 计算年度总小时数（365天 * 24小时）
        total_year_hours = 365 * 24
        
        for row in device_stats:
            device_code = row[0]
            count = row[1]
            total_hours = row[2] if row[2] else 0
            avg_hours = row[3] if row[3] else 0
            last_used = row[4]
            utilization = (total_hours / total_year_hours * 100) if total_hours > 0 else 0
            
            ws4.append([device_code, count, total_hours, avg_hours, 
                       round(utilization, 2),
                       last_used.strftime('%Y-%m-%d %H:%M:%S') if last_used else ''])
        
        ws4.column_dimensions['A'].width = 12
        ws4.column_dimensions['B'].width = 12
        ws4.column_dimensions['C'].width = 18
        ws4.column_dimensions['D'].width = 20
        ws4.column_dimensions['E'].width = 15
        ws4.column_dimensions['F'].width = 20
        
        # ========== 工作表5: 每月趋势统计 ==========
        ws5 = wb.create_sheet("每月趋势")
        ws5.append(["月份", "实验次数", "累计时长(小时)", "总费用(元)", 
                    "平均单次时长(小时)", "平均单次费用(元)"])
        
        for cell in ws5[1]:
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
            cell.border = border
        
        sql = """
        SELECT 
            EXTRACT(MONTH FROM START_TIME) as month,
            COUNT(*) as count,
            ROUND(SUM((CAST(ACTUAL_END_TIME AS DATE) - CAST(START_TIME AS DATE)) * 24), 1) as total_hours,
            ROUND(AVG((CAST(ACTUAL_END_TIME AS DATE) - CAST(START_TIME AS DATE)) * 24), 1) as avg_hours
        FROM LAB_EXPERIMENT_RECORDS
        WHERE EXTRACT(YEAR FROM START_TIME) = :year
            AND ACTUAL_END_TIME IS NOT NULL
        GROUP BY EXTRACT(MONTH FROM START_TIME)
        ORDER BY month
        """
        
        cursor.execute(sql, {'year': current_year})
        month_stats = cursor.fetchall()
        
        # 计算每月费用
        month_fees = {}
        for month in range(1, 13):
            month_fees[month] = 0
        
        for row in fee_records:
            dept = row[0]
            project = row[1]
            start_time = row[2]
            end_time = row[3]
            
            if start_time and end_time:
                month = start_time.month
                duration_seconds = (end_time - start_time).total_seconds()
                duration_hours_exact = duration_seconds / 3600
                duration_hours_billing = round(duration_hours_exact)
                if duration_hours_billing < 1:
                    duration_hours_billing = 1
                
                fee_per_hour = project_fees.get(project, 0)
                fee = fee_per_hour * duration_hours_billing
                month_fees[month] += fee
        
        month_data = {}
        for row in month_stats:
            month = int(row[0])
            month_data[month] = {
                'count': row[1],
                'total_hours': row[2] if row[2] else 0,
                'avg_hours': row[3] if row[3] else 0
            }
        
        for month in range(1, 13):
            if month in month_data:
                data = month_data[month]
                total_fee = month_fees.get(month, 0)
                avg_fee = total_fee / data['count'] if data['count'] > 0 else 0
                
                ws5.append([f"{month}月", data['count'], data['total_hours'], 
                           round(total_fee, 2), data['avg_hours'], round(avg_fee, 2)])
            else:
                ws5.append([f"{month}月", 0, 0, 0, 0, 0])
        
        ws5.column_dimensions['A'].width = 10
        ws5.column_dimensions['B'].width = 12
        ws5.column_dimensions['C'].width = 18
        ws5.column_dimensions['D'].width = 15
        ws5.column_dimensions['E'].width = 20
        ws5.column_dimensions['F'].width = 18
        
        # ========== 工作表6: 年度汇总 ==========
        ws6 = wb.create_sheet("年度汇总")
        ws6.column_dimensions['A'].width = 25
        ws6.column_dimensions['B'].width = 20
        
        # 添加汇总标题
        ws6['A1'] = f"{current_year}年度实验数据汇总报表"
        ws6['A1'].font = Font(bold=True, size=16)
        ws6.merge_cells('A1:B1')
        
        ws6['A2'] = "生成时间："
        ws6['B2'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        ws6['A4'] = "统计指标"
        ws6['B4'] = "数值"
        ws6['A4'].font = header_font
        ws6['B4'].font = header_font
        ws6['A4'].fill = header_fill
        ws6['B4'].fill = header_fill
        
        # 查询汇总数据
        sql_summary = """
        SELECT 
            COUNT(*) as total_count,
            COUNT(DISTINCT DEVICE_CODE) as device_count,
            COUNT(DISTINCT EXPERIMENT_DEPT) as dept_count,
            COUNT(DISTINCT EXPERIMENT_PROJECT) as project_count,
            ROUND(SUM((CAST(ACTUAL_END_TIME AS DATE) - CAST(START_TIME AS DATE)) * 24), 1) as total_hours,
            ROUND(AVG((CAST(ACTUAL_END_TIME AS DATE) - CAST(START_TIME AS DATE)) * 24), 1) as avg_hours
        FROM LAB_EXPERIMENT_RECORDS
        WHERE EXTRACT(YEAR FROM START_TIME) = :year
            AND ACTUAL_END_TIME IS NOT NULL
        """
        
        cursor.execute(sql_summary, {'year': current_year})
        summary = cursor.fetchone()
        
        total_count = summary[0] if summary and summary[0] else 0
        device_count = summary[1] if summary and summary[1] else 0
        dept_count = summary[2] if summary and summary[2] else 0
        project_count = summary[3] if summary and summary[3] else 0
        total_hours = summary[4] if summary and summary[4] else 0
        avg_hours = summary[5] if summary and summary[5] else 0
        
        # 计算总费用
        total_annual_fee = sum(dept_fees.values())
        
        row_num = 5
        ws6[f'A{row_num}'] = "实验总次数"
        ws6[f'B{row_num}'] = total_count
        row_num += 1
        
        ws6[f'A{row_num}'] = "使用设备数"
        ws6[f'B{row_num}'] = device_count
        row_num += 1
        
        ws6[f'A{row_num}'] = "涉及部门数"
        ws6[f'B{row_num}'] = dept_count
        row_num += 1
        
        ws6[f'A{row_num}'] = "实验项目数"
        ws6[f'B{row_num}'] = project_count
        row_num += 1
        
        ws6[f'A{row_num}'] = "累计实验时长(小时)"
        ws6[f'B{row_num}'] = total_hours
        row_num += 1
        
        ws6[f'A{row_num}'] = "平均单次时长(小时)"
        ws6[f'B{row_num}'] = avg_hours
        row_num += 1
        
        ws6[f'A{row_num}'] = "总费用(元)"
        ws6[f'B{row_num}'] = round(total_annual_fee, 2)
        row_num += 1
        
        ws6[f'A{row_num}'] = "平均单次费用(元)"
        ws6[f'B{row_num}'] = round(total_annual_fee / total_count, 2) if total_count > 0 else 0
        
        # 保存到临时文件
        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx')
        wb.save(temp_file.name)
        temp_file.close()
        
        # 返回文件
        filename = f"实验数据年度报表_{current_year}年_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        
        return send_file(
            temp_file.name,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            as_attachment=True,
            download_name=filename
        )
        
    except Exception as e:
        print(f"❌ 导出年度报表失败: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

@app.route("/experiment/dept_fee_summary", methods=["GET"])
def get_dept_fee_summary():
    """获取当前年度各部门检测费用核算统计API（按实际小时数计费）"""
    conn = None
    cursor = None
    try:
        # 获取当前年份
        from datetime import datetime
        current_year = datetime.now().year
        
        conn = get_oracle_connection()
        if not conn:
            # 数据库连接失败时返回空数据
            return jsonify({
                "year": current_year,
                "data": []
            }), 200
        
        cursor = conn.cursor()
        
        # 🆕 查询各部门各项目的实验记录，包含开始时间和实际结束时间
        # 只统计有实际结束时间的实验（已完成的实验）
        sql = """
        SELECT 
            EXPERIMENT_DEPT as dept,
            EXPERIMENT_PROJECT as project,
            START_TIME,
            ACTUAL_END_TIME
        FROM LAB_EXPERIMENT_RECORDS
        WHERE EXTRACT(YEAR FROM START_TIME) = :year
            AND EXPERIMENT_DEPT IS NOT NULL
            AND EXPERIMENT_PROJECT IS NOT NULL
            AND ACTUAL_END_TIME IS NOT NULL
        ORDER BY dept, project
        """
        
        cursor.execute(sql, {'year': current_year})
        results = cursor.fetchall()
        
        # 从 db.json 加载项目费用信息
        project_fees = {}
        try:
            with open("db.json", "r", encoding="utf-8") as f:
                db_data = json.load(f)
                for item in db_data.get("projects", []):
                    if isinstance(item, dict) and 'name' in item:
                        project_fees[item['name']] = item.get('fee', 0)
        except Exception as e:
            print(f"⚠️ 加载项目费用信息失败: {e}")
        
        # 按部门汇总费用（计算实际小时数，按项目类型分别计费）
        # 
        # 计费逻辑说明：
        # 1. 时长统计：精确小时数（带小数）
        #    例：2.3h + 3.7h + 1.2h = 7.2小时
        # 
        # 2. 费用计算：每个实验按四舍五入的整数小时计费（符合收费规则）
        #    例：2.3h → 2h×单价
        #         3.7h → 4h×单价
        #         1.2h → 1h×单价
        # 
        # 3. 返回的 total_hours 是精确累计值（7.2小时）与时长分布统计保持一致
        dept_fee_map = {}
        dept_hours_map = {}  # 记录各部门的总小时数（精确值）
        
        if results:
            for row in results:
                dept = row[0] if row[0] else "未分类"
                project = row[1] if row[1] else "未分类"
                start_time = row[2]
                actual_end_time = row[3]
                
                # 计算实验持续时间
                if start_time and actual_end_time:
                    duration_seconds = (actual_end_time - start_time).total_seconds()
                    duration_hours_exact = duration_seconds / 3600  # 精确小时数（带小数，如 2.3h）
                    
                    # 费用计算：四舍五入到整数小时（与收费规则一致）
                    duration_hours_billing = round(duration_hours_exact)  # 如 2.3h → 2h
                    if duration_hours_billing < 1:
                        duration_hours_billing = 1  # 至少计1小时
                    
                    # 根据当前实验的项目类型获取对应单价
                    fee_per_hour = project_fees.get(project, 0)
                    
                    # 计算费用：单价 × 四舍五入后的小时数
                    fee = fee_per_hour * duration_hours_billing
                    
                    # 累加到部门总费用
                    if dept not in dept_fee_map:
                        dept_fee_map[dept] = 0
                        dept_hours_map[dept] = 0
                    
                    dept_fee_map[dept] += fee
                    # 累计精确小时数（与时长分布统计保持一致）
                    dept_hours_map[dept] += duration_hours_exact
        
        # 构建数据数组并按费用降序排列
        data = []
        if dept_fee_map:
            for dept, total_fee in dept_fee_map.items():
                data.append({
                    "dept": dept,
                    "total_fee": round(total_fee, 2),  # 费用保留2位小数
                    "total_hours": round(dept_hours_map.get(dept, 0), 1)  # 精确小时数，保留1位小数
                })
            
            # 按费用降序排序
            data.sort(key=lambda x: x['total_fee'], reverse=True)
        
        return jsonify({
            "year": current_year,
            "data": data
        })
        
    except Exception as e:
        print(f"❌ 统计部门费用失败: {e}")
        import traceback
        traceback.print_exc()
        # 出错时返回空数据
        from datetime import datetime
        return jsonify({
            "year": datetime.now().year,
            "data": []
        }), 200
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


# ---------------------------
# Oracle数据库操作函数
# ---------------------------
def get_oracle_connection():
    """获取Oracle数据库连接"""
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
        log_manager.log_database("连接数据库", "连接成功")
        return connection
    except Exception as e:
        error_msg = f"Oracle数据库连接失败: {e}"
        print(error_msg)
        log_manager.log_database("连接数据库", error=str(e))
        return None

def save_experiment_record(device_code, model, project, dept, start_time, plan_end_time, remarks="", plan_duration_seconds=0, plan_duration_text=""):
    """保存实验开始记录到数据库"""
    try:
        conn = get_oracle_connection()
        if not conn:
            return {"error": "数据库连接失败"}
        
        cursor = conn.cursor()
        
        # 获取设备信息
        with devices_lock:
            device = devices.get(device_code, {})
        
        sql = """
        INSERT INTO LAB_EXPERIMENT_RECORDS (
            DEVICE_CODE, DEVICE_IP, DEVICE_PORT, DEVICE_PROTOCOL,
            EXPERIMENT_MODEL, EXPERIMENT_PROJECT, EXPERIMENT_DEPT, START_TIME, PLAN_END_TIME,
            EXPERIMENT_STATUS, REMARKS, PLAN_DURATION_SECONDS, EXT_FIELD_01
        ) VALUES (
            :device_code, :device_ip, :device_port, :device_protocol,
            :model, :project, :dept, TO_TIMESTAMP(:start_time, 'YYYY-MM-DD HH24:MI:SS'),
            TO_TIMESTAMP(:plan_end_time, 'YYYY-MM-DD HH24:MI:SS'),
            'RUNNING', :remarks, :plan_duration_seconds, :plan_duration_text
        )
        """
        
        # 转换时间格式（从ISO格式转为Oracle格式）
        start_time_str = start_time.replace('T', ' ')[:19] if 'T' in start_time else start_time
        plan_end_time_str = plan_end_time.replace('T', ' ')[:19] if 'T' in plan_end_time else plan_end_time
        
        cursor.execute(sql, {
            'device_code': device_code,
            'device_ip': device.get('ip', ''),
            'device_port': device.get('port', 0),
            'device_protocol': device.get('protocol', ''),
            'model': model,
            'project': project,
            'dept': dept,
            'start_time': start_time_str,
            'plan_end_time': plan_end_time_str,
            'remarks': remarks,
            'plan_duration_seconds': plan_duration_seconds,
            'plan_duration_text': plan_duration_text
        })
        
        # 获取插入的记录ID
        cursor.execute("SELECT SEQ_LAB_EXPERIMENT_RECORDS.CURRVAL FROM DUAL")
        record_id = cursor.fetchone()[0]
        
        conn.commit()
        cursor.close()
        conn.close()
        
        log_manager.log_database("插入实验记录", f"设备 {device_code}, 记录ID: {record_id}")
        return {"success": True, "record_id": record_id}
        
    except Exception as e:
        error_msg = f"保存实验记录失败: {e}"
        print(error_msg)
        log_manager.log_database("插入实验记录", error=str(e))
        return {"error": str(e)}

def update_experiment_end(device_code, end_time, completion_percentage=0, duration_seconds=0, status="COMPLETED", is_auto_ended="N", record_id=None, duration_text=""):
    """更新实验结束记录"""
    try:
        conn = get_oracle_connection()
        if not conn:
            return {"error": "数据库连接失败"}
        
        cursor = conn.cursor()
        
        # 转换时间格式
        end_time_str = end_time.replace('T', ' ')[:19] if 'T' in end_time else end_time
        
        # 如果提供了 record_id，优先按 record_id 更新（更可靠，避免历史记录错过更新）
        if record_id:
            sql = """
            UPDATE LAB_EXPERIMENT_RECORDS 
            SET ACTUAL_END_TIME = TO_TIMESTAMP(:end_time, 'YYYY-MM-DD HH24:MI:SS'),
                DURATION_SECONDS = :duration_seconds,
                COMPLETION_PERCENTAGE = :completion_percentage,
                EXPERIMENT_STATUS = :status,
                IS_AUTO_ENDED = :is_auto_ended,
                EXT_FIELD_02 = :duration_text,
                UPDATE_TIME = SYSTIMESTAMP
            WHERE RECORD_ID = :record_id
            """
            params = {
                'end_time': end_time_str,
                'duration_seconds': duration_seconds,
                'completion_percentage': completion_percentage,
                'status': status,
                'is_auto_ended': is_auto_ended,
                'duration_text': duration_text,
                'record_id': int(record_id)
            }
        else:
            sql = """
            UPDATE LAB_EXPERIMENT_RECORDS 
            SET ACTUAL_END_TIME = TO_TIMESTAMP(:end_time, 'YYYY-MM-DD HH24:MI:SS'),
                DURATION_SECONDS = :duration_seconds,
                COMPLETION_PERCENTAGE = :completion_percentage,
                EXPERIMENT_STATUS = :status,
                IS_AUTO_ENDED = :is_auto_ended,
                EXT_FIELD_02 = :duration_text,
                UPDATE_TIME = SYSTIMESTAMP
            WHERE DEVICE_CODE = :device_code 
                AND EXPERIMENT_STATUS = 'RUNNING'
                AND ACTUAL_END_TIME IS NULL
            """
            params = {
                'end_time': end_time_str,
                'duration_seconds': duration_seconds,
                'completion_percentage': completion_percentage,
                'status': status,
                'is_auto_ended': is_auto_ended,
                'duration_text': duration_text,
                'device_code': device_code
            }

        cursor.execute(sql, params)
        
        rows_affected = cursor.rowcount
        conn.commit()
        
        cursor.close()
        conn.close()
        
        log_manager.log_database("更新实验结束记录", f"设备 {device_code}, 影响行数: {rows_affected}")
        return {"success": True, "rows_affected": rows_affected}
        
    except Exception as e:
        error_msg = f"更新实验结束记录失败: {e}"
        print(error_msg)
        log_manager.log_database("更新实验结束记录", error=str(e))
        return {"error": str(e)}

def update_experiment_remarks_db(device_code, remarks):
    """更新实验备注信息"""
    try:
        conn = get_oracle_connection()
        if not conn:
            return {"error": "数据库连接失败"}
        
        cursor = conn.cursor()
        
        # 更新最新的运行中或已完成的实验记录的备注
        sql = """
        UPDATE LAB_EXPERIMENT_RECORDS 
        SET REMARKS = :remarks
        WHERE DEVICE_CODE = :device_code 
            AND RECORD_ID = (
                SELECT MAX(RECORD_ID) 
                FROM LAB_EXPERIMENT_RECORDS 
                WHERE DEVICE_CODE = :device_code
            )
        """
        
        cursor.execute(sql, {
            'remarks': remarks,
            'device_code': device_code
        })
        
        rows_affected = cursor.rowcount
        conn.commit()
        cursor.close()
        conn.close()
        
        return {"success": True, "rows_affected": rows_affected}
        
    except Exception as e:
        print(f"更新实验备注失败: {e}")
        return {"error": str(e)}

def get_current_experiment_status(device_code):
    """获取设备当前实验状态"""
    try:
        conn = get_oracle_connection()
        if not conn:
            return {"error": "数据库连接失败"}
        
        cursor = conn.cursor()
        
        # 查询最新的实验记录
        # 包含 IS_AUTO_ENDED 字段以便前端能区分手动/自动结束
        # 包含 PLAN_DURATION_SECONDS、EXT_FIELD_01(计划运行时间文本)、EXT_FIELD_02(实际运行时间文本)
        sql = """
        SELECT 
            RECORD_ID, DEVICE_CODE, EXPERIMENT_MODEL, EXPERIMENT_PROJECT, EXPERIMENT_DEPT,
            START_TIME, PLAN_END_TIME, ACTUAL_END_TIME,
            DURATION_SECONDS, COMPLETION_PERCENTAGE, EXPERIMENT_STATUS,
            REMARKS, CREATE_TIME, UPDATE_TIME, IS_AUTO_ENDED,
            PLAN_DURATION_SECONDS, EXT_FIELD_01, EXT_FIELD_02
        FROM LAB_EXPERIMENT_RECORDS 
        WHERE DEVICE_CODE = :device_code 
            AND RECORD_ID = (
                SELECT MAX(RECORD_ID) 
                FROM LAB_EXPERIMENT_RECORDS 
                WHERE DEVICE_CODE = :device_code
            )
        """
        
        cursor.execute(sql, {'device_code': device_code})
        row = cursor.fetchone()
        
        cursor.close()
        conn.close()
        
        if not row:
            return {"has_experiment": False, "device_code": device_code}
        
        # 转换数据库结果为字典
        result = {
            "has_experiment": True,
            "device_code": device_code,
            "record_id": row[0],
            "experiment_model": row[2],
            "experiment_project": row[3],
            "experiment_dept": row[4],
            "start_time": row[5].strftime('%Y-%m-%dT%H:%M:%S') if row[5] else None,
            "plan_end_time": row[6].strftime('%Y-%m-%dT%H:%M:%S') if row[6] else None,
            "actual_end_time": row[7].strftime('%Y-%m-%dT%H:%M:%S') if row[7] else None,
            "duration_seconds": row[8],
            "completion_percentage": float(row[9]) if row[9] else 0,
            "experiment_status": row[10],
            # 🆕 返回数据库中保存的 is_auto_ended 字段（如果存在）
            "is_auto_ended": (row[14] if len(row) > 14 and row[14] is not None else 'N'),
            "remarks": row[11],
            "create_time": row[12].strftime('%Y-%m-%d %H:%M:%S') if row[12] else None,
            "update_time": row[13].strftime('%Y-%m-%d %H:%M:%S') if row[13] else None,
            "is_running": row[10] == 'RUNNING',
            "is_completed": row[10] in ['COMPLETED', 'STOPPED'],
            # 🆕 返回计划运行时间和实际运行时间（格式化文本）
            "plan_duration_seconds": row[15] if len(row) > 15 else 0,
            "plan_duration_text": row[16] if len(row) > 16 and row[16] else '',
            "actual_duration_text": row[17] if len(row) > 17 and row[17] else ''
        }
        
        return result
        
    except Exception as e:
        print(f"获取实验状态失败: {e}")
        return {"error": str(e)}

# HTTP服务器日志记录类
class HTTPLogHandler:
    def __init__(self, log_callback=None):
        self.log_callback = log_callback
    
    def log(self, message):
        if self.log_callback:
            self.log_callback(f"[HTTP] {message}")

# 自定义HTTP请求处理器
class LoggingHTTPRequestHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, log_handler=None, **kwargs):
        self.log_handler = log_handler
        super().__init__(*args, **kwargs)
    
    def log_message(self, format, *args):
        if self.log_handler:
            self.log_handler.log(format % args)
    
    def handle(self):
        """重写handle方法以捕获连接中断异常"""
        try:
            super().handle()
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError) as e:
            # 客户端主动断开连接，这是正常现象，静默处理
            pass
        except Exception as e:
            # 其他异常仍需记录
            if self.log_handler:
                self.log_handler.log(f"处理请求时发生异常: {e}")

def start_flask_thread(host="0.0.0.0", port=5000):
    def run():
        import logging
        log = logging.getLogger('werkzeug')
        log.setLevel(logging.ERROR)
        app.run(host=host, port=port, debug=False, use_reloader=False)
    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t

def start_http_server_thread(host="0.0.0.0", port=8000, log_callback=None):
    def run():
        try:
            log_handler = HTTPLogHandler(log_callback)
            
            class CustomHandler(LoggingHTTPRequestHandler):
                def __init__(self, *args, **kwargs):
                    super().__init__(*args, log_handler=log_handler, **kwargs)
            
            with socketserver.TCPServer((host, port), CustomHandler) as httpd:
                if log_callback:
                    log_callback(f"[HTTP] 服务器启动在 http://{host}:{port}")
                httpd.serve_forever()
        except Exception as e:
            if log_callback:
                log_callback(f"[HTTP] 服务器启动失败: {e}")
    
    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t



# ---------------------------
# GUI 界面（Tkinter）
# ---------------------------
class DeviceDialog(simpledialog.Dialog):
    """用于新增/编辑设备的对话框"""
    def __init__(self, parent, title=None, device=None):
        self.device = device or {}
        super().__init__(parent, title=title)

    def body(self, master):
        tk.Label(master, text="设备编码:").grid(row=0, column=0, sticky="e")
        self.e_code = tk.Entry(master)
        self.e_code.grid(row=0, column=1)
        self.e_code.insert(0, self.device.get("device_code", ""))

        tk.Label(master, text="协议:").grid(row=1, column=0, sticky="e")
        self.protocol_var = tk.StringVar()
        self.protocol_cb = ttk.Combobox(master, textvariable=self.protocol_var, values=["modbus", "sten"], state="readonly")
        self.protocol_cb.grid(row=1, column=1)
        self.protocol_cb.set(self.device.get("protocol", "modbus"))

        tk.Label(master, text="IP:").grid(row=2, column=0, sticky="e")
        self.e_ip = tk.Entry(master)
        self.e_ip.grid(row=2, column=1)
        self.e_ip.insert(0, self.device.get("ip", ""))

        tk.Label(master, text="端口:").grid(row=3, column=0, sticky="e")
        self.e_port = tk.Entry(master)
        self.e_port.grid(row=3, column=1)
        self.e_port.insert(0, str(self.device.get("port", "")))

        return self.e_code

    def apply(self):
        self.result = {
            "device_code": self.e_code.get().strip(),
            "protocol": self.protocol_var.get(),
            "ip": self.e_ip.get().strip(),
            "port": int(self.e_port.get().strip()) if self.e_port.get().strip().isdigit() else self.e_port.get().strip(),
            "commands": self.device.get("commands", []) if self.device else []
        }


class CommandsDialog(simpledialog.Dialog):
    """用于编辑某台设备命令列表的对话框"""
    def __init__(self, parent, title=None, device=None):
        self.device = device or {}
        super().__init__(parent, title=title)

    def body(self, master):
        tk.Label(master, text=f"编辑命令 - 设备 {self.device.get('device_code')}").grid(row=0, column=0, columnspan=3)

        self.tree = ttk.Treeview(master, columns=("name", "cmd", "unit"), show="headings", height=8)
        self.tree.heading("name", text="命令名")
        self.tree.heading("cmd", text="仅支持编辑STEN协议设备命令")
        self.tree.heading("unit", text="单位")
        self.tree.column("name", width=140)
        self.tree.column("cmd", width=260)
        self.tree.column("unit", width=60)
        self.tree.grid(row=1, column=0, columnspan=3, pady=5)

        # 填充现有命令
        for c in self.device.get("commands", []):
            if self.device.get("protocol") == "modbus":
                req = c.get("hex", "")
            else:
                req = c.get("cmd", "")
            self.tree.insert("", "end", values=(c.get("name"), req, c.get("unit", "")))

        tk.Button(master, text="新增", command=self.add_cmd).grid(row=2, column=0, sticky="we", padx=2, pady=4)
        tk.Button(master, text="编辑", command=self.edit_cmd).grid(row=2, column=1, sticky="we", padx=2, pady=4)
        tk.Button(master, text="删除", command=self.del_cmd).grid(row=2, column=2, sticky="we", padx=2, pady=4)

        return self.tree

    def add_cmd(self):
        p = self.device.get("protocol", "modbus")
        name = simpledialog.askstring("命令名", "输入命令名（例如：读取温度）", parent=self)
        if not name:
            return
        if p == "modbus":
            req = simpledialog.askstring("Modbus Hex", "输入Hex命令（空格或无空格均可）", parent=self)
            unit = simpledialog.askstring("单位", "单位（例如：℃ 或 %RH，空则不填）", parent=self)
            if req is None:
                return
            self.tree.insert("", "end", values=(name, req, unit or ""))
        else:  # sten
            cmd = simpledialog.askstring("STEN命令", "输入 STEN 文本命令（例如：TEMP?）", parent=self)
            unit = simpledialog.askstring("单位", "单位（例如：℃ 或 %RH，空则不填）", parent=self)
            if cmd is None:
                return
            self.tree.insert("", "end", values=(name, cmd, unit or ""))

    def edit_cmd(self):
        sel = self.tree.selection()
        if not sel:
            return
        iid = sel[0]
        vals = self.tree.item(iid, "values")
        p = self.device.get("protocol", "modbus")
        name = simpledialog.askstring("命令名", "输入命令名", initialvalue=vals[0], parent=self)
        if name is None:
            return
        if p == "modbus":
            req = simpledialog.askstring("Modbus Hex", "输入Hex命令", initialvalue=vals[1], parent=self)
            unit = simpledialog.askstring("单位", "单位", initialvalue=vals[2], parent=self)
            if req is None:
                return
            self.tree.item(iid, values=(name, req, unit or ""))
        else:
            cmd = simpledialog.askstring("STEN命令", "输入 STEN 文本命令", initialvalue=vals[1], parent=self)
            unit = simpledialog.askstring("单位", "单位", initialvalue=vals[2], parent=self)
            if cmd is None:
                return
            self.tree.item(iid, values=(name, cmd, unit or ""))

    def del_cmd(self):
        sel = self.tree.selection()
        for s in sel:
            self.tree.delete(s)

    def apply(self):
        # 导出命令到 device dict
        cmds = []
        p = self.device.get("protocol", "modbus")
        for iid in self.tree.get_children():
            name, req, unit = self.tree.item(iid, "values")
            if p == "modbus":
                cmds.append({"name": name, "hex": req, "unit": unit})
            else:
                cmds.append({"name": name, "cmd": req, "unit": unit})
        self.result = cmds


class UnifiedClientGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("多设备监控端管理器")
        self.root.geometry("980x600")
        self.create_widgets()
        # 启动 Flask
        start_flask = start_flask_thread()
        time.sleep(0.2)  # 稍等 Flask 启动
        self.log(f"Flask API 已在后台启动: GET http://127.0.0.1:5000/<device_code>/run_all")
        log_manager.log_general("Flask API服务启动完成")
        # 启动 HTTP 服务器
        start_http_server_thread(log_callback=self.log)
        time.sleep(0.1)  # 稍等 HTTP 服务器启动
        log_manager.log_general("HTTP文件服务器启动完成")
        self.log(f"📋 日志系统已启动，日志文件位于: {os.path.abspath(LOG_DIR)}")
        self.log(f"⏰ 每天12:00自动归档日志，保留30天历史记录")

    def create_widgets(self):
        frm_top = tk.Frame(self.root)
        frm_top.pack(fill="x", padx=6, pady=6)

        tk.Button(frm_top, text="新增设备", command=self.add_device).pack(side="left", padx=4)
        tk.Button(frm_top, text="编辑选中设备", command=self.edit_device).pack(side="left", padx=4)
        tk.Button(frm_top, text="删除选中设备", command=self.delete_device).pack(side="left", padx=4)
        tk.Button(frm_top, text="编辑命令列表", command=self.edit_commands).pack(side="left", padx=4)
        tk.Button(frm_top, text="执行选中设备命令", command=self.run_selected_device).pack(side="left", padx=8)
        tk.Button(frm_top, text="保存配置", command=self.save_config).pack(side="left", padx=4)
        tk.Button(frm_top, text="刷新显示", command=self.refresh_device_table).pack(side="left", padx=4)
        tk.Button(frm_top, text="打开控制台网页", command=self.open_web_page).pack(side="left", padx=4)
        tk.Button(frm_top, text="打开设备看板网页", command=self.open_device_dashboard).pack(side="left", padx=4)
        tk.Button(frm_top, text="打开设备卡片看板", command=self.open_device_card_dashboard).pack(side="left", padx=4)
        tk.Button(frm_top, text="归档日志", command=self.archive_logs_manually).pack(side="left", padx=8)
        tk.Button(frm_top, text="打开日志目录", command=self.open_log_directory).pack(side="left", padx=4)

        # 设备表格
        cols = ("code", "protocol", "ip", "port", "cmd_count")
        self.tree = ttk.Treeview(self.root, columns=cols, show="headings", height=12)
        for c, t in zip(cols, ("设备编码", "协议", "IP", "端口", "命令数")):
            self.tree.heading(c, text=t)
        self.tree.column("code", width=120)
        self.tree.column("protocol", width=100)
        self.tree.column("ip", width=140)
        self.tree.column("port", width=80)
        self.tree.column("cmd_count", width=80)
        self.tree.pack(fill="x", padx=6, pady=6)

        # 日志区
        tk.Label(self.root, text="通讯与操作日志:").pack(anchor="w", padx=6)
        self.log_area = scrolledtext.ScrolledText(self.root, width=120, height=20)
        self.log_area.pack(fill="both", expand=True, padx=6, pady=6)

        self.refresh_device_table()

    def log(self, msg: str):
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        log_text = f"[{ts}] {msg}"
        self.log_area.insert(tk.END, log_text + "\n")
        self.log_area.see(tk.END)
        # 同时记录到文件日志
        log_manager.log_general(msg)

    def refresh_device_table(self):
        # 清表并写入最新 devices
        for r in self.tree.get_children():
            self.tree.delete(r)
        with devices_lock:
            for code, dev in devices.items():
                self.tree.insert("", "end", values=(code, dev.get("protocol"), dev.get("ip"), dev.get("port"), len(dev.get("commands", []))))

    def add_device(self):
        dlg = DeviceDialog(self.root, title="新增设备")
        if dlg.result:
            new = dlg.result
            code = new.get("device_code")
            if not code:
                messagebox.showwarning("警告", "设备编码不能为空")
                return
            with devices_lock:
                if code in devices:
                    messagebox.showwarning("警告", f"设备编码 {code} 已存在")
                    return
                devices[code] = {
                    "device_code": code,
                    "protocol": new.get("protocol", "modbus"),
                    "ip": new.get("ip", ""),
                    "port": int(new.get("port", 0)),
                    "commands": []
                }
            self.refresh_device_table()
            self.log(f"新增设备: {code}")

    def edit_device(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("提示", "请选择一台设备进行编辑")
            return
        code = self.tree.item(sel[0], "values")[0]
        with devices_lock:
            dev = devices.get(code)
            if not dev:
                messagebox.showerror("错误", "未找到设备")
                return
            dlg = DeviceDialog(self.root, title=f"编辑设备 {code}", device=dev)
        if dlg.result:
            new = dlg.result
            new_code = new.get("device_code")
            with devices_lock:
                # 若更改编码，需移动 key
                if new_code != code:
                    if new_code in devices:
                        messagebox.showwarning("警告", f"设备编码 {new_code} 已存在")
                        return
                    devices.pop(code, None)
                devices[new_code] = {
                    "device_code": new_code,
                    "protocol": new.get("protocol", "modbus"),
                    "ip": new.get("ip", ""),
                    "port": int(new.get("port", 0)),
                    "commands": dev.get("commands", [])  # 保留原命令
                }
            self.refresh_device_table()
            self.log(f"编辑设备: {new_code}")

    def delete_device(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("提示", "请选择一台设备进行删除")
            return
        code = self.tree.item(sel[0], "values")[0]
        if not messagebox.askyesno("删除确认", f"确认删除设备 {code} 吗？"):
            return
        with devices_lock:
            devices.pop(code, None)
        self.refresh_device_table()
        self.log(f"删除设备: {code}")

    def edit_commands(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("提示", "请选择一台设备")
            return
        code = self.tree.item(sel[0], "values")[0]
        with devices_lock:
            dev = devices.get(code)
            if not dev:
                messagebox.showerror("错误", "设备未找到")
                return
            # 传入拷贝
            dev_copy = json.loads(json.dumps(dev))
        dlg = CommandsDialog(self.root, title=f"编辑命令 - {code}", device=dev_copy)
        if hasattr(dlg, "result") and dlg.result is not None:
            cmds = dlg.result
            # 保存
            with devices_lock:
                devices[code]["commands"] = cmds
            self.refresh_device_table()
            self.log(f"已更新设备 {code} 的命令列表（{len(cmds)} 条）")

    def run_selected_device(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("提示", "请选择一台设备")
            return
        code = self.tree.item(sel[0], "values")[0]
        self.log(f"开始执行设备 {code} 的所有命令（来自 GUI 请求）")
        threading.Thread(target=self._run_device_commands, args=(code,), daemon=True).start()


    def _run_device_commands(self, code: str):
        with devices_lock:
            dev = devices.get(code)
            if not dev:
                self.log("未找到设备")
                return
            dev_copy = json.loads(json.dumps(dev))

        protocol = dev_copy.get("protocol", "").lower()
        ip = dev_copy.get("ip")
        port = dev_copy.get("port", 0)
        results = []  # ✅ 新增结果收集，用于 API
        
        # ✅ 设备离线检测：前2条命令超时计数
        timeout_count = 0
        is_device_offline = False

        for idx, cmd in enumerate(dev_copy.get("commands", [])):
            # ✅ 如果设备已判定离线，跳过后续命令
            if is_device_offline:
                name = cmd.get("name")
                self.log(f"⏭️ 设备已离线，跳过命令: [{name}]")
                results.append({
                    "command": name,
                    "skipped": True,
                    "reason": "设备离线，已跳过"
                })
                continue
            
            name = cmd.get("name")
            unit = cmd.get("unit", "")

            # ✅ Modbus 及其子类型
            if protocol.startswith("modbus"):
                hexcmd = cmd.get("hex", "")
                self.log(f"→ 发送 Modbus [{name}] -> {hexcmd}")
                resp = send_modbus_command(ip, port, hexcmd, timeout=3)
                self.log(f"← 收到: {resp}")

                parsed = parse_modbus_response_by_type(protocol, resp, unit, name)
                parsed["command"] = name  # ✅ 保留命令名
                
                # ✅ 检测前2条命令是否超时
                if idx < 2 and (resp.startswith("通信失败") or parsed.get("error")):
                    timeout_count += 1
                    self.log(f"⚠️ 前2条命令超时计数: {timeout_count}/2")
                    if timeout_count >= 2:
                        is_device_offline = True
                        parsed["device_offline"] = True
                        self.log(f"❌ 设备 {code} 判定为离线，将跳过剩余命令")
                
                self.log(f"解析: {parsed}")

                results.append({
                    "command": name,
                    "request": hexcmd,
                    "response": resp,
                    "parsed": parsed
                })

            # ✅ STEN 协议
            elif protocol == "sten":
                cmdtxt = cmd.get("cmd", "")
                self.log(f"→ 发送 STEN [{name}] -> {cmdtxt}")
                resp = send_sten_command(ip, port, cmdtxt, timeout=3)
                self.log(f"← 收到: {resp}")

                parsed = parse_sten_response(protocol, resp, unit, name) 
                parsed["command"] = name  # ✅ 同样保留命令名
                
                # ✅ 检测前2条命令是否超时（注意：STEN的NA:错误不算通信超时）
                if idx < 2 and resp.startswith("通信失败"):
                    timeout_count += 1
                    self.log(f"⚠️ 前2条命令超时计数: {timeout_count}/2")
                    if timeout_count >= 2:
                        is_device_offline = True
                        parsed["device_offline"] = True
                        self.log(f"❌ 设备 {code} 判定为离线，将跳过剩余命令")
                
                self.log(f"解析: {parsed}")

                results.append({
                    "command": name,
                    "request": cmdtxt,
                    "response": resp,
                    "parsed": parsed
                })

            else:
                self.log(f"未知协议: {protocol}")

        # ✅ 返回统一结构（供 API 使用）
        if is_device_offline:
            self.log(f"📊 设备 {code} 执行完成（设备离线，部分命令已跳过）")
        else:
            self.log(f"✅ 设备 {code} 所有命令执行完成")
        
        return {
            "device_code": dev_copy.get("code"),
            "ip": ip,
            "port": port,
            "protocol": protocol,
            "is_offline": is_device_offline,
            "result_count": len(results),
            "results": results
        }


    def save_config(self):
        with devices_lock:
            save_devices(devices)
        self.log("配置已保存到 devices.json")
    
    def open_web_page(self):
        """打开网页"""
        import webbrowser
        url = "http://127.0.0.1:8000/backend-console.html"
        webbrowser.open(url)
        self.log(f"已在默认浏览器中打开: {url}")

    def open_device_dashboard(self):
        """打开设备看板网页"""
        import webbrowser
        url = "http://127.0.0.1:8000/frontend-report.html"
        webbrowser.open(url)
        self.log(f"已在默认浏览器中打开: {url}")

    def open_device_card_dashboard(self):
        """打开设备卡片看板网页"""
        import webbrowser
        url = "http://127.0.0.1:8000/device-dashboard-ex.html"
        webbrowser.open(url)
        self.log(f"已在默认浏览器中打开: {url}")
    
    def archive_logs_manually(self):
        """手动触发日志归档"""
        try:
            count = log_manager.archive_logs()
            self.log(f"✅ 日志归档完成，共归档 {count} 个文件")
            messagebox.showinfo("成功", f"日志已归档到 logs 目录\n共归档 {count} 个文件")
        except Exception as e:
            error_msg = f"归档日志失败: {e}"
            self.log(f"❌ {error_msg}")
            messagebox.showerror("错误", error_msg)
    
    def open_log_directory(self):
        """打开日志目录"""
        import subprocess
        import sys
        try:
            log_path = os.path.abspath(LOG_DIR)
            if not os.path.exists(log_path):
                os.makedirs(log_path, exist_ok=True)
            
            if sys.platform == 'win32':
                os.startfile(log_path)
            elif sys.platform == 'darwin':  # macOS
                subprocess.Popen(['open', log_path])
            else:  # Linux
                subprocess.Popen(['xdg-open', log_path])
            
            self.log(f"已打开日志目录: {log_path}")
        except Exception as e:
            error_msg = f"打开日志目录失败: {e}"
            self.log(f"❌ {error_msg}")
            messagebox.showerror("错误", error_msg)

# ---------------------------
# 程序入口
# ---------------------------
def main():
    global devices
    with devices_lock:
        devices = load_devices()

    root = tk.Tk()
    gui = UnifiedClientGUI(root)

    def on_closing():
        # 提示三个选项：保存并退出 / 不保存退出 / 取消
        choice = messagebox.askyesnocancel(
            "退出",
            "是否保存配置并退出？\n\n选择“是”保存并退出，选择“否”不保存直接退出，选择“取消”返回程序"
        )
        if choice is None:
            # 取消
            return
        elif choice:
            # 是 -> 保存并退出
            with devices_lock:
                save_devices(devices)
            root.destroy()
        else:
            # 否 -> 不保存直接退出
            root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_closing)
    root.mainloop()


if __name__ == "__main__":
    main()
