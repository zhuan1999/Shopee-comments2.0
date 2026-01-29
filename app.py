import streamlit as st
import pandas as pd
import requests
import json
import time
import re
from datetime import datetime

# 设置页面
st.set_page_config(page_title="Shopee评论爬取", layout="wide")
st.title("🛍️ Shopee评论爬取工具（工作版）")

# 创建Session并设置Headers
session = requests.Session()
session.headers.update({
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept': 'application/json, text/plain, */*',
    'Accept-Language': 'en-US,en;q=0.9,id;q=0.8',
    'Accept-Encoding': 'gzip, deflate, br',
    'Referer': 'https://shopee.co.id/',
    'X-Requested-With': 'XMLHttpRequest',
    'X-API-Source': 'pc',
    'Origin': 'https://shopee.co.id',
    'Connection': 'keep-alive',
    'Sec-Fetch-Dest': 'empty',
    'Sec-Fetch-Mode': 'cors',
    'Sec-Fetch-Site': 'same-origin',
    'TE': 'trailers',
})

def extract_item_info(url):
    """从URL提取商品信息"""
    patterns = [
        r'i\.(\d+)\.(\d+)',  # 主要模式
        r'item/(\d+)/(\d+)',
        r'product/(\d+)/(\d+)',
    ]
    
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1), match.group(2)  # shopid, itemid
    
    # 备用方法：尝试通过搜索页面信息提取
    try:
        response = session.get(url, timeout=10)
        html = response.text
        
        # 在页面中搜索itemid和shopid
        itemid_match = re.search(r'"itemid"\s*:\s*(\d+)', html)
        shopid_match = re.search(r'"shopid"\s*:\s*(\d+)', html)
        
        if itemid_match and shopid_match:
            return shopid_match.group(1), itemid_match.group(1)
    except:
        pass
    
    return None, None

def fetch_reviews_shopee_api(shopid, itemid, limit=100):
    """使用Shopee官方API获取评论"""
    all_reviews = []
    
    # Shopee官方API（需要验证）
    api_url = "https://shopee.co.id/api/v4/item/get_ratings"
    
    offset = 0
    page_size = 59  # Shopee每页最多59条
    
    progress_bar = st.progress(0)
    status_text = st.empty()
    
    try:
        while offset < limit:
            params = {
                'filter': 0,  # 0=所有评论
                'flag': 1,
                'itemid': itemid,
                'limit': page_size,
                'offset': offset,
                'shopid': shopid,
                'type': 0,
            }
            
            try:
                # 尝试不同地区的API端点
                api_endpoints = [
                    "https://shopee.co.id/api/v4/item/get_ratings",
                    "https://shopee.co.id/api/v2/item/get_ratings",
                    f"https://shopee.co.id/api/v4/item/get_ratings?itemid={itemid}&shopid={shopid}&offset={offset}&limit={page_size}",
                ]
                
                response = None
                for endpoint in api_endpoints:
                    try:
                        st.info(f"尝试API端点: {endpoint}")
                        response = session.get(endpoint, params=params, timeout=15)
                        if response.status_code == 200:
                            break
                    except:
                        continue
                
                if not response or response.status_code != 200:
                    st.error(f"API请求失败: {response.status_code if response else '无响应'}")
                    break
                
                data = response.json()
                
                if 'error' in data:
                    st.error(f"API返回错误: {data['error']}")
                    break
                
                if 'data' not in data or 'ratings' not in data['data']:
                    st.warning("评论数据格式异常")
                    break
                
                ratings = data['data']['ratings']
                
                if not ratings:
                    break  # 没有更多数据了
                
                for rating in ratings:
                    review = parse_rating(rating)
                    if review:
                        all_reviews.append(review)
                
                # 更新进度
                progress = min(100, int((offset / limit) * 100))
                progress_bar.progress(progress)
                status_text.text(f"已获取 {len(all_reviews)} 条评论...")
                
                offset += page_size
                
                # 延迟避免请求过快
                time.sleep(1)
                
            except Exception as e:
                st.error(f"请求出错: {str(e)}")
                break
        
        progress_bar.progress(100)
        status_text.text(f"完成！共获取 {len(all_reviews)} 条评论")
        
    except Exception as e:
        st.error(f"爬取过程出错: {str(e)}")
    
    return all_reviews

def parse_rating(rating_data):
    """解析评论数据"""
    try:
        # 用户名
        username = rating_data.get('author_username', '')
        if not username or username == 'null':
            username = f"user_{rating_data.get('userid', 'anonymous')}"
        
        # 评分
        rating = rating_data.get('rating_star', 0)
        
        # 评论内容
        comment = rating_data.get('comment', '')
        if not comment:
            comment = rating_data.get('detailed_rating', [{}])[0].get('comment', '')
        
        # 时间
        ctime = rating_data.get('ctime', 0)
        if ctime:
            try:
                review_time = datetime.fromtimestamp(ctime).strftime('%Y-%m-%d %H:%M')
            except:
                review_time = str(ctime)
        else:
            review_time = rating_data.get('mtime', '未知时间')
        
        # 产品变体
        variation = ''
        if rating_data.get('product_items'):
            item = rating_data['product_items'][0]
            variation = item.get('model_name', '')
        
        # 卖家回复
        seller_response = ''
        if rating_data.get('seller_reply'):
            seller_response = rating_data['seller_reply'].get('comment', '')
        
        return {
            '用户名': username,
            '时间': review_time,
            '评分': rating,
            '评论内容': comment,
            '产品变体': variation,
            '卖家回复': seller_response,
            '点赞数': rating_data.get('like_count', 0),
            '图片数': len(rating_data.get('images', [])),
        }
        
    except Exception as e:
        st.warning(f"解析评论失败: {str(e)}")
        return None

def fetch_reviews_from_page(url, max_reviews=50):
    """备用方法：从页面中提取可见的评论"""
    try:
        response = session.get(url, timeout=15)
        html = response.text
        
        reviews = []
        
        # 方法1：尝试从页面中的JSON数据提取
        json_patterns = [
            r'"ratings"\s*:\s*(\[.*?\])',
            r'window\.__STATE__\s*=\s*(\{.*?\})\s*;\s*</script>',
            r'"reviews"\s*:\s*(\[.*?\])',
        ]
        
        for pattern in json_patterns:
            match = re.search(pattern, html, re.DOTALL)
            if match:
                try:
                    json_str = match.group(1)
                    data = json.loads(json_str)
                    
                    if isinstance(data, list):
                        for item in data:
                            review = parse_review_from_json(item)
                            if review:
                                reviews.append(review)
                    
                    elif isinstance(data, dict):
                        # 查找嵌套的评论数据
                        def find_ratings(obj):
                            if isinstance(obj, dict):
                                if 'ratings' in obj:
                                    return obj['ratings']
                                for key, value in obj.items():
                                    result = find_ratings(value)
                                    if result:
                                        return result
                            elif isinstance(obj, list):
                                for item in obj:
                                    result = find_ratings(item)
                                    if result:
                                        return result
                            return None
                        
                        ratings = find_ratings(data)
                        if ratings:
                            for rating in ratings:
                                review = parse_rating(rating)
                                if review:
                                    reviews.append(review)
                    
                    if reviews:
                        return reviews
                        
                except json.JSONDecodeError:
                    continue
        
        # 方法2：尝试从HTML中提取可见的评论文本
        # 查找评论相关的div
        comment_patterns = [
            r'<div[^>]*class="[^"]*product-review[^"]*"[^>]*>([\s\S]*?)</div>',
            r'<div[^>]*class="[^"]*review[^"]*"[^>]*>([\s\S]*?)</div>',
            r'<div[^>]*data-sqe="review"[^>]*>([\s\S]*?)</div>',
        ]
        
        for pattern in comment_patterns:
            matches = re.findall(pattern, html)
            for match in matches:
                # 提取用户名
                user_match = re.search(r'<span[^>]*>([^<]+)</span>', match)
                username = user_match.group(1).strip() if user_match else "匿名用户"
                
                # 提取评分
                stars = match.count('★')
                rating = min(stars, 5)
                
                # 提取时间
                date_match = re.search(r'(\d{4}-\d{2}-\d{2})', match)
                review_time = date_match.group(1) if date_match else "未知时间"
                
                # 提取评论内容
                comment_match = re.search(r'<div[^>]*>([^<]+)</div>', match)
                comment = comment_match.group(1).strip() if comment_match else ""
                
                if comment:
                    reviews.append({
                        '用户名': username,
                        '时间': review_time,
                        '评分': rating,
                        '评论内容': comment,
                        '产品变体': '',
                        '卖家回复': '',
                        '点赞数': 0,
                        '图片数': 0,
                    })
                
                if len(reviews) >= max_reviews:
                    break
            
            if reviews:
                break
        
        return reviews
        
    except Exception as e:
        st.error(f"页面解析失败: {str(e)}")
        return []

def parse_review_from_json(item):
    """从JSON数据解析评论"""
    try:
        if isinstance(item, dict):
            return {
                '用户名': item.get('author_username', item.get('username', '匿名用户')),
                '时间': item.get('ctime', item.get('time', '未知时间')),
                '评分': item.get('rating_star', item.get('rating', 0)),
                '评论内容': item.get('comment', ''),
                '产品变体': item.get('model_name', item.get('variation', '')),
                '卖家回复': item.get('seller_response', ''),
                '点赞数': item.get('like_count', 0),
                '图片数': len(item.get('images', [])),
            }
    except:
        pass
    return None

def main():
    """主界面"""
    
    st.sidebar.header("配置选项")
    
    # 输入方式
    input_method = st.sidebar.radio("选择输入方式", ["商品URL", "手动输入ID"])
    
    if input_method == "商品URL":
        product_url = st.sidebar.text_input(
            "商品链接",
            value="https://shopee.co.id/Glad2Glow-Moisturizer-Series-Mencerahkan-Pencerah-Wajah-Anti-Jerawat-Penuaan-Hilangkan-Flek-Tenangkan-Kulit-Niacinamide-377-Retinol-Centella-Skincare-Pelembab-Esensi-Perawatan-Kulit-day-cream-tone-up-g2g-official-store-i.809769142.42800295602",
            help="粘贴Shopee商品完整链接"
        )
        
        if product_url:
            shopid, itemid = extract_item_info(product_url)
            
            if shopid and itemid:
                st.sidebar.success("✅ 成功解析商品信息")
                st.sidebar.info(f"店铺ID: `{shopid}`")
                st.sidebar.info(f"商品ID: `{itemid}`")
            else:
                st.sidebar.warning("⚠️ 无法解析URL，请检查格式")
                shopid, itemid = None, None
    else:
        shopid = st.sidebar.text_input("店铺ID", value="809769142")
        itemid = st.sidebar.text_input("商品ID", value="42800295602")
    
    # 爬取设置
    st.sidebar.subheader("爬取设置")
    max_reviews = st.sidebar.slider("最大评论数", 10, 500, 100, 10)
    
    method = st.sidebar.radio("爬取方法", ["API接口", "页面解析"], help="推荐先尝试API接口")
    
    if st.sidebar.button("🚀 开始爬取", type="primary", use_container_width=True):
        if shopid and itemid:
            st.session_state.start_scrape = True
            st.session_state.shopid = shopid
            st.session_state.itemid = itemid
            st.session_state.method = method
            st.session_state.max_reviews = max_reviews
        else:
            st.sidebar.error("请先输入有效的商品信息")
    
    # 主界面
    if st.session_state.get('start_scrape', False):
        shopid = st.session_state.shopid
        itemid = st.session_state.itemid
        method = st.session_state.method
        max_reviews = st.session_state.max_reviews
        
        st.header(f"正在爬取评论...")
        
        with st.spinner("正在获取评论数据，请稍候..."):
            if method == "API接口":
                reviews = fetch_reviews_shopee_api(shopid, itemid, max_reviews)
            else:
                # 使用备用页面解析方法
                if 'product_url' in locals():
                    reviews = fetch_reviews_from_page(product_url, max_reviews)
                else:
                    st.error("需要商品URL才能使用页面解析方法")
                    reviews = []
        
        if reviews:
            # 转换为DataFrame
            df = pd.DataFrame(reviews)
            
            st.success(f"✅ 成功获取 {len(df)} 条评论")
            
            # 显示统计信息
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.metric("总评论数", len(df))
            with col2:
                st.metric("平均评分", f"{df['评分'].mean():.1f}")
            with col3:
                st.metric("有图片评论", f"{df[df['图片数'] > 0].shape[0]}")
            with col4:
                st.metric("有卖家回复", f"{df[df['卖家回复'].str.len() > 0].shape[0]}")
            
            # 显示数据表格
            st.subheader("评论数据表")
            st.dataframe(
                df[['用户名', '时间', '评分', '评论内容']],
                use_container_width=True,
                hide_index=True,
                height=400
            )
            
            # 数据分析
            st.subheader("📊 数据分析")
            
            # 评分分布
            rating_counts = df['评分'].value_counts().sort_index()
            
            col1, col2 = st.columns(2)
            
            with col1:
                import plotly.graph_objects as go
                
                fig = go.Figure(data=[
                    go.Bar(
                        x=[f"{i}星" for i in rating_counts.index],
                        y=rating_counts.values,
                        marker_color=['#ff6b6b', '#ffa726', '#ffd166', '#06d6a0', '#118ab2']
                    )
                ])
                fig.update_layout(
                    title="评分分布",
                    xaxis_title="评分",
                    yaxis_title="数量",
                    height=300
                )
                st.plotly_chart(fig, use_container_width=True)
            
            with col2:
                # 评论长度分布
                df['评论长度'] = df['评论内容'].apply(len)
                avg_length = df['评论长度'].mean()
                st.metric("平均评论长度", f"{avg_length:.0f} 字符")
                
                # 最长和最短评论
                longest_idx = df['评论长度'].idxmax()
                shortest_idx = df['评论长度'].idxmin()
                
                with st.expander("查看最长评论"):
                    st.write(f"**用户**: {df.loc[longest_idx, '用户名']}")
                    st.write(f"**评分**: {df.loc[longest_idx, '评分']}星")
                    st.write(f"**内容**: {df.loc[longest_idx, '评论内容'][:500]}...")
                
                with st.expander("查看最短评论"):
                    st.write(f"**用户**: {df.loc[shortest_idx, '用户名']}")
                    st.write(f"**评分**: {df.loc[shortest_idx, '评分']}星")
                    st.write(f"**内容**: {df.loc[shortest_idx, '评论内容']}")
            
            # 导出选项
            st.subheader("💾 导出数据")
            
            col1, col2, col3 = st.columns(3)
            
            # CSV格式
            csv = df.to_csv(index=False, encoding='utf-8-sig').encode('utf-8-sig')
            col1.download_button(
                label="📥 下载CSV",
                data=csv,
                file_name=f"shopee_reviews_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                mime="text/csv",
                help="可用Excel直接打开"
            )
            
            # Excel格式
            import io
            output = io.BytesIO()
            with pd.ExcelWriter(output, engine='openpyxl') as writer:
                df.to_excel(writer, index=False, sheet_name='评论数据')
                
                # 添加汇总表
                summary = pd.DataFrame({
                    '统计项': ['总评论数', '平均评分', '有图片评论', '有卖家回复', '最长评论', '最短评论'],
                    '数值': [
                        len(df),
                        f"{df['评分'].mean():.2f}",
                        df[df['图片数'] > 0].shape[0],
                        df[df['卖家回复'].str.len() > 0].shape[0],
                        df['评论长度'].max(),
                        df['评论长度'].min()
                    ]
                })
                summary.to_excel(writer, index=False, sheet_name='数据汇总')
            
            col2.download_button(
                label="📊 下载Excel",
                data=output.getvalue(),
                file_name=f"shopee_reviews_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )
            
            # JSON格式
            json_str = df.to_json(orient='records', force_ascii=False, indent=2)
            col3.download_button(
                label="📄 下载JSON",
                data=json_str,
                file_name=f"shopee_reviews_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
                mime="application/json"
            )
            
            # 显示原始数据选项
            with st.expander("查看前10条原始数据"):
                st.json(df.head(10).to_dict('records'))
                
        else:
            st.error("未能获取到评论数据，请尝试以下方法：")
            st.markdown("""
            ### 解决方案：
            
            1. **使用备用页面解析方法**
               - 在侧边栏选择"页面解析"方法
            
            2. **手动获取API数据**
               - 打开商品页面，按F12打开开发者工具
               - 进入Network标签页，筛选XHR请求
               - 找到包含`get_ratings`的请求，复制其Headers信息
            
            3. **使用模拟浏览器方案**
               - 安装Selenium和ChromeDriver
               - 模拟真实浏览器访问
            """)
            
            # 提供手动API调试选项
            with st.expander("手动调试API"):
                api_url = f"https://shopee.co.id/api/v4/item/get_ratings?itemid={itemid}&shopid={shopid}&offset=0&limit=20"
                st.code(f"API URL:\n{api_url}")
                
                if st.button("测试API请求"):
                    try:
                        response = session.get(api_url, timeout=10)
                        st.code(f"状态码: {response.status_code}\n\n响应内容:\n{response.text[:1000]}...")
                    except Exception as e:
                        st.error(f"请求失败: {str(e)}")
    
    else:
        # 主界面说明
        st.info("""
        ### 使用说明：
        
        1. **在侧边栏输入商品信息**
           - 方式1：粘贴完整的Shopee商品URL
           - 方式2：手动输入店铺ID和商品ID
        
        2. **配置爬取选项**
           - 选择爬取方法（推荐先尝试API接口）
           - 设置最大评论数
        
        3. **开始爬取并分析**
           - 点击"开始爬取"按钮
           - 查看分析结果
           - 导出所需格式数据
        
        ### 常见问题：
        
        - **API返回403错误？** → 尝试使用"页面解析"方法
        - **无法解析URL？** → 请确保使用完整的Shopee商品链接
        - **数据量太少？** → 尝试增加最大评论数
        """)
        
        # 示例数据
        st.subheader("示例评论格式")
        example_df = pd.DataFrame({
            '用户名': ['m****', 'i****', 'a****'],
            '时间': ['2025-01-17', '2025-01-17 7:10', '2025-01-16'],
            '评分': [5, 4, 5],
            '评论内容': ['Tekstur cair dan ga lengket', 'Bila dipake rutin membuat wajah glowing', 'Sangat bagus produknya'],
            '产品变体': ['Glowing-30g', 'Glowing-100g', 'Glowing-50g'],
            '卖家回复': ['Terimakasih telah berbelanja', 'Terimakasih telah berbelanja', ''],
        })
        st.dataframe(example_df, use_container_width=True, hide_index=True)

if __name__ == "__main__":
    # 初始化session状态
    if 'start_scrape' not in st.session_state:
        st.session_state.start_scrape = False
    
    main()
