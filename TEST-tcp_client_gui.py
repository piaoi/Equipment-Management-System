import sys
import socket
import threading
import time
from datetime import datetime

from PyQt5.QtCore import Qt, pyqtSignal, QThread, QTimer
from PyQt5.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QTextEdit, QLineEdit, QRadioButton, QGroupBox,
    QGridLayout, QCheckBox, QMessageBox
)


def bytes_to_hex_str(b: bytes) -> str:
    return ' '.join(f"{x:02X}" for x in b)


def hex_str_to_bytes(s: str) -> bytes:
    s = s.strip().replace(',', ' ').replace('\n', ' ').replace('\t', ' ')
    parts = s.split()
    if len(parts) == 1:
        token = parts[0]
        if all(c in "0123456789abcdefABCDEF" for c in token) and len(token) % 2 == 0:
            parts = [token[i:i+2] for i in range(0, len(token), 2)]
    try:
        return bytes(int(p, 16) for p in parts)
    except Exception as e:
        raise ValueError("Hex 字符串格式错误，请输入如 '01 03 1F 37 00 01'") from e


class ReceiverThread(QThread):
    received = pyqtSignal(bytes)
    disconnected = pyqtSignal()

    def __init__(self, sock: socket.socket):
        super().__init__()
        self.sock = sock
        self._running = True

    def run(self):
        try:
            while self._running:
                try:
                    data = self.sock.recv(4096)
                except OSError:
                    break
                if not data:
                    break
                self.received.emit(data)
                time.sleep(0.001)
        finally:
            self.disconnected.emit()

    def stop(self):
        self._running = False
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except Exception:
            pass
        try:
            self.sock.close()
        except Exception:
            pass
        self.wait(2000)


class TcpClientWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("简易 TCP Client 调试助手（PyQt5）")
        self.resize(900, 600)
        self.sock = None
        self.recv_thread = None
        self.auto_reconnect = False  # ✅ 是否启用自动重连
        self.reconnect_timer = QTimer(self)
        self.reconnect_timer.timeout.connect(self.try_reconnect)
        self._build_ui()

    def _build_ui(self):
        main_layout = QHBoxLayout(self)

        # 左侧控制
        left = QVBoxLayout()

        conn_group = QGroupBox("连接设置（TCP Client）")
        grid = QGridLayout()
        conn_group.setLayout(grid)
        grid.addWidget(QLabel("主机"), 0, 0)
        self.host_edit = QLineEdit("10.98.96.225")
        grid.addWidget(self.host_edit, 0, 1)
        grid.addWidget(QLabel("端口"), 1, 0)
        self.port_edit = QLineEdit("8000")
        grid.addWidget(self.port_edit, 1, 1)
        self.connect_btn = QPushButton("连接")
        self.connect_btn.clicked.connect(self.toggle_connection)
        grid.addWidget(self.connect_btn, 2, 0, 1, 2)
        left.addWidget(conn_group)

        recv_group = QGroupBox("接收设置")
        v = QVBoxLayout()
        self.recv_ascii = QRadioButton("ASCII")
        self.recv_hex = QRadioButton("Hex")
        self.recv_hex.setChecked(True)
        hv = QHBoxLayout()
        hv.addWidget(self.recv_ascii)
        hv.addWidget(self.recv_hex)
        hv.addStretch()
        v.addLayout(hv)
        self.auto_newline = QCheckBox("自动换行")
        self.auto_newline.setChecked(True)
        self.show_send = QCheckBox("显示发送")
        self.show_send.setChecked(True)
        self.show_time = QCheckBox("显示时间")
        self.show_time.setChecked(True)
        self.auto_reconnect_box = QCheckBox("自动重连（5秒）")  # ✅ 新选项
        self.auto_reconnect_box.stateChanged.connect(self.on_auto_reconnect_changed)
        v.addWidget(self.auto_newline)
        v.addWidget(self.show_send)
        v.addWidget(self.show_time)
        v.addWidget(self.auto_reconnect_box)
        recv_group.setLayout(v)
        left.addWidget(recv_group)
        left.addStretch()

        # 右侧显示
        right = QVBoxLayout()
        self.recv_text = QTextEdit()
        self.recv_text.setReadOnly(True)
        right.addWidget(self.recv_text)

        send_group = QGroupBox("发送设置")
        sv = QVBoxLayout()
        hv2 = QHBoxLayout()
        self.send_ascii = QRadioButton("ASCII")
        self.send_hex = QRadioButton("Hex")
        self.send_ascii.setChecked(True)
        hv2.addWidget(self.send_ascii)
        hv2.addWidget(self.send_hex)
        hv2.addStretch()
        sv.addLayout(hv2)

        send_layout = QHBoxLayout()
        self.send_edit = QLineEdit()
        send_layout.addWidget(self.send_edit)
        self.send_btn = QPushButton("发送")
        self.send_btn.clicked.connect(self.on_send_clicked)
        send_layout.addWidget(self.send_btn)
        sv.addLayout(send_layout)

        buttons = QHBoxLayout()
        clear_recv = QPushButton("清空接收")
        clear_recv.clicked.connect(self.recv_text.clear)
        clear_send = QPushButton("清空发送")
        clear_send.clicked.connect(lambda: self.send_edit.clear())
        buttons.addWidget(clear_recv)
        buttons.addWidget(clear_send)
        buttons.addStretch()
        sv.addLayout(buttons)
        send_group.setLayout(sv)
        right.addWidget(send_group)
        main_layout.addLayout(left, 0)
        main_layout.addLayout(right, 1)

    # ============ 功能函数 ============

    def on_auto_reconnect_changed(self, state):
        self.auto_reconnect = bool(state)

    def toggle_connection(self):
        if self.sock:
            self.disconnect(manual=True)
        else:
            self.connect()

    def connect(self):
        host = self.host_edit.text().strip()
        port_text = self.port_edit.text().strip()
        try:
            port = int(port_text)
        except:
            QMessageBox.warning(self, "错误", "端口号必须为整数")
            return
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(5)
            sock.connect((host, port))
            sock.settimeout(None)
        except Exception as e:
            self.append_text(f"[系统] 连接失败: {e}", color="red")
            if self.auto_reconnect:
                self.reconnect_timer.start(5000)  # 每5秒重连
            return
        self.sock = sock
        self.connect_btn.setText("断开")
        self.recv_thread = ReceiverThread(sock)
        self.recv_thread.received.connect(self.on_received)
        self.recv_thread.disconnected.connect(self.on_disconnected)
        self.recv_thread.start()
        self.append_text("[系统] 已连接成功", color="green")

    def disconnect(self, manual=False):
        if self.recv_thread:
            self.recv_thread.stop()
            self.recv_thread = None
        if self.sock:
            try:
                self.sock.close()
            except:
                pass
            self.sock = None
        self.connect_btn.setText("连接")
        if manual:
            self.reconnect_timer.stop()
            self.append_text("[系统] 已手动断开连接", color="red")

    def try_reconnect(self):
        """自动重连逻辑"""
        if not self.auto_reconnect:
            self.reconnect_timer.stop()
            return
        if self.sock:
            self.reconnect_timer.stop()
            return
        self.append_text("[系统] 正在尝试自动重连...", color="blue")
        self.connect()
        if self.sock:
            self.append_text("[系统] 已自动重连成功", color="green")
            self.reconnect_timer.stop()

    def on_disconnected(self):
        self.append_text("[系统] 远程断开连接", color="red")
        self.sock = None
        if self.auto_reconnect:
            self.reconnect_timer.start(5000)

    def append_text(self, text: str, color: str = "black"):
        from PyQt5.QtGui import QTextCursor, QTextCharFormat, QColor
        color_map = {
            "red": QColor(220, 20, 60),
            "green": QColor(0, 128, 0),
            "blue": QColor(0, 0, 200),
            "black": QColor(0, 0, 0)
        }
        chosen_color = color_map.get(color.lower(), QColor(0, 0, 0))
        cursor = self.recv_text.textCursor()
        cursor.movePosition(QTextCursor.End)
        fmt = QTextCharFormat()
        fmt.setForeground(chosen_color)
        cursor.setCharFormat(fmt)
        cursor.insertText(text + ("\n" if self.auto_newline.isChecked() else ""))
        self.recv_text.moveCursor(QTextCursor.End)

    def on_received(self, data: bytes):
        if self.recv_hex.isChecked():
            msg = bytes_to_hex_str(data)
        else:
            msg = data.decode('utf-8', errors='replace')
        prefix = f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}] " if self.show_time.isChecked() else ""
        text = f"{prefix}<RX> {msg}"
        self.append_text(text, color="green")

    def on_send_clicked(self):
        if not self.sock:
            QMessageBox.warning(self, "提示", "请先连接服务器")
            return
        s = self.send_edit.text().strip()
        if not s:
            return
        try:
            if self.send_hex.isChecked():
                data = hex_str_to_bytes(s)
            else:
                data = s.encode('utf-8')
            self.sock.sendall(data)
        except Exception as e:
            QMessageBox.critical(self, "发送失败", str(e))
            self.disconnect()
            return
        if self.show_send.isChecked():
            prefix = f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}] " if self.show_time.isChecked() else ""
            display = bytes_to_hex_str(data) if self.send_hex.isChecked() else s
            text = f"{prefix}<TX> {display}"
            self.append_text(text, color="blue")

    def closeEvent(self, e):
        self.reconnect_timer.stop()
        self.disconnect(manual=True)
        e.accept()


def main():
    app = QApplication(sys.argv)
    w = TcpClientWidget()
    w.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
