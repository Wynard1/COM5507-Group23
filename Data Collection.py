from selenium import webdriver
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import WebDriverException, TimeoutException
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
import pickle
import time
import os
import csv
import re
import json
import sys
import tempfile
import shutil

# 全局变量
temp_dir = ""
mini_flag = True
driver = None  # 全局driver，方便所有函数访问


def write_error_log(message):
    with open("video_errorlist.txt", "a") as file:
        file.write(message + "\n")


def save_progress(progress):
    """保存进度（仅用于中途中断恢复，默认从头开始）"""
    max_retries = 50
    retries = 0
    while retries < max_retries:
        try:
            with open("progress.txt", "w", encoding='utf-8') as f:
                json.dump(progress, f)
            break
        except PermissionError as e:
            retries += 1
            print(f"进度存档权限错误: {e}，{retries}/50重试...")
            time.sleep(5)
    else:
        print("进度存档失败，退出程序")
        sys.exit(1)


def parse_cookie_string(cookie_str):
    """解析用户输入的Cookie字符串"""
    cookies = []
    cookie_pairs = [pair.strip() for pair in cookie_str.split(';') if pair.strip()]
    for pair in cookie_pairs:
        if '=' not in pair:
            continue
        name, value = pair.split('=', 1)
        name = name.strip()
        value = value.strip()
        cookie = {
            'name': name,
            'value': value,
            'path': '/',
            'httpOnly': False,
            'secure': False,
            'sameSite': 'Lax'
        }
        if name in ['SESSDATA', 'bili_jct', 'DedeUserID', 'DedeUserID__ckMd5', 'sid']:
            cookie['httpOnly'] = True
            cookie['secure'] = True
            cookie['domain'] = '.bilibili.com'
        cookies.append(cookie)
    return cookies


def load_cookies_from_input(driver, cookie_str):
    """从用户输入加载Cookies（直接输入，无选择）"""
    try:
        driver.get("https://www.bilibili.com/")
        time.sleep(1)  # 缩短等待
        cookies = parse_cookie_string(cookie_str)
        for cookie in cookies:
            try:
                cookie_clean = cookie.copy()
                if 'domain' not in cookie_clean and cookie_clean['name'] not in ['SESSDATA', 'bili_jct', 'DedeUserID',
                                                                                 'DedeUserID__ckMd5', 'sid']:
                    del cookie_clean['domain']
                driver.add_cookie(cookie_clean)
            except Exception as e:
                print(f"忽略无效Cookie {cookie['name']}: {e}")
        print("已加载用户输入的有效Cookies")
        return True
    except Exception as e:
        print(f"Cookies加载失败: {e}")
        return False


def get_user_cookie_input():
    """获取用户输入的Cookie（直接显示输入框）"""
    print("\n=== 请输入B站Cookies ===")
    print("获取方法：")
    print("1. 登录B站 → F12开发者工具 → 应用 → Cookies → https://www.bilibili.com")
    print("2. 复制所有'名称=值'对，格式：name1=value1; name2=value2; ...")
    print("3. 关键Cookie：SESSDATA、bili_jct、DedeUserID、DedeUserID__ckMd5")
    print("=" * 60)
    while True:
        cookie_str = input("粘贴Cookie字符串（回车确认）：\n")
        if cookie_str.strip():
            key_cookies = ['SESSDATA', 'bili_jct', 'DedeUserID']
            missing = [k for k in key_cookies if k not in cookie_str]
            if missing:
                print(f"警告：缺少关键Cookie {missing}，可能登录失败！")
                if input("继续？(y/n，默认y)：").strip().lower() != 'y':
                    continue
            return cookie_str.strip()
        print("Cookie不能为空，请重新输入！")


def get_video_urls_input():
    """获取用户输入的视频地址（支持多个，换行分隔）"""
    print("\n=== 请输入B站视频地址 ===")
    print("格式要求：")
    print("1. 完整链接：https://www.bilibili.com/video/XXX 或 https://b23.tv/XXX")
    print("2. 多个视频请用换行分隔，空行会自动忽略")
    print("3. 示例：")
    print("   https://www.bilibili.com/video/BV1234567890")
    print("   https://b23.tv/ABCdefGHI")
    print("=" * 60)
    while True:
        print("粘贴视频链接（输入完成后按回车，空行结束输入）：")
        lines = []
        while True:
            line = input().strip()
            if not line:
                break
            lines.append(line)

        if not lines:
            print("视频地址不能为空，请重新输入！")
            continue

        # 过滤有效链接
        valid_urls = []
        invalid_urls = []
        for url in lines:
            # 支持bilibili.com和b23.tv两种链接
            if re.match(r'https?://(www\.bilibili\.com/video/|b23\.tv/)', url):
                valid_urls.append(url)
            else:
                invalid_urls.append(url)

        if invalid_urls:
            print(f"\n⚠️  以下{len(invalid_urls)}个链接格式无效，已过滤：")
            for idx, invalid in enumerate(invalid_urls, 1):
                print(f"  {idx}. {invalid}")

        if valid_urls:
            print(f"\n✅ 成功识别{len(valid_urls)}个有效视频链接")
            return valid_urls
        else:
            print("❌ 未识别到任何有效视频链接，请重新输入！")


def get_scroll_count_input():
    """获取用户输入的滚动次数（标注滚动一次约20条评论）"""
    print("\n=== 请输入评论区滚动次数 ===")
    print("📢 重要提示：滚动一次约加载20条评论")
    print("建议值：")
    print(" - 少量评论（100条内）：5次")
    print(" - 中等评论（500条内）：25次")
    print(" - 大量评论（1000条内）：50次")
    print("注意：滚动次数过多可能导致加载缓慢，建议根据实际需求输入")
    print("=" * 60)
    while True:
        scroll_input = input("请输入滚动次数（默认10次，直接回车使用默认值）：").strip()
        if not scroll_input:
            return 10  # 默认滚动10次
        try:
            scroll_count = int(scroll_input)
            if scroll_count >= 0:
                if scroll_count == 0:
                    print("⚠️  滚动次数为0，将只加载初始显示的评论（约20条）")
                    confirm = input("确认使用0次滚动？(y/n，默认y)：").strip().lower()
                    if confirm != 'n':
                        return 0
                else:
                    print(f"✅ 已设置滚动次数：{scroll_count}次（预计加载约{scroll_count * 20}条评论）")
                    return scroll_count
            else:
                print("❌ 滚动次数不能为负数，请重新输入！")
        except ValueError:
            print("❌ 请输入有效的数字！")


def verify_login_status(driver):
    """验证登录状态"""
    print("\n=== 验证登录状态 ===")
    driver.get("https://space.bilibili.com/")
    time.sleep(3)  # 缩短等待
    print(f"当前URL: {driver.current_url}")
    if "login" in driver.current_url or "passport" in driver.current_url:
        print("❌ 被重定向到登录页，Cookie无效")
        return False
    if re.search(r'space\.bilibili\.com/(\d+)', driver.current_url):
        print("✅ 登录成功！")
        return True
    print("\n⚠️  自动验证不确定，请查看浏览器窗口确认是否已登录？")
    return input("已登录输入y，未登录输入n（默认y）：").strip().lower() != 'n'


def get_shadow_root(element):
    """获取Shadow DOM根元素（简化调用）"""
    global driver
    return driver.execute_script('return arguments[0].shadowRoot', element)


def wait_for_shadow_element(shadow_root, selector, timeout=8):
    """等待Shadow DOM中的元素出现（缩短超时时间）"""
    try:
        return WebDriverWait(driver, timeout).until(
            lambda d: shadow_root.find_element(By.CSS_SELECTOR, selector)
        )
    except TimeoutException:
        return None


def extract_content_from_rich_text(rich_text_element):
    """提取富文本内容（严格按用户路径）"""
    try:
        # 路径：bili-rich-text -> shadowRoot -> #contents -> span
        shadow_rich_text = get_shadow_root(rich_text_element)
        if not shadow_rich_text:
            return ""

        contents = wait_for_shadow_element(shadow_rich_text, "#contents", 3)
        if not contents:
            return ""

        # 提取所有文本节点（span）和表情（img）
        content_parts = []

        # 文本节点（用户路径明确是span）
        text_spans = contents.find_elements(By.CSS_SELECTOR, "span")
        for span in text_spans:
            text = span.text.strip()
            if text:
                content_parts.append(text)

        # 表情节点（img的alt属性）
        emoji_imgs = contents.find_elements(By.CSS_SELECTOR, "img")
        for img in emoji_imgs:
            alt_text = img.get_attribute("alt")
            if alt_text:
                content_parts.append(alt_text)

        return ''.join(content_parts)
    except Exception as e:
        print(f"提取内容失败: {str(e)[:50]}")
        return ""


def click_view_more_button(thread_shadow):
    """只点击一次按钮（缩短等待，提高效率）"""
    SUPPORTED_BTN_TEXTS = ["查看更多回复", "回复", "展开回复", "查看回复", "点击查看"]
    try:
        # 严格按用户提供的按钮路径
        replies_container = thread_shadow.find_element(By.CSS_SELECTOR, "#replies")
        replies_renderer = replies_container.find_element(By.CSS_SELECTOR, "bili-comment-replies-renderer")
        shadow_replies = get_shadow_root(replies_renderer)
        if not shadow_replies:
            print("未找到回复区域Shadow DOM")
            return False

        # 滚动到按钮位置（缩短等待）
        view_more_container = shadow_replies.find_element(By.CSS_SELECTOR, "#view-more")
        driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});",
                              view_more_container)
        time.sleep(0.8)  # 大幅缩短滚动后等待

        # 定位到最终button
        text_button = shadow_replies.find_element(By.CSS_SELECTOR, "#view-more > bili-text-button")
        shadow_text_btn = get_shadow_root(text_button)
        if not shadow_text_btn:
            print("未找到按钮的Shadow DOM")
            return False

        view_more_button = shadow_text_btn.find_element(By.CSS_SELECTOR, "button")
        btn_text = view_more_button.text.strip()

        if btn_text in SUPPORTED_BTN_TEXTS:
            print(f"找到按钮（文本：{btn_text}），执行点击...")
            driver.execute_script("arguments[0].click();", view_more_button)
            print("按钮点击完成（结构已刷新）")
            return True
        else:
            print(f"按钮文本不支持（当前：{btn_text}）")
            return False
    except Exception as e:
        print(f"点击按钮失败: {str(e)[:50]}")
        return False


def extract_replies(thread_index):
    """点击后完全重新定位，从顶层提取回复（缩短等待）"""
    replies = []
    try:
        print("开始提取回复（完全重新定位元素）...")
        # 1. 最顶层：#commentapp > bili-comments -> shadowRoot
        comment_app = driver.find_element(By.CSS_SELECTOR, "#commentapp > bili-comments")
        shadow_comment_app = get_shadow_root(comment_app)
        if not shadow_comment_app:
            print("未找到评论区顶层Shadow DOM")
            return replies

        # 2. #feed -> bili-comment-thread-renderer（指定索引）
        feed = shadow_comment_app.find_element(By.CSS_SELECTOR, "#feed")
        comment_threads = feed.find_elements(By.CSS_SELECTOR, "bili-comment-thread-renderer")
        if thread_index >= len(comment_threads):
            print("评论线程索引超出范围")
            return replies

        target_thread = comment_threads[thread_index]
        thread_shadow = get_shadow_root(target_thread)
        if not thread_shadow:
            print("未找到评论线程Shadow DOM")
            return replies

        # 3. #replies > bili-comment-replies-renderer -> shadowRoot
        replies_container = thread_shadow.find_element(By.CSS_SELECTOR, "#replies")
        replies_renderer = replies_container.find_element(By.CSS_SELECTOR, "bili-comment-replies-renderer")
        shadow_replies = get_shadow_root(replies_renderer)
        if not shadow_replies:
            print("未找到回复区域Shadow DOM")
            return replies

        # 4. 等待回复容器#expander-contents加载（缩短到10秒）
        print("等待回复容器加载...")
        expander_contents = wait_for_shadow_element(shadow_replies, "#expander-contents", 10)
        if not expander_contents:
            print("未找到回复内容容器（#expander-contents）")
            return replies

        # 5. 提取所有回复
        reply_renderers = expander_contents.find_elements(By.CSS_SELECTOR, "bili-comment-reply-renderer")
        print(f"找到{len(reply_renderers)}条回复项")

        for idx, reply_renderer in enumerate(reply_renderers):
            try:
                reply_shadow = get_shadow_root(reply_renderer)
                if not reply_shadow:
                    print(f"第{idx + 1}条回复无Shadow DOM")
                    continue

                main_content = reply_shadow.find_element(By.CSS_SELECTOR, "#main")
                rich_text = main_content.find_element(By.CSS_SELECTOR, "bili-rich-text")

                # 提取回复内容
                reply_content = extract_content_from_rich_text(rich_text)
                if reply_content:
                    print(f"回复{idx + 1}：{reply_content}")
                    replies.append(reply_content)
            except Exception as e:
                print(f"提取第{idx + 1}条回复失败: {str(e)[:50]}")
                continue

        # 分页处理（缩短等待）
        try:
            pagination = shadow_replies.find_element(By.CSS_SELECTOR, ".pagination")
            next_btn = pagination.find_element(By.CSS_SELECTOR, "button:nth-last-child(1)")
            if next_btn.text.strip() == "下一页":
                print("发现分页，尝试加载下一页...")
                driver.execute_script("arguments[0].click();", next_btn)
                time.sleep(2)  # 缩短分页等待
                next_replies = extract_replies(thread_index)
                replies.extend(next_replies)
        except Exception:
            print("无分页或分页提取失败")

        print(f"共提取到{len(replies)}条有效回复")
        return replies
    except Exception as e:
        print(f"回复提取主错误: {str(e)}")
        return replies


def extract_comments():
    """提取一级评论（缩短等待，提高效率）"""
    comments = []
    try:
        WebDriverWait(driver, 20).until(  # 缩短评论区加载超时
            EC.presence_of_element_located((By.CSS_SELECTOR, "#commentapp > bili-comments"))
        )

        comment_app = driver.find_element(By.CSS_SELECTOR, "#commentapp > bili-comments")
        shadow1 = get_shadow_root(comment_app)
        if not shadow1:
            print("未找到评论区Shadow DOM")
            return comments

        feed = shadow1.find_element(By.CSS_SELECTOR, "#feed")
        comment_threads = feed.find_elements(By.CSS_SELECTOR, "bili-comment-thread-renderer")
        total_threads = len(comment_threads)
        print(f"找到 {total_threads} 条一级评论线程")

        for thread_idx, thread in enumerate(comment_threads):
            try:
                thread_shadow = get_shadow_root(thread)
                if not thread_shadow:
                    continue

                # 提取一级评论内容
                comment_container = thread_shadow.find_element(By.CSS_SELECTOR, "#comment")
                shadow_comment = get_shadow_root(comment_container)
                if not shadow_comment:
                    continue

                content_container = shadow_comment.find_element(By.CSS_SELECTOR, "#content")
                rich_text = content_container.find_element(By.CSS_SELECTOR, "bili-rich-text")
                main_comment = extract_content_from_rich_text(rich_text)

                if main_comment:
                    comments.append({
                        'main_content': main_comment,
                        'thread_index': thread_idx,
                        'thread_shadow': thread_shadow  # 仅用于点击按钮
                    })

            except Exception as e:
                print(f"处理第{thread_idx + 1}条评论失败: {str(e)[:50]}")
                continue

        print(f"成功提取 {len(comments)} 条有效一级评论")
        return comments
    except Exception as e:
        print(f"评论提取主错误: {str(e)}")
        return []


def write_to_csv(video_id, comment_num, main_content, replies):
    """简化CSV输出：只保留评论内容和回复"""
    filename = f'{video_id}_comments.csv'
    file_exists = os.path.isfile(filename)
    max_retries = 30
    retries = 0

    while retries < max_retries:
        try:
            with open(filename, mode='a', encoding='utf-8', newline='') as csvfile:
                fieldnames = ['评论编号', '主评论内容', '回复内容']
                writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

                if not file_exists:
                    writer.writeheader()

                # 处理回复：多个回复用换行分隔
                replies_str = '\n'.join(
                    [f'{idx + 1}. {reply}' for idx, reply in enumerate(replies)]) if replies else '无'

                writer.writerow({
                    '评论编号': comment_num,
                    '主评论内容': main_content,
                    '回复内容': replies_str
                })
            break
        except PermissionError as e:
            retries += 1
            print(f"CSV写入权限错误: {e}，{retries}/30重试...")
            time.sleep(5)
    else:
        print("CSV写入失败，退出程序")
        sys.exit(1)


def scroll_to_comment_area(scroll_count):
    """优化滚动：根据用户输入的次数滚动，标注滚动一次约20条评论"""
    global mini_flag
    SCROLL_PAUSE_TIME = 1.5  # 滚动间隔时间
    print(f"\n=== 开始滚动加载评论区 ===")
    print(f"滚动次数：{scroll_count}次（每次约加载20条评论）")

    try:
        # 先滚动到页面底部
        driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        time.sleep(SCROLL_PAUSE_TIME)

        # 关闭迷你播放器
        if mini_flag:
            try:
                close_btn = driver.find_element(By.XPATH, '//div[@title="点击关闭迷你播放器"]')
                driver.execute_script("arguments[0].click();", close_btn)
                mini_flag = False
                print("已关闭迷你播放器")
            except Exception:
                pass

        # 滚动到评论区中心
        comment_app = driver.find_element(By.CSS_SELECTOR, "#commentapp")
        driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", comment_app)
        time.sleep(SCROLL_PAUSE_TIME * 1.2)  # 评论区加载等待

        # 按用户输入的次数滚动加载
        last_height = driver.execute_script("return document.documentElement.scrollHeight")
        for i in range(scroll_count):
            driver.execute_script("window.scrollTo(0, document.documentElement.scrollHeight);")
            time.sleep(SCROLL_PAUSE_TIME)

            new_height = driver.execute_script("return document.documentElement.scrollHeight")
            if new_height == last_height:
                driver.execute_script("window.scrollTo(0, document.documentElement.scrollHeight + 300);")
                time.sleep(SCROLL_PAUSE_TIME)
                new_height = driver.execute_script("return document.documentElement.scrollHeight")
                if new_height == last_height:
                    print(f"滚动第{i + 1}次后已无新内容，提前结束滚动")
                    break

            last_height = new_height
            print(f'滚动加载第{i + 1}/{scroll_count}次')

        print("评论区滚动加载完成")
    except Exception as e:
        print(f"滚动到评论区失败: {e}")


def restart_browser():
    """重启浏览器"""
    global driver
    if driver:
        driver.quit()
    if os.path.exists(temp_dir):
        shutil.rmtree(temp_dir)
    main()


def main():
    global temp_dir, mini_flag, driver
    mini_flag = True

    # 程序标题
    print("=" * 60)
    print("🎉 B站评论+回复爬取工具（最终版）")
    print("功能：直接输入Cookie+视频地址，爬取一级评论及回复")
    print("特性：可自定义评论区滚动次数，每次滚动约加载20条评论")
    print("输出：以视频ID命名的CSV文件")
    print("=" * 60)

    # 创建临时目录
    current_folder = os.path.dirname(os.path.abspath(__file__))
    temp_dir = tempfile.mkdtemp(dir=current_folder)
    print(f"临时缓存目录: {temp_dir}")

    # 浏览器设置（优化加载速度）
    chrome_options = Options()
    chrome_options.add_argument(f'--user-data-dir={temp_dir}')
    chrome_options.add_argument('--disable-plugins-discovery')
    chrome_options.add_argument('--mute-audio')
    chrome_options.add_experimental_option("prefs", {
        "profile.managed_default_content_settings.images": 1,
        "profile.managed_default_content_settings.javascript": 1,
        "profile.managed_default_content_settings.popups": 1,
        "profile.page_load_strategy": "eager"  # 提前加载DOM，不等待所有资源
    })
    chrome_options.add_argument("--incognito")
    chrome_options.add_argument("--disable-gpu")
    chrome_options.add_argument('--no-sandbox')
    chrome_options.add_argument('--disable-dev-shm-usage')
    chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
    chrome_options.add_experimental_option('useAutomationExtension', False)
    chrome_options.add_argument("--start-maximized")
    chrome_options.add_argument('--disable-blink-features=AutomationControlled')

    # 初始化浏览器
    driver = webdriver.Chrome(
        service=Service(executable_path=ChromeDriverManager().install()),
        options=chrome_options
    )
    driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
        "source": """
        Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
        Object.defineProperty(navigator, 'languages', {get: () => ['zh-CN', 'zh', 'en']});
        Object.defineProperty(navigator, 'platform', {get: () => 'Win32'});
        """
    })
    driver.implicitly_wait(8)  # 缩短隐式等待时间
    driver.set_page_load_timeout(60)  # 缩短页面加载超时

    # 1. 直接输入Cookie（移除保存选项）
    cookie_str = get_user_cookie_input()
    login_success = load_cookies_from_input(driver, cookie_str)
    if login_success:
        login_success = verify_login_status(driver)

    if not login_success:
        print("\n❌ 登录失败，退出程序")
        driver.quit()
        shutil.rmtree(temp_dir)
        sys.exit(1)

    # 2. 直接输入视频地址
    video_urls = get_video_urls_input()
    total_videos = len(video_urls)
    print(f"\n准备爬取{total_videos}个视频，顺序如下：")
    for idx, url in enumerate(video_urls, 1):
        print(f"  {idx}. {url}")

    # 3. 新增：输入滚动次数
    scroll_count = get_scroll_count_input()

    # 4. 默认从头爬取
    progress = {"video_count": 0, "first_comment_index": 0}
    print(f"\n默认从头开始爬取，共{total_videos}个视频")

    # 开始爬取每个视频
    for url in video_urls:
        try:
            video_idx = progress["video_count"] + 1
            print(f'\n{"=" * 60}')
            print(f'开始爬取第{video_idx}/{total_videos}个视频')
            print(f'视频链接：{url}')
            print(f'{"=" * 60}')

            # 提取video_id（支持b23.tv短链接）
            video_id = ""
            # 处理bilibili.com长链接
            long_match = re.search(r'https?://www\.bilibili\.com/video/([^/?]+)', url)
            if long_match:
                video_id = long_match.group(1)
            else:
                # 处理b23.tv短链接（先访问获取真实ID）
                print("检测到b23.tv短链接，正在解析真实地址...")
                driver.get(url)
                time.sleep(2)
                real_url = driver.current_url
                long_match = re.search(r'https?://www\.bilibili\.com/video/([^/?]+)', real_url)
                if long_match:
                    video_id = long_match.group(1)
                    print(f"解析成功，真实视频ID：{video_id}")
                else:
                    error_msg = f'视频链接{url}解析失败，无法获取video_id'
                    print(error_msg)
                    write_error_log(error_msg)
                    progress["video_count"] += 1
                    save_progress(progress)
                    continue

            if not video_id:
                error_msg = f'视频链接{url}无法提取video_id'
                print(error_msg)
                write_error_log(error_msg)
                progress["video_count"] += 1
                save_progress(progress)
                continue

            print(f'视频ID：{video_id}')

            # 打开视频页面（如果是短链接，已经打开过了）
            if not re.match(r'https?://b23\.tv/', url):
                driver.get(url)
                time.sleep(3)  # 缩短页面加载等待

            # 传入用户设置的滚动次数
            scroll_to_comment_area(scroll_count)

            # 提取一级评论
            comments = extract_comments()
            if not comments:
                error_msg = f'视频[{video_id}]未找到任何有效评论'
                print(error_msg)
                write_error_log(error_msg)
                progress["video_count"] += 1
                progress["first_comment_index"] = 0
                save_progress(progress)
                continue

            total_comments = len(comments)
            print(f'\n共找到 {total_comments} 条有效一级评论')

            # 处理每条评论
            for comment_idx, comment in enumerate(comments):
                if comment_idx < progress["first_comment_index"]:
                    print(f"跳过已处理的第{comment_idx + 1}条评论")
                    continue

                print(f'\n{"-" * 40}')
                print(f'处理第{comment_idx + 1}/{total_comments}条评论')
                print(f'主评论：{comment["main_content"]}')

                # 点击按钮 + 提取回复（缩短等待）
                replies = []
                click_success = click_view_more_button(comment["thread_shadow"])
                if click_success:
                    print("等待回复加载...")
                    time.sleep(2.5)  # 核心优化！减少回复加载等待
                    # 提取回复（完全重新定位）
                    replies = extract_replies(comment["thread_index"])
                else:
                    print("未找到可点击的回复按钮，跳过回复提取")

                # 写入CSV
                write_to_csv(video_id, comment_idx + 1, comment["main_content"], replies)

                # 更新进度
                progress["first_comment_index"] = comment_idx + 1
                save_progress(progress)
                print(f'第{comment_idx + 1}条评论处理完成')

            # 视频爬取完成
            print(f'\n{"=" * 60}')
            print(f'第{video_idx}/{total_videos}个视频[{video_id}]爬取完成！')
            print(f'输出文件：{video_id}_comments.csv')
            print(f'{"=" * 60}')

            progress["video_count"] += 1
            progress["first_comment_index"] = 0
            save_progress(progress)

        except WebDriverException as e:
            print(f"\n⚠️  浏览器错误或网络问题: {str(e)}")
            write_error_log(f'视频{url}浏览器错误: {str(e)}')
            restart_browser()
        except Exception as e:
            print(f"\n⚠️  处理视频{url}时发生错误: {str(e)}")
            write_error_log(f'视频{url}处理失败: {str(e)}')
            restart_browser()

    # 所有视频爬取完成
    print(f'\n{"=" * 60}')
    print("🎉 所有视频爬取完成！")
    print(f"📁 评论文件已保存（以视频ID命名）")
    print(f"❌ 错误日志：video_errorlist.txt")
    print(f'{"=" * 60}')

    # 清理资源
    driver.quit()
    if os.path.exists(temp_dir):
        shutil.rmtree(temp_dir)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n程序被用户手动中断")
        if driver:
            driver.quit()
        if os.path.exists(temp_dir):
            shutil.rmtree(temp_dir)
        sys.exit(0)
    except Exception as e:
        print(f"\n程序异常退出: {str(e)}")
        if driver:
            driver.quit()
        if os.path.exists(temp_dir):
            shutil.rmtree(temp_dir)
        sys.exit(1)