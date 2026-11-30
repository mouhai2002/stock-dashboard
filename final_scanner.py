import akshare as ak
import pandas as pd
import time
import requests
import warnings
warnings.filterwarnings('ignore') # 忽略无关警告

# ================= 配置区 =================
# ⚠️ 填入你的 Server酱 SendKey
SEND_KEY = "SCT484775TIfT1jLQqzvQq9Rk49v3zVERv" 
# ==========================================

def check_stock(code):
    """
    判断单只股票是否符合“爆发前三大特征”
    """
    try:
        # 获取该股票近60个交易日的日线数据
        df = ak.stock_zh_a_hist(symbol=code, period="daily", start_date="20240101", end_date="20991231", adjust="qfq")
        
        # 数据不够，返回 False 和 None
        if len(df) < 30:
            return False, None
            
        # 计算均线
        df['MA5'] = df['收盘'].rolling(window=5).mean()
        df['MA10'] = df['收盘'].rolling(window=10).mean()
        df['MA20'] = df['收盘'].rolling(window=20).mean()
        
        latest = df.iloc[-1]
        
        # 特征1：均线粘合 (差距<3%)
        ma_max = max(latest['MA5'], latest['MA10'], latest['MA20'])
        ma_min = min(latest['MA5'], latest['MA10'], latest['MA20'])
        ma_glue = (ma_max - ma_min) / ma_min < 0.03
        
        # 特征2：极度缩量 (今日成交量 < 过去5天均量的 60%)
        vol_ma5 = df['成交量'].iloc[-6:-1].mean()
        shrink_vol = latest['成交量'] < vol_ma5 * 0.6
        
        # 特征3：底部横盘 (近20天振幅 < 15%) 且 今日收红且涨幅 < 4%
        recent_20 = df.iloc[-20:]
        amplitude = (recent_20['最高'].max() - recent_20['最低'].min()) / recent_20['最低'].min()
        is_flat = amplitude < 0.15
        is_up = (latest['收盘'] > latest['开盘']) and ((latest['收盘'] / df['收盘'].iloc[-2] - 1) < 0.04)
        
        if ma_glue and shrink_vol and is_flat and is_up:
            return True, latest['收盘']
            
        return False, None

    except Exception:
        # 遇到网络报错等异常，也要返回两个值
        return False, None

# ================= 主程序 =================
if __name__ == "__main__":
    print(">>> 正在获取全市场股票列表...")
    stock_list = ak.stock_zh_a_spot_em()
    
    # 剔除ST股和退市股
    stock_list = stock_list[~stock_list['名称'].str.contains('ST|退')]
    
    # 获取全市场股票列表 (如果你想测试，可以加上 .head(100) 只跑前100只)
    test_list = stock_list 
    
    results = []
    total = len(test_list)
    print(f">>> 开始扫描全市场 {total} 只股票，这需要一些时间，请耐心等待...\n")
    
    for index, row in test_list.iterrows():
        code = row['代码']
        name = row['名称']
        price = row['最新价']
        
        # 终端进度提示
        print(f"[{index+1}/{total}] 正在扫描: {name} ({code})...", end="\r")
        
        is_match, close_price = check_stock(code)
        if is_match:
            print(f"\n🔥 发现目标！{name} ({code}) - 当前价: {close_price}")
            results.append({"代码": code, "名称": name, "现价": close_price})
            
        time.sleep(0.1) # 防止请求过快被封
        
    print("\n\n" + "="*40)
    
    # 结果处理与推送
    if results:
        result_df = pd.DataFrame(results)
        result_df.to_excel("爆发前夜名单.xlsx", index=False)
        print(f"✅ 扫描完成！共发现 {len(results)} 只目标股票。")
        print("✅ 名单已保存为【爆发前夜名单.xlsx】。")
        
        # 拼接推送内容
        push_content = "\n".join([f"{r['名称']}({r['代码']}) - {r['现价']}元" for r in results])
        
        # 推送到微信
        print(">>> 正在将结果推送到微信...")
        url = f"https://sctapi.ftqq.com/{SEND_KEY}.send"
        body = {
            "title": f"爆发前夜选股：发现{len(results)}只目标",
            "desp": f"扫描时间：{time.strftime('%Y-%m-%d %H:%M:%S')}\n\n**发现以下目标：**\n{push_content}"
        }
        requests.post(url, data=body)
        print("✅ 微信推送成功！")
    else:
        print("今天没有符合爆发前夜特征的股票。")