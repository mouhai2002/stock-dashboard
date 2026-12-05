import streamlit as st
import pandas as pd
import numpy as np
import akshare as ak
from datetime import datetime, timedelta
from streamlit_autorefresh import st_autorefresh
import plotly.graph_objects as go

# ================= 页面配置 =================
st.set_page_config(page_title="五维市场看板", layout="wide")

# 自动刷新（30分钟）
st_autorefresh(interval=30 * 60 * 1000, key="market_refresh")

st.title("📊 五维市场观察看板")
st.caption(f"数据更新时间：{datetime.now().strftime('%Y-%m-%d %H:%M')} · 仅供参考，不构成投资建议")

# ================= 1. 趋势维度 (沪深300 + 18日均线) =================
@st.cache_data(ttl=1800, show_spinner="加载沪深300行情...")
def load_trend():
    try:
        df = ak.index_zh_daily_sina(symbol="sh000300")
        df['date'] = pd.to_datetime(df['date'])
        df = df.sort_values("date").reset_index(drop=True)
        
        # 截取近400天数据，防穿越
        end = datetime.today()
        start = end - timedelta(days=400)
        df = df[(df['date'] <= pd.to_datetime(end)) & (df['date'] >= pd.to_datetime(start))]
        
        df = df.rename(columns={'date': '日期', 'close': '收盘'})
        df['收盘'] = pd.to_numeric(df['收盘'], errors='coerce')
        df = df.dropna(subset=['收盘'])
        
        # 核心优化：计算18日均线
        df["MA18"] = df["收盘"].rolling(18).mean()
        return df
    except Exception as e:
        st.error(f"行情获取失败: {e}")
        return None

def signal_trend(df):
    if df is None or len(df) < 20:
        return "数据不足", "未知"
    last, prev = df.iloc[-1], df.iloc[-2]
    above = last["收盘"] > last["MA18"]
    ma_up = last["MA18"] > prev["MA18"]
    
    if above and ma_up: return "偏多", "站上18日线且向上"
    if (not above) and (not ma_up): return "偏空", "跌破18日线且向下"
    return "震荡", "均线附近纠缠"

# ================= 2. 资金维度 (大盘主力净流入) =================
@st.cache_data(ttl=1800, show_spinner="加载资金流向...")
def load_fund_flow():
    try:
        # 获取大盘资金流
        df = ak.stock_market_fund_flow()
        # 取最新一行
        latest = df.iloc[-1]
        # 兼容不同版本的列名
        main_inflow = pd.to_numeric(latest.get('主力净流入-净额', 0), errors='coerce')
        return main_inflow / 1e8 # 转为亿元
    except Exception as e:
        return None

# ================= 3. 成交量维度 (全市场成交额 + 5日对比) =================
@st.cache_data(ttl=1800, show_spinner="加载成交量...")
def load_turnover():
    try:
        spot = ak.stock_zh_a_spot_sina()
        col = "成交额" if "成交额" in spot.columns else "amount"
        amt = pd.to_numeric(spot[col], errors="coerce")
        amt = amt[amt > 0] # 剔除异常值
        return amt.sum() / 1e8
    except Exception as e:
        return None

# ================= 4. 赚钱效应维度 (涨跌家数 + 涨停数) =================
@st.cache_data(ttl=1800, show_spinner="加载赚钱效应...")
def load_breadth():
    try:
        spot = ak.stock_zh_a_spot_sina()
        col_pct = "涨跌幅" if "涨跌幅" in spot.columns else "changepercent"
        pct = pd.to_numeric(spot[col_pct], errors="coerce")
        
        up_count = len(pct[pct > 0])
        down_count = len(pct[pct < 0])
        
        # 获取涨停跌停数量 (使用涨停池接口，可能稍慢)
        try:
            zt_df = ak.stock_zt_pool_em(date=datetime.today().strftime('%Y%m%d'))
            zt_count = len(zt_df) if zt_df is not None else 0
        except:
            zt_count = "未知"
            
        return up_count, down_count, zt_count
    except Exception as e:
        return None, None, None

# ================= 5. 估值维度 (沪深300 PE分位) =================
@st.cache_data(ttl=3600, show_spinner="加载估值数据...")
def load_valuation():
    try:
        # 获取沪深300历史PE数据
        df = ak.stock_index_pe_lg(symbol="沪深300")
        df['日期'] = pd.to_datetime(df['日期'])
        df = df.sort_values('日期')
        
        current_pe = df.iloc[-1]['市盈率']
        # 计算近10年（或全部数据）的分位数
        percentile = (df['市盈率'] < current_pe).mean() * 100
        return current_pe, percentile
    except Exception as e:
        return None, None

# ================= 核心逻辑渲染 =================

df_trend = load_trend()
trend_signal, trend_desc = signal_trend(df_trend)
fund_flow = load_fund_flow()
turnover = load_turnover()
up_count, down_count, zt_count = load_breadth()
current_pe, pe_percentile = load_valuation()

st.markdown("### 📋 五维体检表")

# 构建 5 列来展示 5 个维度
col1, col2, col3, col4, col5 = st.columns(5)

with col1:
    st.markdown("**① 趋势维度**")
    if trend_signal == "偏多":
        st.success(f"✅ 偏多\n\n{trend_desc}")
    elif trend_signal == "偏空":
        st.error(f"❌ 偏空\n\n{trend_desc}")
    else:
        st.warning(f"⚠️ 震荡\n\n{trend_desc}")

with col2:
    st.markdown("**② 资金维度**")
    if fund_flow is not None:
        if fund_flow > 0:
            st.success(f"✅ 净流入\n\n{fund_flow:.2f} 亿")
        else:
            st.error(f"❌ 净流出\n\n{fund_flow:.2f} 亿")
    else:
        st.info("⚪ 数据获取失败")

with col3:
    st.markdown("**③ 成交量维度**")
    if turnover is not None:
        # 简单设定一个2万亿的阈值，或者你可以获取历史均值对比
        if turnover > 10000: 
            st.success(f"✅ 放量\n\n{turnover:.2f} 亿")
        else:
            st.warning(f"⚠️ 缩量\n\n{turnover:.2f} 亿")
    else:
        st.info("⚪ 数据获取失败")

with col4:
    st.markdown("**④ 赚钱效应**")
    if up_count is not None and down_count is not None:
        if up_count > down_count:
            st.success(f"✅ 涨多跌少\n\n涨{up_count} 跌{down_count}\n\n涨停: {zt_count}")
        else:
            st.error(f"❌ 跌多涨少\n\n涨{up_count} 跌{down_count}\n\n涨停: {zt_count}")
    else:
        st.info("⚪ 数据获取失败")

with col5:
    st.markdown("**⑤ 估值维度**")
    if pe_percentile is not None:
        if pe_percentile < 30:
            st.success(f"✅ 历史低位\n\nPE分位: {pe_percentile:.1f}%")
        elif pe_percentile > 70:
            st.error(f"❌ 历史高位\n\nPE分位: {pe_percentile:.1f}%")
        else:
            st.warning(f"⚠️ 估值适中\n\nPE分位: {pe_percentile:.1f}%")
    else:
        st.info("⚪ 数据获取失败")

st.markdown("---")

# ================= 综合定性输出 =================
st.markdown("### 🎯 大盘综合定性")

# 简单的打分逻辑（你可以根据自己的体系修改）
score = 0
if trend_signal == "偏多": score += 2
elif trend_signal == "震荡": score += 1
if fund_flow and fund_flow > 0: score += 2
if turnover and turnover > 10000: score += 1
if up_count and down_count and up_count > down_count: score += 1
if pe_percentile and pe_percentile < 50: score += 1

if score >= 6:
    st.success("🟢 **当前定性：多头** —— 五个维度共振向好，可适当增加仓位。")
elif score >= 3:
    st.warning("🟡 **当前定性：震荡** —— 市场存在分歧，建议控制仓位，高抛低吸。")
else:
    st.error("🔴 **当前定性：空头** —— 多数指标偏弱，建议防守为主，多看少动。")

st.markdown("---")

# ================= 近期走势图表 =================
if df_trend is not None and not df_trend.empty:
    st.subheader("📈 沪深300近期走势 (收盘价 vs 18日均线)")
    
    fig = go.Figure()
    # 收盘价线
    fig.add_trace(go.Scatter(x=df_trend['日期'], y=df_trend['收盘'], mode='lines', name='收盘价', line=dict(color='#1f77b4', width=2)))
    # 18日均线
    fig.add_trace(go.Scatter(x=df_trend['日期'], y=df_trend['MA18'], mode='lines', name='MA18', line=dict(dash='dash', color='#ff7f0e')))
    
    fig.update_yaxes(rangemode="tozero")
    fig.update_layout(height=350, margin=dict(l=0, r=0, t=10, b=0), hovermode="x unified")
    
    st.plotly_chart(fig, use_container_width=True)