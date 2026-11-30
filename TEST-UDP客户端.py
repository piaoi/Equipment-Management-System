import tkinter as tk
from tkinter import scrolledtext, messagebox
import socket
import threading

class UDPClientGUI:
    def __init__(self, master):
        self.master = master
        self.master.title("UDP 客户端工具")
        self.master.geometry("600x400")

        # 设备IP和端口配置
        tk.Label(master, text="设备 IP:").grid(row=0, column=0, sticky="e")
        self.ip_entry = tk.Entry(master)
        self.ip_entry.insert(0, "192.168.0.9")  # 默认值可改
        self.ip_entry.grid(row=0, column=1)

        tk.Label(master, text="端口:").grid(row=0, column=2, sticky="e")
        self.port_entry = tk.Entry(master, width=6)
        self.port_entry.insert(0, "8000")  # 默认值可改
        self.port_entry.grid(row=0, column=3)

        self.start_btn = tk.Button(master, text="启动", command=self.start_client)
        self.start_btn.grid(row=0, column=4, padx=5)

        # 接收区
        self.recv_area = scrolledtext.ScrolledText(master, width=70, height=20, state="disabled")
        self.recv_area.grid(row=1, column=0, columnspan=5, padx=5, pady=5)

        # 输入区
        self.input_entry = tk.Entry(master, width=50)
        self.input_entry.grid(row=2, column=0, columnspan=4, padx=5, pady=5, sticky="we")
        self.input_entry.bind("<Return>", self.send_message)

        self.send_btn = tk.Button(master, text="发送", command=self.send_message)
        self.send_btn.grid(row=2, column=4, padx=5)

        # socket变量
        self.client_socket = None
        self.target_addr = None
        self.is_running = False

    def start_client(self):
        if self.is_running:
            messagebox.showinfo("提示", "客户端已启动")
            return

        ip = self.ip_entry.get().strip()
        port = int(self.port_entry.get().strip())
        self.target_addr = (ip, port)

        try:
            self.client_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.client_socket.settimeout(1.0)
            self.is_running = True
            self.append_message(f"[系统] UDP 客户端已启动，目标 {ip}:{port}")

            # 启动接收线程
            threading.Thread(target=self.receive_data, daemon=True).start()
        except Exception as e:
            messagebox.showerror("错误", f"启动失败: {e}")

    def send_message(self, event=None):
        if not self.is_running:
            messagebox.showwarning("提示", "请先启动客户端")
            return

        msg = self.input_entry.get().strip()
        if msg:
            try:
                # 自动加 CRLF
                self.client_socket.sendto((msg + "\r\n").encode(), self.target_addr)
                self.append_message(f"[发送] {msg}")
                self.input_entry.delete(0, tk.END)
            except Exception as e:
                self.append_message(f"[错误] 发送失败: {e}")

    def receive_data(self):
        while self.is_running:
            try:
                data, addr = self.client_socket.recvfrom(1024)
                if data:
                    self.append_message(f"[接收] {data.decode(errors='ignore').strip()}")
            except socket.timeout:
                continue
            except Exception as e:
                self.append_message(f"[错误] 接收失败: {e}")
                break

    def append_message(self, msg):
        self.recv_area.config(state="normal")
        self.recv_area.insert(tk.END, msg + "\n")
        self.recv_area.yview(tk.END)
        self.recv_area.config(state="disabled")

if __name__ == "__main__":
    root = tk.Tk()
    app = UDPClientGUI(root)
    root.mainloop()
