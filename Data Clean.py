import pandas as pd
import re
from pathlib import Path
from difflib import SequenceMatcher


def clean_content(content):
    """
    清洗规则：
    1. 去除重复连续内容（如"自由交易自由交易" -> "自由交易"）
    2. 去除表情符号和特殊标记（如[滑稽]、[手机]等）
    3. 去除纯符号内容（保留至少包含1个中文字符或英文单词）
    4. 去除无意义重复数字/字符（如"准星准星准星" -> "准星"）
    5. 去除首尾空白
    6. 去除只由数字、标点和字母组成的无意义评论
    7. 删除2个汉字或字符及以下的短内容
    8. 删除只有英文、符号、数字或它们排列组合的无意义内容
    """
    if not isinstance(content, str):
        return None
    
    # 1. 去除首尾空白
    cleaned = content.strip()
    
    # 2. 删除2个及以下字符的短内容
    if len(cleaned) <= 2:
        return None
    
    # 3. 去除重复连续内容（如"好好好"→"好"）
    cleaned = re.sub(r'(.+?)\1+', r'\1', cleaned)
    
    # 4. 去除表情符号和特殊标记（如[笑哭]、[图片]）
    cleaned = re.sub(r'\[.*?\]', '', cleaned)
    
    # 5. 再次去除首尾空白（处理完标记后可能产生新空白）
    cleaned = cleaned.strip()
    if not cleaned:  # 处理后为空则返回None
        return None
    
    # 6. 去除纯符号/数字/字母组合（无中文且无3个以上字母的英文单词）
    # 检查是否只包含符号、数字、字母
    if re.fullmatch(r'[\W\d_a-zA-Z]+', cleaned):
        # 若不包含3个及以上字母的英文单词，则视为无意义
        if not re.search(r'[a-zA-Z]{3,}', cleaned):
            return None
    
    # 7. 去除无意义重复字符（针对中文/英文单词）
    cleaned = re.sub(r'([\u4e00-\u9fa5a-zA-Z]+?)\1+', r'\1', cleaned)
    
    # 8. 确保至少包含1个中文或有效英文单词
    if not re.search(r'[\u4e00-\u9fa5]', cleaned) and not re.search(r'[a-zA-Z]{3,}', cleaned):
        return None
    
    return cleaned if cleaned else None


def similarity(a, b):
    """计算两个字符串的相似度（0-1之间）"""
    return SequenceMatcher(None, a, b).ratio()


def is_contained_or_similar(a, b, threshold=0.7):
    """判断两个字符串是否包含对方或相似度超过阈值"""
    if not a or not b:
        return False
    
    # 完全一致或一方包含另一方
    if a == b or a in b or b in a:
        return True
    
    # 长度差异过大则不相似
    len_a, len_b = len(a), len(b)
    if len_a == 0 or len_b == 0:
        return False
    len_diff = abs(len_a - len_b) / max(len_a, len_b)
    if len_diff > 0.3:
        return False
    
    # 相似度超过阈值
    return similarity(a, b) > threshold


def remove_similar_comments(group, threshold=0.7):
    """按用户分组去除高相似度评论，保留较长/较早的评论"""
    if len(group) <= 1:
        return group
    
    # 按内容长度降序排序（优先保留较长内容）
    group = group.sort_values(by='content_length', ascending=False)
    content_list = group['cleaned_comment'].tolist()
    unique_indices = []
    
    for i, content in enumerate(content_list):
        # 检查当前内容是否与已保留内容相似
        is_unique = True
        for idx in unique_indices:
            if is_contained_or_similar(content, content_list[idx], threshold):
                is_unique = False
                break
        if is_unique:
            unique_indices.append(i)
    
    # 保留唯一内容对应的行
    return group.iloc[unique_indices]


def get_output_path(input_path):
    """生成输出路径，避免重复添加_cleaned后缀"""
    path = Path(input_path)
    stem = path.stem
    # 移除已有的_cleaned后缀
    while stem.endswith('_cleaned'):
        stem = stem[:-8]
    return path.parent / f"{stem}_cleaned{path.suffix}"


def main(file_path):
    try:
        # 验证文件
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"文件不存在：{file_path}")
        if path.suffix.lower() not in ('.xlsx', '.xls'):
            raise ValueError("仅支持Excel文件（.xlsx/.xls）")
        
        # 读取数据
        df = pd.read_excel(file_path)
        
        # 检查必要列是否存在
        required_cols = ['comment', 'user']  # 必须包含comment列和user列
        missing_cols = [col for col in required_cols if col not in df.columns]
        if missing_cols:
            raise ValueError(f"缺少必要列：{missing_cols}，请确保表格包含这些列")
        
        # 清洗comment列
        df['cleaned_comment'] = df['comment'].astype(str).apply(clean_content)
        
        # 删除无意义内容（清洗后为空的行）
        df = df.dropna(subset=['cleaned_comment']).copy()
        
        # 计算内容长度（用于去重排序）
        df['content_length'] = df['cleaned_comment'].str.len()
        
        # 按用户分组去除高相似度评论
        df = df.groupby('user', group_keys=False).apply(remove_similar_comments)
        
        # 去除完全重复的（同一用户+同一清洗后内容）
        df = df.drop_duplicates(subset=['user', 'cleaned_comment'])
        
        # 用清洗后的内容替换原comment列，删除临时列
        df['comment'] = df['cleaned_comment']
        df = df.drop(columns=['cleaned_comment', 'content_length'])
        
        # 保存结果
        output_path = get_output_path(file_path)
        df.to_excel(output_path, index=False)
        print(f"清洗完成！结果已保存至：{output_path}")
        
    except Exception as e:
        print(f"错误：{str(e)}")
        print("请检查：1. 文件路径正确；2. 是Excel格式；3. 包含'comment'和'user'列")


if __name__ == "__main__":
    file_path = input("请输入Excel文件路径（含文件名）：").strip('"')
    main(file_path)