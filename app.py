import streamlimport streamlit as st
import pandas as pd
import numpy as np
import akshare as ak
from datetime import datetime, timedelta
from streamlit_autorefresh import st_autorefresh

# ================= 页面配置 =================
st.set_page_config(page_title="五维市场看板", layout="wide")

# 可选：自动刷新（30分钟）
st_autorefresh(interval=30 * 60 * 1000, key="market_refresh")

st.title("五维市场观察看板")
st.caption(f"数据更新时间：{datetime.now().strftime('%Y-%m-%d %H:%M')} · 仅供参考，不构成投资建议")

# ================= 数据获取函数 =================

@st.cache_data(ttl=1800, show_spinner="加载沪深300行情...")
def load_trend():
    end = datetime.today()
    start = end - timedelta(days=400)
    
    # 适配 akshare 新版接口
    df = ak.index_zh_daily_sina(symbol="sh000300")
    
    # 数据清洗与格式化
    df['date'] = pd.to_datetime(df['date'])
    df = df.sort_values("date").reset_index(drop=True)
    
    # 截取近400天的数据
    df = df[df['date'] >= pd.to_datetime(start)]
    
    # 将新浪的英文列名重命名为中文列名，以兼容后续逻辑
    df = df.rename(columns={'date': '日期', 'close': '收盘'})
    
    # 计算 MA60
    df["MA60"] = df["收盘"].rolling(60).mean()
    return df


def signal_trend(df):
    if df is None or len(df) < 65:
        return "中性"
    last, prev5 = df.iloc[-1], df.iloc[-6]
    above = last["收盘"] > last["MA60"]
    ma_up = last["MA60"] > prev5["MA60"]
    
    if above and ma_up:
        return "偏多"
    if (not above) and (not ma_up):
        return "偏空"
    return "中性"


@st.cache_data(ttl=1800, show_spinner="加载全市场成交额...")
def load_turnover():
    try:
        # 适配 akshare 新版接口：使用 stock_zh_a_spot_sina
        spot = ak.stock_zh_a_spot_sina()
        
        # 新浪接口的列名可能包含 "成交额" 或 "amount"
        col = "成交额" if "成交额" in spot.columns else "amount"
        amt = pd.to_numeric(spot[col], errors="coerce")
        return amt.sum() / 1e8  # 亿元
    except Exception as e:
        st.warning(f"成交额获取失败: {e}")
        return 0.0

# ================= 业务逻辑渲染 =================

try:
    df_trend = load_trend()
    trend_signal = signal_trend(df_trend)
    turnover = load_turnover()

    col1, col2 = st.columns(2)
    with col1:
        st.metric(label="沪深300趋势信号", value=trend_signal)
    with col2:
        st.metric(label="全市场成交额 (亿元)", value=f"{turnover:.2f}")

    st.subheader("沪深300近期走势")
    # 画图展示收盘价和 MA60
    st.line_chart(df_trend.set_index("日期")[["收盘", "MA60"]])

except Exception as e:
    st.error(f"数据加载失败，请稍后再试。错误信息: {e}")