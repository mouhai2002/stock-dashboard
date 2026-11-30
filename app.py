
# ================= 必须放在文件最顶部 =================
import akshare_proxy_patch
from streamlit_autorefresh import st_autorefresh
# 这里的 auth_token 填入你刚刚在网页控制台复制的 Token
akshare_proxy_patch.install_patch(
    "101.201.173.125", 
    auth_token="202611308PWCNXY5", 
    retry=30,
    fast=True
)
# ======================================================

# 下面接着写你原来的 import 语句
# ... 上面是你写的 akshare_proxy_patch 初始化，保持不变 ...

# 下面接着写你原来的 import 语句
import streamlit as st
import pandas as pd
import numpy as np
import akshare as ak
from datetime import datetime, timedelta

# 下面接着写你的页面配置和业务代码


# ---------- 页面配置 ----------
st.set_page_config(page_title="五维市场看板", layout="wide")

# 可选：自动刷新（Streamlit 1.23+ 原生支持；旧版可 pip install streamlit-autorefresh）
st_autorefresh(interval=30 * 60 * 1000, key="market_refresh")

st.title("五维市场观察看板")
st.caption(f"数据更新时间：{datetime.now():%Y-%m-%d %H:%M}  ·  仅供参考，不构成投资建议")


# =====================================================================
# 工具函数
# =====================================================================
def _safe_latest(series):
    """取序列最后一个有效值"""
    s = pd.Series(series).dropna()
    return s.iloc[-1] if len(s) else np.nan

def _badge(signal: str) -> str:
    return {"偏多": "🟢 偏多", "偏空": "🔴 偏空", "中性": "🟡 中性"}.get(signal, "⚪ 未知")

def _percentile(series, value):
    """value 在 series 历史中的分位（0-100）"""
    s = pd.Series(series).dropna()
    if len(s) < 20 or pd.isna(value):
        return np.nan
    return (s < value).mean() * 100


# =====================================================================
# ① 趋势：沪深300 vs MA60
# =====================================================================
@st.cache_data(ttl=1800, show_spinner="加载沪深300行情...")
def load_trend():
    end = datetime.today().strftime("%Y%m%d")
    start = (datetime.today() - timedelta(days=400)).strftime("%Y%m%d")
    df = ak.index_zh_hist_em(symbol="000300", period="daily", start_date=start, end_date=end)
    df["日期"] = pd.to_datetime(df["日期"])
    df = df.sort_values("日期").reset_index(drop=True)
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


# =====================================================================
# ② 成交量 / 两融
# =====================================================================
@st.cache_data(ttl=1800, show_spinner="加载全市场成交额…")
def load_turnover():
    spot = ak.stock_zh_a_spot_em()
    amt = pd.to_numeric(spot["成交额"], errors="coerce")
    return amt.sum() / 1e8  # 亿元

@st.cache_data(ttl=3600, show_spinner="加载两融余额…")
def load_margin():
    """返回合并后的两融余额序列（亿元），带5日/20日动量"""
    end = datetime.today().strftime("%Y%m%d")
    start = (datetime.today() - timedelta(days=120)).strftime("%Y%m%d")

    # 上交所：单位元 → 亿元
    sse = ak.stock_margin_sse(start_date=start, end_date=end)
    sse["日期"] = pd.to_datetime(sse["信用交易日期"] if "信用交易日期" in sse.columns else sse.iloc[:, 0])
    sse["融资融券余额"] = pd.to_numeric(sse["融资融券余额"], errors="coerce") / 1e8
    sse_series = sse.set_index("日期")["融资融券余额"].sort_index()

    # 深交所：单位已是亿元
    szse_series = None
    try:
        szse = ak.stock_margin_szse(date=end)
        if szse is not None and len(szse):
            szse["日期"] = pd.to_datetime(szse.iloc[:, 0])
            szse["融资融券余额"] = pd.to_numeric(szse["融资融券余额"], errors="coerce")
            szse_series = szse.set_index("日期")["融资融券余额"].sort_index()
    except Exception:
        pass

    if szse_series is not None and len(szse_series):
        # 按日期对齐相加；缺失日不强行填充
        total = pd.concat([sse_series, szse_series], axis=1).dropna().sum(axis=1)
    else:
        total = sse_series

    if len(total) < 25:
        return None

    df = total.to_frame("两融余额")
    df["MA5"] = df["两融余额"].rolling(5).mean()
    df["MA20"] = df["两融余额"].rolling(20).mean()
    return df

def signal_margin(margin_df):
    if margin_df is None or len(margin_df) < 25:
        return "中性"
    last = margin_df.iloc[-1]
    if last["MA5"] > last["MA20"]:
        return "偏多"
    if last["MA5"] < last["MA20"]:
        return "偏空"
    return "中性"


# =====================================================================
# ③ 市场宽度：涨跌家数
# =====================================================================
@st.cache_data(ttl=600, show_spinner="统计涨跌家数…")
def load_breadth():
    spot = ak.stock_zh_a_spot_em()
    spot["涨跌幅"] = pd.to_numeric(spot["涨跌幅"], errors="coerce")
    up = int((spot["涨跌幅"] > 0).sum())
    down = int((spot["涨跌幅"] < 0).sum())
    flat = int((spot["涨跌幅"] == 0).sum())
    return up, down, flat

def signal_breadth(up, down):
    if down == 0:
        return "偏多"
    ratio = up / down
    if ratio >= 1.5:
        return "偏多"
    if ratio <= 0.67:
        return "偏空"
    return "中性"


# =====================================================================
# ④ 资金面：DR007 + 10Y 国债
# =====================================================================
@st.cache_data(ttl=3600, show_spinner="加载DR007与10Y国债…")
def load_rates():
    # DR007：repo_rate_hist 返回 FDR007 / FR007，优先 FDR007（银银间）
    end = datetime.today().strftime("%Y%m%d")
    start = (datetime.today() - timedelta(days=40)).strftime("%Y%m%d")
    repo = None
    try:
        repo = ak.repo_rate_hist(start_date=start, end_date=end)
        repo["date"] = pd.to_datetime(repo["date"])
        repo = repo.sort_values("date").reset_index(drop=True)
    except Exception:
        pass

    # 10Y 国债：bond_zh_us_rate 列名明确，直接取 “中国国债收益率10年”
    ten_y = None
    try:
        df10 = ak.bond_zh_us_rate(start_date="20240101")
        df10["日期"] = pd.to_datetime(df10["日期"])
        df10 = df10.sort_values("日期").reset_index(drop=True)
        col = next((c for c in df10.columns if "中国国债收益率10年" in str(c)), None)
        if col:
            ten_y = df10.set_index("日期")[col]
    except Exception:
        pass

    # 如果 bond_zh_us_rate 失败，回退到 bond_gb_zh_sina
    if ten_y is None:
        try:
            df_sina = ak.bond_gb_zh_sina(symbol="中国10年期国债")
            df_sina["date"] = pd.to_datetime(df_sina["date"])
            ten_y = df_sina.sort_values("date").set_index("date")["close"]
        except Exception:
            pass

    return repo, ten_y

def signal_rates(repo, ten_y):
    signals = []
    if repo is not None and len(repo) >= 21:
        col = "FDR007" if "FDR007" in repo.columns else ("FR007" if "FR007" in repo.columns else None)
        if col:
            s = pd.to_numeric(repo[col], errors="coerce").dropna()
            if len(s) >= 21:
                ma20 = s.rolling(20).mean()
                signals.append("偏多" if s.iloc[-1] < ma20.iloc[-1] else "偏空")
    if ten_y is not None and len(ten_y) >= 21:
        s = pd.to_numeric(ten_y, errors="coerce").dropna()
        if len(s) >= 21:
            ma20 = s.rolling(20).mean()
            signals.append("偏多" if s.iloc[-1] < ma20.iloc[-1] else "偏空")

    if not signals:
        return "中性"
    if signals.count("偏多") >= 1 and signals.count("偏空") == 0:
        return "偏多"
    if signals.count("偏空") >= 1 and signals.count("偏多") == 0:
        return "偏空"
    return "中性"


# =====================================================================
# ⑤ 估值与股债性价比（ERP）
# =====================================================================
@st.cache_data(ttl=3600, show_spinner="加载估值与ERP…")
def load_valuation():
    # 沪深300 PE：index_value_hist_funddb，先查确切名称
    pe_series = None
    try:
        names = ak.index_value_name_funddb()
        target = None
        for n in names:
            if "沪深300" in str(n) and "全收益" not in str(n):
                target = n
                break
        if target is None and len(names):
            target = names[0]
        if target:
            pe_df = ak.index_value_hist_funddb(symbol=target, indicator="市盈率")
            pe_df["日期"] = pd.to_datetime(pe_df["日期"])
            col = "市盈率" if "市盈率" in pe_df.columns else pe_df.columns[2]
            pe_series = pd.to_numeric(pe_df.sort_values("日期").set_index("日期")[col],
                                      errors="coerce").dropna()
    except Exception:
        pass

    # 10Y 国债（复用 load_rates 的逻辑，避免重复请求）
    ten_y = None
    try:
        df10 = ak.bond_zh_us_rate(start_date="20200101")
        df10["日期"] = pd.to_datetime(df10["日期"])
        col = next((c for c in df10.columns if "中国国债收益率10年" in str(c)), None)
        if col:
            ten_y = df10.sort_values("日期").set_index("日期")[col]
    except Exception:
        pass

    return pe_series, ten_y

def build_erp(pe_series, ten_y):
    if pe_series is None or ten_y is None or len(pe_series) < 60:
        return None
    # ERP = 1/PE - 10Y收益率（两者都按百分数处理，结果×100为百分点）
    df = pd.concat([(1 / pe_series * 100).rename("盈利收益率"),
                    ten_y.rename("国债10Y")], axis=1).dropna()
    df["ERP"] = df["盈利收益率"] - df["国债10Y"]
    return df

def signal_erp(erp_df):
    if erp_df is None or len(erp_df) < 60:
        return "中性", np.nan
    current = erp_df["ERP"].iloc[-1]
    pct = _percentile(erp_df["ERP"], current)
    if pd.isna(pct):
        return "中性", np.nan
    if pct >= 70:
        return "偏多", pct   # ERP高 → 股票相对便宜
    if pct <= 30:
        return "偏空", pct
    return "中性", pct


# =====================================================================
# 页面主体
# =====================================================================
trend_df = load_trend()
turnover = load_turnover()
margin_df = load_margin()
up, down, flat = load_breadth()
repo, ten_y = load_rates()
pe_series, ten_y_erp = load_valuation()
erp_df = build_erp(pe_series, ten_y_erp)

s1 = signal_trend(trend_df)
s2 = signal_margin(margin_df)
s3 = signal_breadth(up, down)
s4 = signal_rates(repo, ten_y)
s5, erp_pct = signal_erp(erp_df)

# ---------- 顶部综合信号 ----------
all_signals = [s1, s2, s3, s4, s5]
bull, bear = all_signals.count("偏多"), all_signals.count("偏空")

st.markdown("---")
if bull >= 3:
    st.success(f"### 综合信号：🟢 偏多　（{bull}/5 项偏多，{bear}/5 项偏空）")
elif bear >= 3:
    st.error(f"### 综合信号：🔴 偏空　（{bull}/5 项偏多，{bear}/5 项偏空）")
else:
    st.warning(f"### 综合信号：🟡 震荡 / 信号打架　（{bull}/5 偏多，{bear}/5 偏空）")
st.markdown("---")

# ---------- 五维明细 ----------
c1, c2 = st.columns(2)

with c1:
    st.subheader("① 趋势线（沪深300 vs MA60）")
    if trend_df is not None and len(trend_df) >= 65:
        last = trend_df.iloc[-1]
        st.metric("信号", _badge(s1),
                  delta=f"收盘 {last['收盘']:.2f}　MA60 {last['MA60']:.2f}")
        st.line_chart(trend_df.set_index("日期")[["收盘", "MA60"]].tail(120))
    else:
        st.info("趋势数据暂不可用")

    st.subheader("③ 市场宽度（涨跌家数）")
    st.metric("信号", _badge(s3),
              delta=f"上涨 {up}　下跌 {down}　平盘 {flat}")

    st.subheader("⑤ 估值与股债性价比（ERP）")
    if erp_df is not None:
        st.metric("信号", _badge(s5),
                  delta=f"ERP {erp_df['ERP'].iloc[-1]:.2f}%　历史分位 {erp_pct:.0f}%"
                  if not pd.isna(erp_pct) else f"ERP {erp_df['ERP'].iloc[-1]:.2f}%")
        st.line_chart(erp_df["ERP"].tail(500))
    else:
        st.info("ERP 数据暂不可用（需要 PE 与 10Y 同时可用）")

with c2:
    st.subheader("② 成交量 / 两融")
    st.metric("全市场成交额", f"{turnover:,.0f} 亿元" if pd.notna(turnover) else "—")
    st.metric("两融信号", _badge(s2))
    if margin_df is not None:
        st.line_chart(margin_df[["两融余额", "MA5", "MA20"]].tail(120))
    else:
        st.info("两融数据暂不可用")

    st.subheader("④ 资金面（DR007 / 10Y）")
    st.metric("资金面信号", _badge(s4))
    if repo is not None and len(repo) >= 5:
        col = "FDR007" if "FDR007" in repo.columns else ("FR007" if "FR007" in repo.columns else None)
        if col:
            st.line_chart(repo.set_index("date")[col].tail(60))
    if ten_y is not None and len(ten_y) >= 5:
        st.line_chart(ten_y.tail(120))

st.caption("判定逻辑：趋势看沪深300与MA60方向；两融看MA5 vs MA20；宽度看涨跌比；"
           "资金面看DR007/10Y是否低于20日均线；ERP看历史分位（≥70%偏多，≤30%偏空）。"
           "单一指标不构成决策依据，多数同向才视为方向。")