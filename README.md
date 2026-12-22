# 📊 CSV 数据分析看板（Streamlit）

上传任意 CSV，即可在浏览器里完成数据预览、描述统计、交互图表、相关性分析与结果导出。未上传文件时使用内置示例数据（电子产品月度销售），开箱即可体验。

## 功能

- **数据预览**：表格预览、字段类型、缺失值概览（行数超过 500 时仅展示前 500 行）
- **描述统计**：数值列 describe、按类别字段分组聚合（均值 / 求和 / 计数）
- **图表分析**：数值分布直方图、类别对比柱状图、时间趋势折线、散点关系
- **相关性**：Pearson / Spearman 相关系数热力图
- **筛选**：数值区间、日期区间、类别多选、全文本列关键字搜索
- **导出**：筛选结果一键导出 CSV（UTF-8 BOM，Excel 打开不乱码）
- **编码兼容**：依次尝试 UTF-8 BOM / UTF-8 / GB18030 解析，兼容 Excel 导出的中文 CSV

## 目录结构

```
app.py             # 应用入口
requirements.txt   # 依赖
.gitignore
```

## 本地运行

```bash
pip install -r requirements.txt
streamlit run app.py
```

默认在 http://localhost:8501 打开。

## 部署

托管于 Streamlit Community Cloud，仓库与本应用入口为 `app.py`。

在线地址：https://wxd1112-csv-dashboard.streamlit.app

## 说明

示例数据由代码内置生成，不含任何真实用户数据；上传的文件仅在当前会话内存中解析，不做持久化存储。
