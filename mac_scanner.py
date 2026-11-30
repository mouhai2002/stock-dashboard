import akshare as ak
import pandas as pd
import time
import requests
import warnings
warnings.filterwarnings('ignore') # 忽略一些无关紧要的警告

def check_stock(code, name):
    """
    判断单只股票是否符合“爆发前三大特征”
    """
    try:
        # 获取近60个交易日数据
        df = ak.stock_zh_a_hist(symbol=code, period="daily", start_date="20240101", end_date="20991231", adjust="qfq")
        
        if len(df) < 30:
            return False
            
        # 均线计算
        df['MA5'] = df['收盘'].rolling(window=5).mean()
        df['MA10'] = df['收盘'].rolling(window=10).mean()
        df['MA20'] = df['收盘'].rolling(window=20).mean()
        
        latest = df.iloc[-1]
        
        # 特征1：均线粘合 (差距<3%)
        ma_max = max(latest['MA5'], latest['MA10'], latest['MA20'])
        ma_min = min(latest['MA5'], latest['MA10'], latest['MA20'])
        ma_glue = (ma_max - ma_min) / ma_min < 0.03
        
        # 特征2：极度缩量 (今日成交量<5日均量的60%)
        vol_ma5 = df['成交量'].iloc[-6:-1].mean()
        shrink_vol = latest['成交量'] < vol_ma5 * 0.6
        
        # 特征3：底部横盘 (近20日振幅<15%) 且 今日微涨
        recent_20 = df.iloc[-20:]
        amplitude = (recent_20['最高'].max() - recent_20['最低'].min()) / recent_20['最低'].min()
        is_flat = amplitude < 0.15
        is_up = (latest['收盘'] > latest['开盘']) and ((latest['收盘'] / df['收盘'].iloc[-2] - 1) < 0.04)
        
        if ma_glue and shrink_vol and is_flat and is_up:
            return True
        return False

    except Exception:
        return False

# ================= 主程序开始 =================
if __name__ == "__main__":
    print(">>> 正在获取全市场股票列表...")
    stock_list = ak.stock_zh_a_spot_em()
    
    # 剔除ST股，只看主板和创业板
    stock_list = stock_list[~stock_list['名称'].str.contains('ST|退')]
    
    # ⚠️ 测试阶段：只扫前100只股票。以后想全扫，把 [:100] 删掉
    test_list = stock_list.head(100) 
    
    results = []
    print(f">>> 开始扫描 {len(test_list)} 只股票，寻找爆发前夜...\n")
    
    for index, row in test_list.iterrows():
        code = row['代码']
        name = row['名称']
        price = row['最新价']
        
        # 简单的控制台进度提示
        print(f"正在扫描: {name} ({code})...", end="\r")
        
        if check_stock(code, name):
            print(f"\n🔥 发现目标！{name} ({code}) - 当前价: {price}")
            results.append({"代码": code, "名称": name, "现价": price})
            
        time.sleep(0.3) # 防止请求过快被封
        
    print("\n\n" + "="*40)
    
    # 保存到本地 Excel
    if results:
        result_df = pd.DataFrame(results)
        result_df.to_excel("爆发前夜名单.xlsx", index=False)
        print(f"✅ 扫描完成！共发现 {len(results)} 只目标股票。")
        print("✅ 名单已保存为【爆发前夜名单.xlsx】，请在左侧文件栏查看。")
        
        # 微信推送
        push_content = "\n".join([f"{r['名称']}({r['代码']}) - {r['现价']}元" for r in results])
        print("\n--- 准备推送到手机 ---")
        
        # ⚠️ 这里需要填入你的 PushPlus token
        # token = "你的token填在这里"
        # if token != "你的token填在这里":
        #     url = f"http://www.pushplus.plus/send?token={token}&title=爆发前夜选股&content=发现{len(results)}只股票：\n{push_content}"
        #     requests.get(url)
        #     print("✅ 已推送到微信！")
    else:
        print("今天没有符合爆发前夜特征的股票。")