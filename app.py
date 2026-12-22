"""CSV 数据分析看板：上传任意 CSV，自动完成预览、统计、图表与导出。"""

import io

import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="CSV 数据分析看板", page_icon="📊", layout="wide")

MAX_RENDER_ROWS = 500


@st.cache_data(show_spinner=False)
def read_csv_bytes(data: bytes) -> pd.DataFrame:
    """按常见编码依次尝试解析 CSV，兼容 Excel 导出的中文文件。"""
    last_error = None
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return pd.read_csv(io.BytesIO(data), encoding=encoding)
        except UnicodeDecodeError as exc:
            last_error = exc
    raise ValueError(f"无法解析该 CSV 文件（编码不支持）：{last_error}")


@st.cache_data(show_spinner=False)
def sample_data() -> pd.DataFrame:
    """内置示例数据，未上传文件时开箱可用。"""
    cities = ["北京", "上海", "广州", "成都"]
    categories = ["笔记本", "显示器", "键盘", "耳机"]
    base_price = {"笔记本": 6200.0, "显示器": 1500.0, "键盘": 320.0, "耳机": 760.0}
    rows = []
    start = pd.Timestamp("2025-01-01")
    for month in range(12):
        current = start + pd.offsets.MonthBegin(month)
        for i, city in enumerate(cities):
            for j, category in enumerate(categories):
                units = 40 + (month * 3 + i * 7 + j * 5) % 23
                price = base_price[category] * (1 + (month + i - j) * 0.01)
                rows.append(
                    {
                        "日期": current,
                        "城市": city,
                        "产品类别": category,
                        "销量": units,
                        "单价": round(price, 2),
                        "销售额": round(units * price, 2),
                    }
                )
    return pd.DataFrame(rows)


def numeric_columns(frame: pd.DataFrame) -> list[str]:
    return frame.select_dtypes(include="number").columns.tolist()


def text_columns(frame: pd.DataFrame) -> list[str]:
    return frame.select_dtypes(include=["object", "string", "category"]).columns.tolist()


def datetime_columns(frame: pd.DataFrame) -> list[str]:
    return frame.select_dtypes(include=["datetime", "datetimetz"]).columns.tolist()


def build_filters(frame: pd.DataFrame) -> pd.DataFrame:
    """侧边栏筛选：数值区间、日期区间、类别多选、关键字搜索。"""
    st.sidebar.header("筛选")
    filtered = frame.copy()

    filter_col = st.sidebar.selectbox("筛选字段", ["（不筛选）"] + frame.columns.tolist())
    if filter_col != "（不筛选）":
        series = frame[filter_col]
        if pd.api.types.is_numeric_dtype(series) and series.notna().any():
            low, high = float(series.min()), float(series.max())
            if low < high:
                picked = st.sidebar.slider("取值范围", low, high, (low, high))
                filtered = filtered[filtered[filter_col].between(*picked)]
            else:
                st.sidebar.caption(f"该列取值恒为 {low:g}，无需筛选。")
        elif pd.api.types.is_datetime64_any_dtype(series) and series.notna().any():
            low, high = series.min().date(), series.max().date()
            picked = st.sidebar.date_input(
                "日期范围", (low, high), min_value=low, max_value=high
            )
            if isinstance(picked, tuple) and len(picked) == 2:
                filtered = filtered[
                    filtered[filter_col].dt.date.between(picked[0], picked[1])
                ]
        else:
            values = series.dropna().unique().tolist()
            if len(values) <= 60:
                picked = st.sidebar.multiselect("保留取值", sorted(map(str, values)))
                if picked:
                    filtered = filtered[filtered[filter_col].astype(str).isin(picked)]
            else:
                st.sidebar.caption(f"该列有 {len(values)} 个不同取值，请改用关键字搜索。")

    keyword = st.sidebar.text_input("关键字搜索（匹配所有文本列）").strip()
    if keyword:
        cols = text_columns(frame)
        if cols:
            hit = (
                filtered[cols]
                .astype(str)
                .apply(lambda s: s.str.contains(keyword, case=False, na=False))
                .any(axis=1)
            )
            filtered = filtered[hit]
        else:
            st.sidebar.warning("当前数据没有文本列，关键字搜索已忽略。")

    return filtered


def overview_tab(frame: pd.DataFrame) -> None:
    st.subheader("数据预览")
    st.dataframe(frame.head(MAX_RENDER_ROWS), width="stretch", height=420)
    if len(frame) > MAX_RENDER_ROWS:
        st.caption(f"仅展示前 {MAX_RENDER_ROWS} 行，共 {len(frame):,} 行。")

    left, right = st.columns(2)
    with left:
        st.markdown("**字段与类型**")
        st.dataframe(
            pd.DataFrame({"字段": frame.columns, "类型": frame.dtypes.astype(str).values}),
            width="stretch",
            hide_index=True,
        )
    with right:
        st.markdown("**缺失值概览**")
        missing = pd.DataFrame(
            {
                "缺失数": frame.isna().sum(),
                "缺失比例": (frame.isna().mean() * 100).round(2),
            }
        )
        st.dataframe(
            missing[missing["缺失数"] > 0].sort_values("缺失数", ascending=False),
            width="stretch",
        )
        if missing["缺失数"].sum() == 0:
            st.caption("没有缺失值。")


def stats_tab(frame: pd.DataFrame) -> None:
    st.subheader("描述统计")
    nums = numeric_columns(frame)
    if not nums:
        st.info("当前数据中没有数值列。")
        return
    desc = frame[nums].describe().T
    desc.insert(0, "字段", desc.index)
    st.dataframe(desc.round(3), width="stretch", hide_index=True)

    st.markdown("**按类别分组的均值（可选）**")
    cats = text_columns(frame)
    if not cats:
        st.caption("没有可用的文本列用于分组。")
        return
    group_col = st.selectbox("分组字段", cats, key="group_col")
    metric = st.selectbox("统计字段", nums, key="group_metric")
    agg = st.radio("聚合方式", ["均值", "求和", "计数"], horizontal=True)
    func = {"均值": "mean", "求和": "sum", "计数": "count"}[agg]
    grouped = (
        frame.groupby(group_col)[metric]
        .agg(func)
        .sort_values(ascending=False)
        .round(2)
        .reset_index()
    )
    st.dataframe(grouped, width="stretch", hide_index=True)


def charts_tab(frame: pd.DataFrame) -> None:
    st.subheader("图表分析")
    nums = numeric_columns(frame)
    cats = text_columns(frame)
    dates = datetime_columns(frame)

    if not nums:
        st.info("没有数值列，无法绘制图表。")
        return

    row1 = st.columns(2)
    with row1[0]:
        st.markdown("**数值分布**")
        col = st.selectbox("数值字段", nums, key="dist_col")
        bins = st.slider("分箱数量", 5, 60, 25)
        fig = px.histogram(frame, x=col, nbins=bins, template="plotly_white")
        fig.update_layout(margin=dict(t=20, b=20), height=360)
        st.plotly_chart(fig, width="stretch")

    with row1[1]:
        st.markdown("**类别对比**")
        if cats:
            cat_col = st.selectbox("类别字段", cats, key="cat_col")
            value_col = st.selectbox("数值字段 ", nums, key="cat_value")
            agg = st.radio("聚合", ["求和", "均值"], horizontal=True, key="cat_agg")
            func = "sum" if agg == "求和" else "mean"
            data = (
                frame.groupby(cat_col)[value_col]
                .agg(func)
                .sort_values(ascending=False)
                .head(20)
                .reset_index()
            )
            fig = px.bar(data, x=cat_col, y=value_col, template="plotly_white")
            fig.update_layout(margin=dict(t=20, b=20), height=360)
            st.plotly_chart(fig, width="stretch")
        else:
            st.caption("没有文本列，跳过类别对比。")

    st.markdown("**时间趋势**")
    if dates:
        date_col = st.selectbox("时间字段", dates, key="trend_date")
        value_col = st.selectbox("数值字段  ", nums, key="trend_value")
        freq = st.selectbox("聚合粒度", ["按日", "按周", "按月"], index=2)
        rule = {"按日": "D", "按周": "W", "按月": "MS"}[freq]
        trend = (
            frame.set_index(date_col)[value_col]
            .resample(rule)
            .sum()
            .reset_index()
            .dropna()
        )
        fig = px.line(trend, x=date_col, y=value_col, markers=True, template="plotly_white")
        fig.update_layout(margin=dict(t=20, b=20), height=360)
        st.plotly_chart(fig, width="stretch")
    else:
        st.caption("没有日期列，跳过时间趋势。")

    st.markdown("**散点关系**")
    if len(nums) >= 2:
        left, right = st.columns(2)
        x_col = left.selectbox("X 轴", nums, key="scatter_x")
        y_col = right.selectbox("Y 轴", nums, index=1, key="scatter_y")
        color = st.selectbox("着色字段（可选）", ["（无）"] + cats, key="scatter_color")
        color_arg = None if color == "（无）" else color
        fig = px.scatter(
            frame, x=x_col, y=y_col, color=color_arg, template="plotly_white", opacity=0.7
        )
        fig.update_layout(margin=dict(t=20, b=20), height=420)
        st.plotly_chart(fig, width="stretch")
    else:
        st.caption("数值列不足 2 个，跳过散点图。")


def correlation_tab(frame: pd.DataFrame) -> None:
    st.subheader("相关性分析")
    nums = numeric_columns(frame)
    if len(nums) < 2:
        st.info("至少需要 2 个数值列才能计算相关性。")
        return
    method = st.radio("相关系数", ["pearson", "spearman"], horizontal=True)
    corr = frame[nums].corr(method=method).round(3)
    fig = px.imshow(
        corr,
        text_auto=True,
        color_continuous_scale="RdBu_r",
        zmin=-1,
        zmax=1,
        template="plotly_white",
        aspect="auto",
    )
    fig.update_layout(height=max(380, 60 * len(nums)), margin=dict(t=20, b=20))
    st.plotly_chart(fig, width="stretch")
    st.dataframe(corr, width="stretch")


def export_tab(frame: pd.DataFrame, source: str) -> None:
    st.subheader("导出筛选结果")
    st.write(f"数据源：**{source}**；当前行数：**{len(frame):,}**；列数：**{len(frame.columns)}**")
    st.download_button(
        "下载筛选后的 CSV",
        data=frame.to_csv(index=False).encode("utf-8-sig"),
        file_name="filtered_data.csv",
        mime="text/csv",
        width="stretch",
    )
    st.caption("文件使用 UTF-8 BOM 编码，可直接用 Excel 打开而不乱码。")


def main() -> None:
    st.title("📊 CSV 数据分析看板")
    st.caption("上传 CSV 即可获得数据预览、描述统计、交互图表与结果导出。")

    st.sidebar.header("数据源")
    uploaded = st.sidebar.file_uploader("上传 CSV 文件", type=["csv"])
    if uploaded is not None:
        try:
            frame = read_csv_bytes(uploaded.getvalue())
        except Exception as exc:  # 解析失败时给出明确提示
            st.sidebar.error(str(exc))
            st.stop()
        source = uploaded.name
    else:
        frame = sample_data()
        source = "内置示例数据（电子产品月度销售）"
        st.sidebar.info("未上传文件，当前使用内置示例数据。")

    if frame.empty:
        st.warning("数据为空，请检查文件内容。")
        st.stop()

    filtered = build_filters(frame)

    metric_cols = st.columns(4)
    metric_cols[0].metric("筛选后行数", f"{len(filtered):,}")
    metric_cols[1].metric("列数", len(filtered.columns))
    metric_cols[2].metric("数值列", len(numeric_columns(filtered)))
    missing_rate = filtered.isna().to_numpy().mean() * 100 if len(filtered) else 0
    metric_cols[3].metric("缺失单元格占比", f"{missing_rate:.1f}%")

    if filtered.empty:
        st.warning("当前筛选条件下没有数据，请放宽筛选范围。")
        st.stop()

    tabs = st.tabs(["数据预览", "描述统计", "图表分析", "相关性", "导出"])
    with tabs[0]:
        overview_tab(filtered)
    with tabs[1]:
        stats_tab(filtered)
    with tabs[2]:
        charts_tab(filtered)
    with tabs[3]:
        correlation_tab(filtered)
    with tabs[4]:
        export_tab(filtered, source)


main()
