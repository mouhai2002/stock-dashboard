import time
import os
import datetime

print("=== 自动选股挂机程序已启动 ===")
print("保持这个窗口开着（或者电脑挂着电源不要关机），每天下午 20:35 会自动运行...")

while True:
    now = datetime.datetime.now()
    # 每天 20:35 触发
    if now.hour == 00 and now.minute == 31:
        print(f"\n[{now.strftime('%Y-%m-%d %H:%M:%S')}] 时间到！开始执行选股...")
        # 在这里调用你的选股脚本
        os.system("cd /Users/apple/股票编程 && /usr/bin/python3 final_scanner.py")
        
        # 跑完之后睡 60 秒，防止同一分钟内重复触发
        time.sleep(60)
    else:
        # 没到时间，每 30 秒检查一次时间
        time.sleep(30)