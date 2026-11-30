def modbus_address_convert():
    print("=== Modbus 地址转换工具 ===")
    print("输入格式: 跳步地址 (如 2451.2)，输入 q 退出\n")

    while True:
        user_input = input("请输入跳步地址: ").strip()
        if user_input.lower() == "q":
            print("已退出程序。")
            break

        try:
            # 处理输入，支持小数点格式，如 2451.2
            if "." in user_input:
                base_addr, offset = user_input.split(".")
                base_addr = int(base_addr)
                offset = int(offset)
            else:
                base_addr = int(user_input)
                offset = 0

            # 计算 Modbus 寄存器地址（起始地址）
            # 假设：跳步地址 = N.M，则寄存器地址 = N * 10 + M
            register_address = base_addr * 10 + offset

            # 转换为16进制 (高字节,低字节)
            high = (register_address >> 8) & 0xFF
            low = register_address & 0xFF

            # 长度默认 1 个字
            length_high = 0x00
            length_low = 0x01

            print(f"\n输入跳步地址: {user_input}")
            print(f"计算后的寄存器地址: {register_address}")
            print(f"参数地址(16进制): {high:02X}H {low:02X}H")
            print(f"写地址长度: {length_high:02X}H {length_low:02X}H\n")

        except ValueError:
            print("输入格式错误，请重新输入，例如 2451.2 或 3000")
            continue


if __name__ == "__main__":
    modbus_address_convert()
