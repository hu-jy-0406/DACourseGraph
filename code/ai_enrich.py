"""利用 AI 对课程章节进行智能知识点关联分析（OpenAI 兼容接口）。

对每个章节，AI 判断它与所有其他课程知识点的前序/后序关联关系，
并给出相关度评分，最终保留 top-N 结果。
"""

import asyncio
import json
import os
import re
import time

from openai import AsyncOpenAI, OpenAI, RateLimitError


# ==================== 配置 ====================
MODEL = "xiaomi/mimo-v2-flash"
API_BASE = "http://model.mify.ai.srv/v1"
API_KEY_ENV = "MIFY_API_KEY"     # 环境变量名
MAX_CONCURRENCY = 5              # 并发请求数
TOP_N = 5                        # 前序/后序各保留 top-N
MIN_RELEVANCE = 6                # 最低相关度阈值
MAX_RETRIES = 3                  # API 调用重试次数
CACHE_FILE = "output/ai_cache.json"

SYSTEM_PROMPT = """你是一个大学课程知识图谱分析助手。你的任务是分析一个课程章节与其他课程知识点之间的关联关系。

规则：
1. "前序知识点"指学习本章节之前应该掌握的、来自其他课程的知识点
2. "后序知识点"指学完本章节后可以进一步深入学习的、来自其他课程的知识点
3. 相关度评分 1-10，只返回 >= 6 的
4. 前序和后序各最多返回 5 个，按相关度从高到低
5. reason 用一句中文简要说明关联原因
6. 只返回 JSON，不要有其他文字"""


def _build_other_courses_text(courses: list[dict], exclude_name: str) -> str:
    """构建其他课程的知识点摘要文本。"""
    lines = []
    for c in courses:
        if c['name'] == exclude_name:
            continue
        kps_by_chapter = []
        for ch in c.get('chapters', []):
            kps = ch.get('knowledge_points', [])
            if kps:
                kps_by_chapter.append(f"  {ch.get('chapter', '?')}: {', '.join(kps)}")
        if kps_by_chapter:
            lines.append(f"【{c['name']}】")
            lines.extend(kps_by_chapter)
    return '\n'.join(lines)


def _build_chapter_prompt(course_name: str, chapter: dict,
                          other_courses_text: str) -> str:
    """为单个章节构建用户消息。"""
    tus = '、'.join(chapter.get('teaching_units', [])) or '无'
    kps = '、'.join(chapter.get('knowledge_points', [])) or '无'

    return f"""当前课程章节信息：
- 课程名：{course_name}
- 章节名：{chapter.get('chapter', '?')}
- 教学单元：{tus}
- 知识点：{kps}

以下是其他课程及其知识点列表：
{other_courses_text}

请分析该章节与其他课程知识点的关联关系，找出前序知识点和后序知识点。

严格按以下 JSON 格式返回（不要包含 markdown 代码块标记）：
{{"prerequisites": [{{"course": "课程名", "knowledge_point": "知识点", "relevance": 8, "reason": "原因"}}], "subsequent": [{{"course": "课程名", "knowledge_point": "知识点", "relevance": 7, "reason": "原因"}}]}}"""


def _parse_ai_response(text: str) -> dict | None:
    """从 AI 响应中解析 JSON。"""
    # 尝试直接解析
    text = text.strip()
    # 去除可能的 markdown 代码块
    text = re.sub(r'^```(?:json)?\s*', '', text)
    text = re.sub(r'\s*```$', '', text)

    try:
        result = json.loads(text)
        if 'prerequisites' in result and 'subsequent' in result:
            return result
    except json.JSONDecodeError:
        pass

    # 尝试提取 JSON 对象
    match = re.search(r'\{[\s\S]*\}', text)
    if match:
        try:
            result = json.loads(match.group())
            if 'prerequisites' in result and 'subsequent' in result:
                return result
        except json.JSONDecodeError:
            pass

    return None


def _enrich_with_chapter_info(items: list[dict], courses: list[dict]) -> list[dict]:
    """为 AI 返回的知识点补充章节信息。"""
    # 构建 course_name -> {kp -> chapter_name} 的索引
    kp_to_chapter = {}
    for c in courses:
        for ch in c.get('chapters', []):
            for kp in ch.get('knowledge_points', []):
                kp_to_chapter.setdefault(c['name'], {})[kp] = ch.get('chapter', '')

    for item in items:
        course = item.get('course', '')
        kp = item.get('knowledge_point', '')
        item['chapter'] = kp_to_chapter.get(course, {}).get(kp, '')

    return items


def _load_cache(cache_path: str) -> dict:
    """加载缓存。"""
    if os.path.exists(cache_path):
        with open(cache_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}


def _save_cache(cache: dict, cache_path: str):
    """保存缓存。"""
    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    with open(cache_path, 'w', encoding='utf-8') as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)


async def _process_one_chapter(
    client: AsyncOpenAI,
    semaphore: asyncio.Semaphore,
    course_name: str,
    chapter: dict,
    other_courses_text: str,
    courses: list[dict],
    cache: dict,
    cache_path: str,
    progress: dict,
) -> dict | None:
    """处理单个章节的 AI 关联分析。"""
    ch_name = chapter.get('chapter', '?')
    cache_key = f"{course_name}::{ch_name}"

    # 检查缓存
    if cache_key in cache:
        progress['done'] += 1
        print(f"  [{progress['done']}/{progress['total']}] {course_name} - {ch_name} (缓存)")
        return cache[cache_key]

    user_msg = _build_chapter_prompt(course_name, chapter, other_courses_text)

    async with semaphore:
        for attempt in range(MAX_RETRIES):
            try:
                response = await client.chat.completions.create(
                    model=MODEL,
                    max_tokens=2048,
                    messages=[
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": user_msg},
                    ],
                    stream=False,
                )
                text = response.choices[0].message.content
                result = _parse_ai_response(text)

                if result is None:
                    print(f"  [WARN] {course_name} - {ch_name}: AI 返回格式异常，跳过")
                    progress['done'] += 1
                    return None

                # 过滤和排序
                for key in ('prerequisites', 'subsequent'):
                    items = result.get(key, [])
                    items = [i for i in items if i.get('relevance', 0) >= MIN_RELEVANCE]
                    items.sort(key=lambda x: x.get('relevance', 0), reverse=True)
                    items = items[:TOP_N]
                    result[key] = _enrich_with_chapter_info(items, courses)

                # 写入缓存
                cache[cache_key] = result
                _save_cache(cache, cache_path)

                progress['done'] += 1
                print(f"  [{progress['done']}/{progress['total']}] {course_name} - {ch_name} "
                      f"(前序{len(result['prerequisites'])}个, 后序{len(result['subsequent'])}个)")
                return result

            except RateLimitError:
                wait = 2 ** (attempt + 1)
                print(f"  [RATE LIMIT] 等待 {wait}s 后重试...")
                await asyncio.sleep(wait)
            except Exception as e:
                if attempt < MAX_RETRIES - 1:
                    wait = 2 ** attempt
                    print(f"  [ERROR] {course_name} - {ch_name}: {e}, {wait}s 后重试...")
                    await asyncio.sleep(wait)
                else:
                    print(f"  [ERROR] {course_name} - {ch_name}: 失败 {MAX_RETRIES} 次，跳过")
                    progress['done'] += 1
                    return None

    progress['done'] += 1
    return None


async def ai_enrich_async(courses: list[dict], cache_path: str) -> list[dict]:
    """异步执行 AI 增强。"""
    api_key = os.environ.get(API_KEY_ENV, "")
    client = AsyncOpenAI(api_key=api_key, base_url=API_BASE)
    semaphore = asyncio.Semaphore(MAX_CONCURRENCY)
    cache = _load_cache(cache_path)

    total_chapters = sum(len(c.get('chapters', [])) for c in courses)
    progress = {'done': 0, 'total': total_chapters}
    print(f"  共 {len(courses)} 门课程，{total_chapters} 个章节待处理")
    print(f"  模型: {MODEL}，并发: {MAX_CONCURRENCY}，Top-N: {TOP_N}")

    # 预构建每门课程的 other_courses_text
    other_texts = {}
    for c in courses:
        other_texts[c['name']] = _build_other_courses_text(courses, c['name'])

    # 收集所有任务
    tasks = []
    task_map = {}  # task -> (course_idx, chapter_idx)

    for ci, course in enumerate(courses):
        for chi, chapter in enumerate(course.get('chapters', [])):
            task = _process_one_chapter(
                client, semaphore,
                course['name'], chapter,
                other_texts[course['name']],
                courses, cache, cache_path, progress,
            )
            tasks.append(task)
            task_map[len(tasks) - 1] = (ci, chi)

    # 执行所有任务
    results = await asyncio.gather(*tasks)

    # 将结果写回 courses
    for idx, result in enumerate(results):
        ci, chi = task_map[idx]
        if result is not None:
            courses[ci]['chapters'][chi]['ai_related_knowledge'] = result

    return courses


def ai_enrich_and_save(input_json: str, output_json: str, cache_path: str | None = None):
    """加载、AI 增强、保存。"""
    if cache_path is None:
        cache_path = os.path.join(os.path.dirname(input_json), 'ai_cache.json')

    with open(input_json, 'r', encoding='utf-8') as f:
        courses = json.load(f)

    start = time.time()
    courses = asyncio.run(ai_enrich_async(courses, cache_path))
    elapsed = time.time() - start

    with open(output_json, 'w', encoding='utf-8') as f:
        json.dump(courses, f, ensure_ascii=False, indent=2)

    # 统计
    total_pre = 0
    total_sub = 0
    for c in courses:
        for ch in c.get('chapters', []):
            ai = ch.get('ai_related_knowledge', {})
            total_pre += len(ai.get('prerequisites', []))
            total_sub += len(ai.get('subsequent', []))

    print(f"\n  AI 增强完成，耗时 {elapsed:.1f}s")
    print(f"  共发现 {total_pre} 条前序关联，{total_sub} 条后序关联")
    print(f"  输出到 {output_json}")


if __name__ == '__main__':
    base = os.path.dirname(os.path.abspath(__file__))
    ai_enrich_and_save(
        os.path.join(base, 'output', 'courses.json'),
        os.path.join(base, 'output', 'courses.json'),
    )
