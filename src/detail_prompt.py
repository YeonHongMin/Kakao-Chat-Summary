"""
detail_prompt.py - 상세 분석 요약 프롬프트 및 HTML 템플릿

기존 요약(full_config.py PROMPT_TEMPLATE)과 독립적으로 동작하는
심층 분석 요약 모듈입니다. LLM에게 HTML 태그로 직접 출력하도록 요청하고,
다크 테마 CSS 템플릿으로 래핑하여 저장합니다.
"""

import re
import time
import json
import uuid
import logging
import threading
from datetime import datetime
from typing import Dict, Any, Optional
from urllib.parse import unquote, urlparse

import hanja
import requests

logger = logging.getLogger("KakaoSummarizer")

# ChatGPT Rate Limit (LLMClient와 공유하지 않으므로 별도 관리)
_last_chatgpt_request_time: float = 0
_CHATGPT_RATE_LIMIT_DELAY = 21


# ==================== 프롬프트 템플릿 ====================

DETAIL_PROMPT_TEMPLATE = """다음은 카카오톡 오픈채팅방 '{room_name}'의 {date_str} 대화 내용입니다.
이 대화를 심층 분석하여, 아래 구조의 **HTML 태그**로 작성해주세요.

**출력 규칙:**
- 마크다운이 아닌 순수 HTML 태그만 사용하세요.
- 출력은 반드시 <h1> 태그로 시작하세요.
- 사고 과정, 분석 계획, 추론 내용은 절대 출력하지 마세요.
- <h1> 앞에 어떤 텍스트도 넣지 마세요.

## 필수 출력 구조

<h1>🧠 핵심 주제를 반영한 제목 ({date_str})</h1>
<blockquote><p><strong>데이터:</strong> {room_name} 카카오톡 채팅 분석 | <strong>주요 키워드 TOP 20:</strong> 키워드1(빈도), 키워드2(빈도), ..., 키워드20(빈도) (대화에서 실제 등장한 키워드가 20개 미만이면 있는 만큼만 표기)</p></blockquote>
<p>전체 대화의 핵심 흐름을 2~3문장으로 요약하는 개요 문단</p>

--- 아래를 토픽 수만큼 반복 (대화에서 논의된 모든 주제를 빠짐없이 토픽으로 만드세요. 대화량이 적어도 20개 이상, 많으면 30~40개 이상도 가능합니다. 짧은 언급이라도 독립 토픽으로 분리하세요. 토픽 수를 줄이지 마세요.) ---
**쪼개기만 금지:** 하나의 연속 토론을 개념/통계/증상/완화처럼 여러 <h2>로 나누지 마세요. 그런 내용만 그 토픽의 <li> 근거로 적으세요. 다른 도구·URL·사업·별개 대화는 각각 별도 토픽으로 남기세요.

<h2>N. 토픽 제목</h2>
<p>토픽 설명 3~5문장. 실제 발언자 @닉네임을 인용하여 근거를 제시하세요.</p>
<ul>
<li><strong>근거 제목</strong> — 구체적 설명 (@발언자) <a href="[여기에 논의된 실제 원본 URL 삽입]">🔗</a></li>
<li><strong>근거 제목</strong> — 구체적 설명 (@발언자) <a href="[여기에 논의된 실제 원본 URL 삽입]">🔗</a></li>
</ul>
<blockquote>
<p><strong>시사점:</strong> 이 토픽에서 얻을 수 있는 인사이트 1~2문장</p>
<p class="tags">#해시태그1 #해시태그2 #해시태그3</p>
</blockquote>

--- 토픽 반복 끝 ---

<h2>📊 오늘의 감정/온도 분석</h2>
<ul>
<li>🔴 <strong>과열 신호:</strong> 토픽명 (시간대) — 과열 이유</li>
<li>🟢 <strong>실질적 성장:</strong> 토픽명 (시간대) — 성장 근거</li>
<li>🟡 <strong>주의 필요:</strong> 토픽명 (시간대) — 주의 사유</li>
<li>🔵 <strong>패러다임 전환:</strong> 토픽명 (시간대) — 전환 내용</li>
</ul>

<h2>🎯 핵심 시사점</h2>
<ol>
<li><strong>시사점 제목:</strong> 상세 설명</li>
<li><strong>시사점 제목:</strong> 상세 설명</li>
<li><strong>시사점 제목:</strong> 상세 설명</li>
</ol>

<h2>🔗 공유된 URL 모음</h2>
<!-- 아래 url-card 구조를 URL 개수만큼 반복 -->
<div class="url-card">
<p><a href="[이곳에 실제 원본 URL 삽입]">[이곳에 실제 원본 URL 삽입]</a></p>
<h3>제목 또는 사이트/리포지토리명 (@공유자)</h3>
<ul class="url-details">
<li><strong>내용</strong> · 어떤 내용인지 구체적으로 요약</li>
<li><strong>시사점</strong> · 대화에서 이 링크가 논의된 맥락, 의미, 참여자들의 반응</li>
<li><strong>활용</strong> · 이 링크를 어떻게 참고하거나 활용하면 좋을지 방안</li>
</ul>
</div>
<!-- 반복 끝 -->

## 작성 규칙
- HTML 태그만 사용 (<h1>, <h2>, <p>, <ul>, <ol>, <li>, <blockquote>, <strong>, <a> 등)
- **URL 처리 (최우선 규칙 — 반드시 준수)**:
  - 대화 텍스트에서 http:// 또는 https://로 시작하는 **모든 URL을 하나도 빠짐없이 100% 추출** (누락 시 시스템 에러 발생)
  - YouTube(youtube.com, youtu.be), GitHub, X(twitter/x.com), 블로그, 뉴스, npm, PyPI 등 **모든 도메인** 포함
  - 짧은 URL(youtu.be/...), 리다이렉트 URL, 쿼리 파라미터가 긴 URL도 원본 그대로 포함
  - 단순 도메인 URL(예: https://www.minimax.io/)도 반드시 포함
  - 각 토픽의 근거 항목에 관련 URL이 있으면 <a href="URL">🔗</a>로 포함
  - 깃허브 레포, 서비스, 웹사이트, 기사, 영상이 논의된 토픽의 근거(<li>) 끝에는 반드시 <a href="실제URL">🔗</a>를 넣으세요. URL 모음에만 넣고 본문에서 빼는 것은 금지입니다
  - "🔗 공유된 URL 모음" 섹션에 대화의 **모든 URL을 빠짐없이** 모아 정리 — 대화 텍스트를 처음부터 끝까지 스캔하여 URL을 하나씩 확인하세요
  - 각 URL은 <div class="url-card"> 구조를 사용하여 '내용', '시사점', '활용' 방안을 구체적으로 작성하고 공유자(@닉네임) 표기
  - **절대 주의사항:** `[이곳에 실제 원본 URL 삽입]` 처럼 제가 적어둔 플레이스홀더를 그대로 복사+붙여넣기 출력하지 마세요! 반드시 대화에서 찾은 **실제 주소(예: https://...)** 로 대체해야 합니다.
  - 토픽과 관련 없는 URL이라도 "🔗 공유된 URL 모음"에는 반드시 포함
  - URL이 없는 대화라면 이 섹션을 생략
- 발언자를 @닉네임 형태로 인용
- 각 근거는 실제 대화 내용 기반
- 키워드 빈도는 실제 대화에서 해당 키워드가 언급된 횟수를 세어 표기
- **"한글 설명"과 "영어 용어"로만 답변**: "중국어", "일본어", "아랍어" 등 다른 언어는 절대 사용하지 마세요. 모든 내용은 한글과 영어로만 작성

---
{text}
---

[최종 검토 규칙] - 매우 중요
절대로 한자(예: 推荐, 们, 中, 无)나 일본어(예: の間, が)를 출력하지 마세요. 모든 단어는 반드시 한글(한국어)로 번역해서 출력하세요. 
예: "도구 推荐" -> "도구 추천", "내용中" -> "내용 중", "の間에서" -> "사이에서".
출력 결과에 한자나 일본어가 단 하나라도 있으면 시스템 에러가 발생합니다! 오직 한글과 영어만 사용하세요.

아래에 <h1>부터 바로 시작하세요. 사고 과정이나 설명 없이 HTML만 출력:"""


# ==================== HTML 템플릿 (다크 테마, 파일 저장용) ====================

DETAIL_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>🧠 {room_name} AI 상세 분석 {date_str}</title>
  <style>
    *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans KR",
                   "Apple SD Gothic Neo", sans-serif;
      background: #0d1117;
      color: #c9d1d9;
      line-height: 1.75;
      padding: 2.5rem 1rem 4rem;
    }}
    .container {{ max-width: 820px; margin: 0 auto; }}
    h1 {{
      font-size: 1.65rem; font-weight: 700; color: #f0f6fc;
      border-bottom: 2px solid #1f6feb;
      padding-bottom: 0.6rem; margin-bottom: 0.4rem;
    }}
    .meta {{ font-size: 0.8rem; color: #484f58; margin-bottom: 2rem; }}
    h2 {{
      font-size: 1.1rem; font-weight: 600; color: #79c0ff;
      background: rgba(31, 111, 235, 0.08);
      border-left: 3px solid #1f6feb;
      padding: 0.55rem 0.9rem;
      margin-top: 2.5rem; margin-bottom: 0.8rem;
      border-radius: 0 6px 6px 0;
    }}
    h3 {{
      font-size: 0.95rem; font-weight: 600; color: #d2a8ff;
      margin-top: 1.4rem; margin-bottom: 0.4rem;
    }}
    p {{ margin: 0.6rem 0; color: #c9d1d9; }}
    ul {{ margin: 0.5rem 0 0.5rem 1.3rem; }}
    ol {{ margin: 0.5rem 0 0.5rem 1.3rem; }}
    li {{ margin: 0.45rem 0; color: #c9d1d9; line-height: 1.65; }}
    li p {{ margin: 0; }}
    .url-card {{
      background: rgba(31, 111, 235, 0.05);
      border: 1px solid rgba(88, 166, 255, 0.2);
      border-radius: 6px;
      padding: 1.2rem;
      margin-bottom: 1rem;
    }}
    .url-card p {{ margin: 0 0 0.4rem 0; }}
    .url-card p a {{ font-size: 0.9rem; color: #79c0ff; word-break: break-all; border-bottom: none; }}
    .url-card p a:hover {{ border-bottom: 1px solid #79c0ff; }}
    .url-card h3 {{
      font-size: 1.05rem; color: #f0f6fc; margin: 0.2rem 0 0.8rem 0;
    }}
    .url-card .url-details {{ margin: 0; padding: 0; list-style-type: none; }}
    .url-card .url-details li {{
      margin-bottom: 0.3rem; line-height: 1.5; font-size: 0.95rem; color: #c9d1d9;
    }}
    .url-card .url-details li strong {{ color: #8b949e; font-weight: 600; margin-right: 0.2rem; }}
    blockquote {{
      border-left: 3px solid #6e40c9;
      padding: 0.45rem 0.9rem; margin: 0.8rem 0;
      background: rgba(110, 64, 201, 0.08);
      border-radius: 0 6px 6px 0;
      color: #d2a8ff; font-size: 0.93rem;
    }}
    blockquote p {{ color: #d2a8ff; }}
    .tags {{ font-size: 0.85rem; color: #8b949e; margin-top: 0.3rem; }}
    a {{
      color: #58a6ff; text-decoration: none;
      border-bottom: 1px solid rgba(88, 166, 255, 0.3);
    }}
    a:hover {{ border-color: #58a6ff; color: #79c0ff; }}
    code {{
      background: rgba(110, 64, 201, 0.18);
      padding: 0.1em 0.4em; border-radius: 4px;
      font-size: 0.88em; color: #d2a8ff;
    }}
    strong {{ color: #f0f6fc; }}
    em {{ color: #8b949e; font-style: normal; }}
    hr {{ border: none; border-top: 1px solid #21262d; margin: 2.5rem 0; }}
    .footer {{ font-size: 0.75rem; color: #484f58; text-align: center; margin-top: 3rem; }}
  </style>
</head>
<body>
  <div class="container">
    <p class="meta">{room_name} 카카오톡 채팅 분석 | {date_display} | {llm_provider} | {timestamp}</p>
    {content}
    <p class="footer">Generated by KakaoTalk Chat Summary — Detail Analysis</p>
  </div>
</body>
</html>"""


# ==================== 유틸리티 함수 ====================

def generate_detail_prompt(text: str, room_name: str, date_str: str) -> str:
    """상세 분석 프롬프트 생성."""
    return DETAIL_PROMPT_TEMPLATE.format(
        room_name=room_name,
        date_str=date_str,
        text=text
    )


def wrap_detail_html(content: str, room_name: str, date_str: str,
                     llm_provider: str = "Unknown") -> str:
    """LLM 출력을 다크 테마 HTML로 래핑."""
    return DETAIL_HTML_TEMPLATE.format(
        room_name=room_name,
        date_str=date_str,
        date_display=date_str,
        llm_provider=llm_provider,
        timestamp=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        content=content
    )


def strip_reasoning(content: str) -> str:
    """LLM 추론(thinking) 내용 제거."""
    # <think>...</think> 블록 제거
    content = re.sub(r'<think>.*?</think>', '', content, flags=re.DOTALL)
    # HTML 출력 시작점(<h1>) 이전의 추론 텍스트 제거
    match = re.search(r'<h1>', content)
    if match and match.start() > 50:
        content = content[match.start():]
    return content.strip()


def sanitize_heading_tags(html: str) -> str:
    """깨진 <h1~6> 닫힘 태그(</h>, </hp>, </h2p>, 레벨 불일치, 줄 끝 미닫힘 등)를 정규화한다.

    웹 브라우저는 HTML5 자동 복구로 넘어가지만 Qt QTextBrowser는 </h> 등을 무시해
    이후 본문 전체가 큰 제목 폰트로 깨지는 문제를 원천 방지한다.
    """
    if not html:
        return html

    # 1) 같은 줄에서 <hN ...>으로 열고 </h>, </hp>, </hMp>, </hM> 등 잘못 닫은 경우 → </hN>으로 교정
    fixed = re.sub(
        r'<h([1-6])(\b[^>]*)>(.*?)</h(?:[1-6]?p?|[1-6])?>',
        r'<h\1\2>\3</h\1>',
        html,
        flags=re.IGNORECASE,
    )

    # 2) 줄 단위로 <hN>이 열렸는데 같은 줄에 </hN>이 없는 경우 줄 끝에 </hN> 자동 보충
    out_lines = []
    for line in fixed.splitlines():
        m = re.search(r'<h([1-6])\b[^>]*>', line, flags=re.IGNORECASE)
        if m:
            lvl = m.group(1)
            if not re.search(rf'</h{lvl}\s*>', line, flags=re.IGNORECASE):
                # 끝에 잘못 붙은 </p> 등이 있으면 정리 후 </hN> 닫기
                cleaned = re.sub(r'</p>\s*$', '', line.rstrip(), flags=re.IGNORECASE)
                line = f"{cleaned}</h{lvl}>"
        out_lines.append(line)
    fixed = "\n".join(out_lines)

    # 3) 단독으로 남은 고아 </h>, </hp>, </hNp> 태그 제거 (정상 </h1~6>은 보존)
    fixed = re.sub(r'</h(?:p|[1-6]p)?>', '', fixed, flags=re.IGNORECASE)
    return fixed


def clean_foreign_chars(content: str) -> str:
    """한자 → 한글 독음 변환, 일본어(히라가나/가타카나) 제거 및 깨진 헤딩 태그 보정."""
    # 1) 한자(CJK) → 한글 독음 변환
    content = hanja.translate(content, 'substitution')
    # 2) 일본어 히라가나(\u3040-\u309f), 가타카나(\u30a0-\u30ff) 제거
    content = re.sub(r'[\u3040-\u309f\u30a0-\u30ff]+', '', content)
    # 3) 마크다운 헤더 폴백 처리 (LLM이 <h2> 대신 ## 을 썼을 경우)
    content = re.sub(r'(?m)^##\s+(.+?)$', r'<h2>\1</h2>', content)
    content = re.sub(r'(?m)^###\s+(.+?)$', r'<h3>\1</h3>', content)
    # 또한 볼드체(**텍스트**) 변환
    content = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', content)
    # 4) 깨진 헤딩 태그(</h>, </hp>, 미닫힘 <h1~6>) 정규화
    content = sanitize_heading_tags(content)
    return content


_GENERIC_URL_KEYWORDS = frozenset({
    "http", "https", "www", "com", "org", "net", "io", "co", "kr", "me", "so",
    "html", "php", "asp", "htm", "news", "blog", "docs", "doc", "wiki",
    "share", "status", "index", "home", "page", "view", "read", "article",
    "slides", "shorts", "watch", "playlist", "youtube", "youtu", "github",
    "twitter", "facebook", "instagram", "code", "app", "api", "repo",
    "hugging", "face", "openai", "google", "apple", "amazon", "microsoft",
    "페이지", "공식", "영상", "채널", "기사", "뉴스", "유튜브", "홈페이지",
    "레포", "공유", "트윗", "자회사", "다이어그램", "슬라이드", "공식페이지",
    "지식위키", "지식관리", "벤치마킹",
})


def _keyword_in_text(keyword: str, text: str) -> bool:
    """본문에서 URL 키워드 매칭. 일반 단어는 경계, 하이픈/경로형은 부분 일치."""
    if not keyword:
        return False
    if any(ch in keyword for ch in "-_/."):
        return keyword in text
    return re.search(rf"(?<![a-z0-9가-힣]){re.escape(keyword)}(?![a-z0-9가-힣])", text) is not None


def _clean_extracted_url(url: str) -> str:
    url = url.strip()
    return re.sub(r"[`'\"~*_.,;:!?)\]}>\\|]+$", "", url)


def _collect_known_urls(html_content: str, raw_text: str = "") -> list[tuple[str, str]]:
    """url-card와 원본 대화에서 (url, 제목) 목록을 수집."""
    seen: set[str] = set()
    result: list[tuple[str, str]] = []

    def add(url: str, title: str = "") -> None:
        cleaned = _clean_extracted_url(url)
        if len(cleaned) < 10 or not cleaned.startswith(("http://", "https://")):
            return
        if cleaned in seen:
            return
        seen.add(cleaned)
        result.append((cleaned, title))

    for card in re.finditer(r'<div\s+class="url-card">(.*?)</div>', html_content, re.DOTALL):
        card_html = card.group(1)
        href = re.search(r'<a\s+href="(https?://[^"]+)"', card_html)
        if not href:
            continue
        title = ""
        h3 = re.search(r"<h3>(.*?)</h3>", card_html, re.DOTALL)
        if h3:
            title = re.sub(r"<[^>]+>", "", h3.group(1))
            title = re.sub(r"\(@[^)]+\)", "", title).strip()
        add(href.group(1), title)

    if raw_text:
        for raw_url in re.findall(r'https?://[^\s<>"\')\]가-힣]+', raw_text):
            add(raw_url, "")

    return result


def _keywords_for_url(url: str, title: str = "") -> list[str]:
    """레포명·도메인·제목에서 본문 매칭용 키워드를 만든다."""
    keywords: set[str] = set()
    parsed = urlparse(url)
    path = unquote(parsed.path).strip("/")
    host = (parsed.netloc or "").split(":")[0].lower()
    if host.startswith("www."):
        host = host[4:]

    if "github.com" in host:
        parts = [p for p in path.split("/") if p]
        if len(parts) >= 2:
            owner, repo = parts[0], parts[1]
            if repo.endswith(".git"):
                repo = repo[:-4]
            repo_l = repo.lower()
            keywords.add(repo_l)
            keywords.add(repo_l.replace("-", ""))
            if "-" in repo_l:
                keywords.add(repo_l.replace("-", " "))
                for part in repo_l.split("-"):
                    if len(part) >= 5 and part not in _GENERIC_URL_KEYWORDS:
                        keywords.add(part)
            keywords.add(f"{owner}/{repo}".lower())
    else:
        if host:
            keywords.add(host)
            base = host.split(".")[0]
            if len(base) >= 4 and base not in _GENERIC_URL_KEYWORDS:
                keywords.add(base)
        if path:
            last = path.split("/")[-1].split("?")[0]
            last = re.sub(r"\.[a-zA-Z0-9]{1,5}$", "", last)
            last_l = last.lower()
            if len(last_l) >= 4 and not last.isdigit() and last_l not in _GENERIC_URL_KEYWORDS:
                keywords.add(last_l)
                if "-" in last_l:
                    keywords.add(last_l.replace("-", " "))

    if title:
        # 제목은 제품/레포명(영문·하이픈)만 사용. 한글 일반명사는 오탐이 많다.
        for word in re.findall(r"[A-Za-z0-9_\-.]{4,}", title):
            word_l = word.lower()
            if word_l in _GENERIC_URL_KEYWORDS:
                continue
            if len(word_l) >= 5 or "-" in word_l:
                keywords.add(word_l)

    return [k for k in keywords if len(k) >= 3 and k not in _GENERIC_URL_KEYWORDS]


def auto_link_topics_in_html(html_content: str, raw_text: str = "") -> str:
    """본문 토픽 <li>에 URL 모음/대화의 링크가 빠졌으면 🔗를 보정한다."""
    known_urls = _collect_known_urls(html_content, raw_text)
    if not known_urls:
        return html_content

    url_keywords: list[tuple[str, list[str]]] = []
    for url, title in known_urls:
        kws = _keywords_for_url(url, title)
        if kws:
            url_keywords.append((url, sorted(kws, key=len, reverse=True)))
    if not url_keywords:
        return html_content

    split = re.search(r"<h2>(?:📊|🎯|🔗)", html_content)
    if split:
        topic_part = html_content[: split.start()]
        bottom_part = html_content[split.start() :]
    else:
        topic_part = html_content
        bottom_part = ""

    def link_li(match: re.Match) -> str:
        inner = match.group(1)
        if "<a " in inner or "<a>" in inner:
            return match.group(0)
        li_lower = inner.lower()
        matched: list[str] = []
        for url, kws in url_keywords:
            if any(_keyword_in_text(kw, li_lower) for kw in kws):
                if url not in matched:
                    matched.append(url)
            if len(matched) >= 2:
                break
        if not matched:
            return match.group(0)
        tags = "".join(f' <a href="{url}">🔗</a>' for url in matched)
        return f"<li>{inner}{tags}</li>"

    return re.sub(r"<li>(.*?)</li>", link_li, topic_part, flags=re.DOTALL) + bottom_part


def validate_detail_response(content: str) -> Dict[str, Any]:
    """상세 분석 응답 검증."""
    if len(content) < 100:
        return {"valid": False, "reason": f"응답이 너무 짧습니다 ({len(content)}자)"}
    
    # <h2> 태그가 존재하는지 갯수 무관하게 체크 (데이터가 적은 날도 허용)
    if "<h2>" not in content:
        return {"valid": False, "reason": "토픽 섹션(h2)이 없습니다"}
        
    return {"valid": True, "reason": ""}


def _extract_error_message(data: Dict[str, Any]) -> str:
    """Normalize provider error payloads for stable logging."""
    error = data.get("error")
    if isinstance(error, dict):
        code = error.get("code")
        message = error.get("message") or error.get("detail") or str(error)
        return f"{code}: {message}" if code else message
    if isinstance(error, str):
        return error
    if isinstance(data.get("detail"), str):
        return data["detail"]
    if isinstance(data.get("message"), str) and "choices" not in data:
        return data["message"]
    return ""


def _truncate_input_text(text: str, provider_info, log_prefix: str) -> str:
    """프로바이더별 입력 상한에 맞게 대화 텍스트를 자릅니다."""
    if provider_info.max_input_bytes > 0:
        raw = text.encode("utf-8")
        if len(raw) > provider_info.max_input_bytes:
            logger.warning(
                f"{log_prefix} [Detail/{provider_info.name}] 입력 {len(raw):,} bytes가 "
                f"한계({provider_info.max_input_bytes:,} bytes) 초과 — 앞부분만 사용합니다."
            )
            text = raw[: provider_info.max_input_bytes].decode("utf-8", errors="ignore")

    if provider_info.max_input_chars > 0 and len(text) > provider_info.max_input_chars:
        logger.warning(
            f"{log_prefix} [Detail/{provider_info.name}] 입력 텍스트 {len(text):,}자가 "
            f"한계({provider_info.max_input_chars:,}자) 초과 — 앞부분만 사용합니다."
        )
        text = text[: provider_info.max_input_chars]

    return text


def _is_cancelled(cancel_event: Optional[threading.Event]) -> bool:
    return cancel_event is not None and cancel_event.is_set()


def _sleep_interruptible(seconds: float, cancel_event: Optional[threading.Event]) -> bool:
    """대기. True면 취소됨."""
    if seconds <= 0:
        return _is_cancelled(cancel_event)
    if cancel_event is None:
        time.sleep(seconds)
        return False
    deadline = time.time() + seconds
    while time.time() < deadline:
        if cancel_event.is_set():
            return True
        time.sleep(min(0.25, deadline - time.time()))
    return False


def _post_with_cancel(url: str, cancel_event: Optional[threading.Event], **kwargs):
    """requests.post를 취소 가능하게 실행. 취소 시 None."""
    if _is_cancelled(cancel_event):
        return None

    result: Dict[str, Any] = {"response": None, "error": None}

    def _do_post():
        try:
            result["response"] = requests.post(url, **kwargs)
        except Exception as e:
            result["error"] = e

    thread = threading.Thread(target=_do_post, daemon=True)
    thread.start()
    while thread.is_alive():
        if _is_cancelled(cancel_event):
            return None
        thread.join(timeout=0.25)

    if result["error"] is not None:
        raise result["error"]
    return result["response"]


_SYSTEM_PROMPT = (
    "You are a native South Korean AI assistant. You MUST write your response ONLY in pure Korean (Hangul) "
    "and English. You are STRICTLY FORBIDDEN from outputting any Chinese characters (Hanzi/漢字/中文, e.g., 們, 推荐, 暂), "
    "Japanese characters (Hiragana/Katakana/Kanji, e.g., なし, が), or Arabic. Translate everything into natural Korean. "
    "If there is no data, say '없음'."
)

# 단일 패스 대화 텍스트 안전 임계값 (초과 시 줄 경계 기준으로 자동 분할 요약 후 병합)
_SINGLE_PASS_CHAR_LIMIT = 240_000
_MAX_CONTINUATIONS = 3


def ensure_all_raw_urls_in_html(html_content: str, raw_text: str) -> str:
    """원본 대화(raw_text)의 모든 URL이 상세 분석 HTML의 url-card 섹션에 100% 포함되도록 자동 보강한다."""
    if not raw_text or not html_content:
        return html_content

    from html import escape as html_escape
    from url_extractor import extract_urls_from_original_text, normalize_url

    raw_urls = extract_urls_from_original_text(raw_text)
    if not raw_urls:
        return html_content

    # 이미 url-card에 들어 있는 정규화 URL 집합
    existing_card_urls: set[str] = set()
    for card in re.finditer(r'<div\s+class="url-card">(.*?)</div>', html_content, re.DOTALL):
        href = re.search(r'<a\s+href="(https?://[^"]+)"', card.group(1))
        if href:
            norm = normalize_url(href.group(1))
            if norm:
                existing_card_urls.add(norm)

    missing_cards: list[str] = []
    for norm_url, descs in raw_urls.items():
        if norm_url in existing_card_urls:
            continue
        title = descs[0] if descs else "대화 내 공유 링크"
        detail_lines = descs[1:] if len(descs) > 1 else ["내용 · 원본 대화에서 추출된 공유 링크"]
        safe_url = html_escape(norm_url, quote=True)
        safe_title = html_escape(title)
        li_html = "\n".join(
            f"<li><strong>{html_escape(d.split(' · ', 1)[0])}</strong> · {html_escape(d.split(' · ', 1)[1])}</li>"
            if " · " in d else f"<li>{html_escape(d)}</li>"
            for d in detail_lines
        )
        card_block = (
            '<div class="url-card">\n'
            f'<p><a href="{safe_url}">{safe_url}</a></p>\n'
            f'<h3>{safe_title}</h3>\n'
            f'<ul class="url-details">\n{li_html}\n</ul>\n'
            '</div>'
        )
        missing_cards.append(card_block)

    if not missing_cards:
        return html_content

    cards_joined = "\n\n".join(missing_cards)
    if re.search(r'<h2>\s*🔗\s*공유된 URL 모음\s*</h2>', html_content):
        return html_content.rstrip() + "\n\n" + cards_joined
    return html_content.rstrip() + "\n\n<h2>🔗 공유된 URL 모음</h2>\n\n" + cards_joined


def _trim_incomplete_tail(html_text: str) -> str:
    """출력 잘림(finish_reason=='length') 시 끊긴 마지막 반쪽 태그/블록을 안전한 닫힘 경계까지 정리한다."""
    s = html_text.rstrip()
    if not s:
        return s

    # 열린 '<'가 닫히지 않은 채 끝났으면 제거
    last_lt = s.rfind("<")
    last_gt = s.rfind(">")
    if last_lt > last_gt:
        s = s[:last_lt].rstrip()

    # 안전한 블록 닫힘 태그 경계 중 가장 마지막 위치 탐색 (뒤쪽 2500자 이내일 때만 잘라내어 대량 유실 방지)
    best_end = -1
    for closing in ("</div>", "</blockquote>", "</ul>", "</ol>", "</p>", "</h2>"):
        idx = s.rfind(closing)
        if idx != -1:
            end_pos = idx + len(closing)
            if end_pos > best_end:
                best_end = end_pos

    if best_end != -1 and (len(s) - best_end) <= 2500:
        return s[:best_end]
    return s


def _strip_continuation_fragment(fragment: str) -> str:
    """이어쓰기(Continuation) 응답에서 추론 블록·코드펜스·중복 헤더를 제거한다."""
    fragment = re.sub(r'<think>.*?</think>', '', fragment, flags=re.DOTALL)
    fragment = re.sub(r'^```(?:html)?\s*', '', fragment.strip(), flags=re.IGNORECASE)
    fragment = re.sub(r'\s*```$', '', fragment.strip())
    # 혹시 첫 HTML 태그 이전에 설명 문구가 섞여 있으면 첫 태그부터 사용
    tag_match = re.search(r'<(?:h[1-6]|p|ul|ol|li|blockquote|div)\b', fragment, flags=re.IGNORECASE)
    if tag_match and tag_match.start() > 30:
        fragment = fragment[tag_match.start():]
    return clean_foreign_chars(fragment.strip())


def _split_chat_into_chunks(text: str, chunk_char_limit: int) -> list[str]:
    """대용량 대화를 줄 경계 기준으로 시간순 분할한다 (중간 문장 절단 없음)."""
    if len(text) <= chunk_char_limit:
        return [text]

    lines = text.splitlines(keepends=True)
    chunks: list[str] = []
    cur: list[str] = []
    cur_len = 0

    for line in lines:
        if cur and (cur_len + len(line) > chunk_char_limit):
            chunks.append("".join(cur))
            cur = [line]
            cur_len = len(line)
        else:
            cur.append(line)
            cur_len += len(line)

    if cur:
        chunks.append("".join(cur))
    return chunks


def _merge_chunked_detail_html(chunks_html: list[str], room_name: str, date_str: str) -> str:
    """시간순 분할 요약된 여러 HTML 본문을 토픽 번호 재정렬 + 하단 섹션 통합으로 하나의 HTML로 병합한다."""
    if not chunks_html:
        return ""
    if len(chunks_html) == 1:
        return chunks_html[0]

    first_header = ""
    topic_blocks: list[str] = []
    emotion_items: list[str] = []
    insight_items: list[str] = []
    url_cards: list[str] = []
    seen_card_urls: set[str] = set()

    from url_extractor import normalize_url

    special_re = re.compile(r'<h2>\s*(?:📊|🎯|🔗).*?</h2>', re.DOTALL)

    for idx, ch_html in enumerate(chunks_html):
        first_h2 = re.search(r'<h2>', ch_html)
        head_part = ch_html[:first_h2.start()].strip() if first_h2 else ch_html.strip()
        rest_part = ch_html[first_h2.start():] if first_h2 else ""

        if idx == 0 and head_part:
            first_header = head_part

        # 토픽 영역과 하단 특수 섹션(📊/🎯/🔗) 분리
        sp_match = special_re.search(rest_part)
        topics_raw = rest_part[:sp_match.start()] if sp_match else rest_part
        bottom_raw = rest_part[sp_match.start():] if sp_match else ""

        # 개별 <h2> 토픽 블록 추출
        t_splits = list(re.finditer(r'<h2>(.*?)</h2>', topics_raw, re.DOTALL))
        for ti, tm in enumerate(t_splits):
            start = tm.start()
            end = t_splits[ti + 1].start() if ti + 1 < len(t_splits) else len(topics_raw)
            block = topics_raw[start:end].strip()
            if block:
                topic_blocks.append(block)

        # 📊 감정/온도 분석 <li> 수집
        em_sec = re.search(r'<h2>\s*📊.*?</h2>(.*?)(?=<h2>|\Z)', bottom_raw, re.DOTALL)
        if em_sec:
            for li in re.findall(r'<li>.*?</li>', em_sec.group(1), re.DOTALL):
                emotion_items.append(li.strip())

        # 🎯 핵심 시사점 <li> 수집
        in_sec = re.search(r'<h2>\s*🎯.*?</h2>(.*?)(?=<h2>|\Z)', bottom_raw, re.DOTALL)
        if in_sec:
            for li in re.findall(r'<li>.*?</li>', in_sec.group(1), re.DOTALL):
                insight_items.append(li.strip())

        # 🔗 url-card 중복 제거 수집
        for card_m in re.finditer(r'<div\s+class="url-card">.*?</div>', bottom_raw, re.DOTALL):
            card_str = card_m.group(0).strip()
            href_m = re.search(r'<a\s+href="(https?://[^"]+)"', card_str)
            norm_u = normalize_url(href_m.group(1)) if href_m else ""
            if norm_u and norm_u in seen_card_urls:
                continue
            if norm_u:
                seen_card_urls.add(norm_u)
            url_cards.append(card_str)

    # 토픽 번호 1..N 재부여
    renumbered_topics: list[str] = []
    for num, block in enumerate(topic_blocks, 1):
        block = re.sub(
            r'^<h2>\s*(?:\d+\s*[\.\)]\s*)?',
            f'<h2>{num}. ',
            block,
            count=1,
        )
        renumbered_topics.append(block)

    out_parts: list[str] = []
    if first_header:
        out_parts.append(first_header)
    else:
        out_parts.append(f"<h1>🧠 {room_name} 심층 대화 분석 ({date_str})</h1>")

    out_parts.extend(renumbered_topics)

    if emotion_items:
        out_parts.append("<h2>📊 오늘의 감정/온도 분석</h2>\n<ul>\n" + "\n".join(emotion_items) + "\n</ul>")
    if insight_items:
        out_parts.append("<h2>🎯 핵심 시사점</h2>\n<ol>\n" + "\n".join(insight_items) + "\n</ol>")
    if url_cards:
        out_parts.append("<h2>🔗 공유된 URL 모음</h2>\n\n" + "\n\n".join(url_cards))

    return "\n\n".join(p for p in out_parts if p.strip())


def _post_chat_completion_once(
    provider: str,
    provider_info,
    headers: Dict[str, str],
    messages: list[Dict[str, str]],
    cancel_event: Optional[threading.Event],
    log_prefix: str,
) -> Dict[str, Any]:
    """단일 Chat Completions 호출 (재시도 및 reasoning_effort 미지원 폴백 포함)."""
    global _last_chatgpt_request_time
    from full_config import config

    token_field = provider_info.max_tokens_api_field or "max_tokens"
    payload: Dict[str, Any] = {
        "model": provider_info.model,
        "temperature": 0.5,
        "messages": messages,
        token_field: provider_info.max_tokens,
    }
    if provider_info.thinking_disabled:
        payload["thinking"] = {"type": "disabled"}
    if provider_info.reasoning_effort:
        payload["reasoning_effort"] = provider_info.reasoning_effort

    max_retries = 3
    retry_delay = 2
    stripped_reasoning_param = False
    stripped_temperature_param = False

    for attempt in range(max_retries):
        if _is_cancelled(cancel_event):
            return {"success": False, "error": "취소됨", "cancelled": True}

        if provider == "chatgpt":
            elapsed_rl = time.time() - _last_chatgpt_request_time
            if elapsed_rl < _CHATGPT_RATE_LIMIT_DELAY and _last_chatgpt_request_time > 0:
                if _sleep_interruptible(_CHATGPT_RATE_LIMIT_DELAY - elapsed_rl, cancel_event):
                    return {"success": False, "error": "취소됨", "cancelled": True}

        request_start = None
        try:
            logger.info(f"{log_prefix} [Detail/{provider_info.name}] 요청 전송... (시도 {attempt + 1}/{max_retries})")
            request_start = time.time()
            if provider == "chatgpt":
                _last_chatgpt_request_time = time.time()

            response = _post_with_cancel(
                provider_info.api_url,
                cancel_event,
                headers=headers,
                json=payload,
                timeout=(60, config.api_timeout),
            )
            if response is None:
                logger.info(f"{log_prefix} [Detail/{provider_info.name}] ⏹️ 취소됨")
                return {"success": False, "error": "취소됨", "cancelled": True}

            elapsed = time.time() - request_start

            # reasoning_effort / temperature 파라미터를 지원하지 않는 모델·게이트웨이일 경우 제거 후 즉시 재시도
            if response.status_code == 400:
                lower_body = response.text.lower()
                retried_400 = False
                if (
                    "reasoning_effort" in payload
                    and not stripped_reasoning_param
                    and ("reasoning" in lower_body or "extra_forbidden" in lower_body or "unknown" in lower_body)
                ):
                    logger.warning(f"{log_prefix} [Detail/{provider_info.name}] reasoning_effort 파라미터 제외 후 즉시 재시도")
                    payload.pop("reasoning_effort", None)
                    stripped_reasoning_param = True
                    retried_400 = True
                if (
                    "temperature" in payload
                    and not stripped_temperature_param
                    and "temperature" in lower_body
                ):
                    logger.warning(f"{log_prefix} [Detail/{provider_info.name}] temperature 파라미터 제외 후 즉시 재시도")
                    payload.pop("temperature", None)
                    stripped_temperature_param = True
                    retried_400 = True
                if retried_400:
                    response = _post_with_cancel(
                        provider_info.api_url,
                        cancel_event,
                        headers=headers,
                        json=payload,
                        timeout=(60, config.api_timeout),
                    )
                    if response is None:
                        return {"success": False, "error": "취소됨", "cancelled": True}
                    elapsed = time.time() - request_start

            if response.status_code == 200:
                try:
                    data = response.json()
                except json.JSONDecodeError as e:
                    preview = response.text[:300].replace("\n", " ")
                    error_msg = f"응답 JSON 파싱 실패: {e}"
                    logger.error(f"{log_prefix} [Detail/{provider_info.name}] {error_msg}. body={preview}")
                    return {"success": False, "error": error_msg}

                error_msg = _extract_error_message(data)
                if error_msg:
                    logger.warning(f"{log_prefix} [Detail/{provider_info.name}] API 오류 응답 ({elapsed:.0f}초): {error_msg}")
                    if attempt < max_retries - 1:
                        if _sleep_interruptible(retry_delay, cancel_event):
                            return {"success": False, "error": "취소됨", "cancelled": True}
                        retry_delay *= 2
                        continue
                    return {"success": False, "error": error_msg}

                if "base_resp" in data and data["base_resp"].get("status_code") != 0:
                    error_msg = data["base_resp"].get("status_msg", "Unknown error")
                    return {"success": False, "error": error_msg}

                choices = data.get("choices")
                if not isinstance(choices, list) or not choices:
                    error_msg = f"예상과 다른 응답 형식: keys={sorted(data.keys())}"
                    logger.warning(f"{log_prefix} [Detail/{provider_info.name}] {error_msg}")
                    if attempt < max_retries - 1:
                        if _sleep_interruptible(retry_delay, cancel_event):
                            return {"success": False, "error": "취소됨", "cancelled": True}
                        retry_delay *= 2
                        continue
                    return {"success": False, "error": error_msg}

                choice = choices[0]
                message = choice.get("message") or {}
                raw_content = message.get("content") or ""
                if not raw_content.strip() and message.get("reasoning_content"):
                    raw_content = message["reasoning_content"]
                usage = data.get("usage", {})
                finish_reason = choice.get("finish_reason", "unknown")

                return {
                    "success": True,
                    "raw_content": raw_content,
                    "finish_reason": finish_reason,
                    "usage": usage,
                    "elapsed": elapsed,
                }

            elif response.status_code >= 500 or response.status_code == 429:
                logger.warning(f"{log_prefix} API Error {response.status_code}. 재시도 대기 {retry_delay}s...")
                if _sleep_interruptible(retry_delay, cancel_event):
                    return {"success": False, "error": "취소됨", "cancelled": True}
                retry_delay *= 2
                continue
            else:
                snippet = response.text[:200].replace("\n", " ").strip()
                error_msg = f"API Error {response.status_code}: {snippet}"
                logger.info(
                    f"{log_prefix} [Detail/{provider_info.name}] ❌ 실패 ({elapsed:.0f}초): API Error {response.status_code} ({snippet[:140]})"
                )
                return {"success": False, "error": error_msg}

        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError, requests.exceptions.ChunkedEncodingError) as e:
            logger.warning(f"{log_prefix} Network Error: {e}. 재시도 대기 {retry_delay}s...")
            if _sleep_interruptible(retry_delay, cancel_event):
                return {"success": False, "error": "취소됨", "cancelled": True}
            retry_delay *= 2
            continue
        except Exception as e:
            logger.exception(f"{log_prefix} 상세 분석 API 호출 중 예외 발생")
            return {"success": False, "error": str(e)}

    return {"success": False, "error": f"{max_retries}회 재시도 후 실패"}


def _call_single_detail_with_continuation(
    chunk_text: str,
    room_name: str,
    date_str: str,
    provider: str,
    provider_info,
    headers: Dict[str, str],
    cancel_event: Optional[threading.Event],
    log_prefix: str,
) -> Dict[str, Any]:
    """단일 구간 상세 분석 호출 + 출력 길이 한도(finish_reason=='length') 시 자동 이어쓰기(최대 3회)."""
    prompt = generate_detail_prompt(chunk_text, room_name, date_str)
    base_messages = [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ]

    max_validation_retries = 3
    retry_delay = 2

    for val_attempt in range(max_validation_retries):
        res = _post_chat_completion_once(
            provider, provider_info, headers, base_messages, cancel_event, log_prefix
        )
        if not res.get("success"):
            return res

        content = clean_foreign_chars(strip_reasoning(res["raw_content"]))
        finish_reason = res["finish_reason"]
        total_elapsed = res["elapsed"]
        total_usage = dict(res.get("usage") or {})

        # 출력 한도 도달 시 잘린 지점부터 자동 이어쓰기 (Continuation)
        cont_round = 0
        while finish_reason == "length" and cont_round < _MAX_CONTINUATIONS:
            cont_round += 1
            content = _trim_incomplete_tail(content)
            tail_context = content[-2500:] if len(content) > 2500 else content
            logger.warning(
                f"{log_prefix} [Detail/{provider_info.name}] 🔄 출력 길이 도달 → 자동 이어쓰기 {cont_round}/{_MAX_CONTINUATIONS} 실행..."
            )
            cont_instruction = (
                "직전 HTML 출력이 최대 출력 토큰 한도로 중간에 끊겼습니다.\n"
                "아래 [직전 마지막 출력 구간] 바로 다음 내용부터 **절대 앞부분을 반복하지 말고** 이어서 순수 HTML 태그로만 작성해 끝까지 완성하세요.\n"
                "남은 토픽들과 `<h2>📊 오늘의 감정/온도 분석</h2>`, `<h2>🎯 핵심 시사점</h2>`, `<h2>🔗 공유된 URL 모음</h2>` 섹션까지 모두 빠짐없이 마무리하세요.\n\n"
                f"[직전 마지막 출력 구간]\n{tail_context}\n\n"
                "위 내용 바로 다음 HTML 태그부터 이어서 출력:"
            )
            cont_messages = [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": content},
                {"role": "user", "content": cont_instruction},
            ]
            cont_res = _post_chat_completion_once(
                provider, provider_info, headers, cont_messages, cancel_event,
                f"{log_prefix}[이어쓰기 {cont_round}]"
            )
            if not cont_res.get("success"):
                logger.warning(f"{log_prefix} 이어쓰기 {cont_round} 실패 ({cont_res.get('error')}) — 현재까지 확보된 내용 유지")
                break

            piece = _strip_continuation_fragment(cont_res["raw_content"])
            total_elapsed += cont_res["elapsed"]
            c_usage = cont_res.get("usage") or {}
            if isinstance(total_usage.get("total_tokens"), int) and isinstance(c_usage.get("total_tokens"), int):
                total_usage["total_tokens"] += c_usage["total_tokens"]

            if piece:
                content = sanitize_heading_tags(content.rstrip() + "\n" + piece)
            finish_reason = cont_res["finish_reason"]

        if finish_reason == "length":
            logger.warning(
                f"{log_prefix} [Detail/{provider_info.name}] ⚠️ {_MAX_CONTINUATIONS}회 이어쓰기 후에도 출력 상한 도달 ({total_elapsed:.0f}초)"
            )
            _body = content.strip()
            if _body and "<h2>" not in _body and len(_body) >= 100:
                content = (
                    '<h2>⚠️ 부분 분석</h2>\n'
                    f'<div class="detail-partial-output">\n{_body}\n</div>'
                )

        # 원본 대화 URL 100% 무손실 보강 + 본문 토픽 인라인 링크 보정
        before_cards = len(re.findall(r'<div\s+class="url-card">', content))
        content = ensure_all_raw_urls_in_html(content, chunk_text)
        after_cards = len(re.findall(r'<div\s+class="url-card">', content))
        if after_cards > before_cards:
            logger.info(f"{log_prefix} [Detail] 원본 대화 기반 누락 URL 카드 {after_cards - before_cards}개 자동 보충")

        linked = auto_link_topics_in_html(content, chunk_text)
        added_links = linked.count("<a href=") - content.count("<a href=")
        if added_links > 0:
            logger.info(f"{log_prefix} [Detail] 본문 토픽 링크 {added_links}개 자동 보정")
        content = sanitize_heading_tags(linked)

        validation = validate_detail_response(content)
        if not validation["valid"]:
            logger.warning(f"{log_prefix} [Detail/{provider_info.name}] ⚠️ 응답 검증 실패 ({total_elapsed:.0f}초): {validation['reason']}")
            if val_attempt < max_validation_retries - 1:
                if _sleep_interruptible(retry_delay, cancel_event):
                    return {"success": False, "error": "취소됨", "cancelled": True}
                retry_delay *= 2
                continue
            return {"success": False, "error": validation["reason"]}

        tokens = total_usage.get("total_tokens", "?")
        logger.info(f"{log_prefix} [Detail/{provider_info.name}] ✅ 성공 ({total_elapsed:.0f}초, {tokens} tokens, 이어쓰기={cont_round}회)")
        logger.info(f"{log_prefix} API Call Success. Tokens used: {total_usage}")
        return {"success": True, "content": content, "usage": total_usage}

    return {"success": False, "error": "응답 검증 재시도 초과"}


def call_detail_llm(text: str, room_name: str, date_str: str,
                    provider: str = "minimax",
                    cancel_event: Optional[threading.Event] = None) -> Dict[str, Any]:
    """
    상세 분석을 위한 LLM API 호출 (대용량 자동 분할 요약 + 출력 잘림 자동 이어쓰기 + 원본 URL 100% 보강).

    Returns:
        {"success": bool, "content": str, "error": str}
    """
    from full_config import config, LLM_PROVIDERS

    provider_info = LLM_PROVIDERS.get(provider)
    if not provider_info:
        return {"success": False, "error": f"Unknown provider: {provider}"}

    api_key = config.get_api_key(provider)
    if not api_key and provider_info.env_key:
        return {"success": False, "error": f"API Key가 설정되지 않았습니다: {provider_info.env_key}"}

    _logpfx = f"[{room_name} | {date_str}]"

    if _is_cancelled(cancel_event):
        return {"success": False, "error": "취소됨", "cancelled": True}

    headers = {
        "Content-Type": "application/json",
        "User-Agent": "kakao-chat-summary/2.9.26",
    }
    if provider == "mimo":
        headers["api-key"] = api_key
    else:
        headers["Authorization"] = f"Bearer {api_key}"
    if provider == "opencode-go":
        # OpenCode Go 공식 규격: 라우팅 및 프롬프트 캐싱을 위해 대화 단위 x-opencode-session 필수
        headers["x-opencode-session"] = str(uuid.uuid4())

    # 단일 패스 최대 문자 수 결정 (컨텍스트 상한 및 출력 안정성 동시 고려 — 잘라버리는 대신 분할 요약 수행)
    chunk_limit = _SINGLE_PASS_CHAR_LIMIT
    if provider_info.max_input_chars > 0:
        chunk_limit = min(chunk_limit, max(30_000, provider_info.max_input_chars - 6_000))
    if provider_info.max_input_bytes > 0:
        approx_chars = max(20_000, provider_info.max_input_bytes // 3 - 4_000)
        chunk_limit = min(chunk_limit, approx_chars)

    chunks = _split_chat_into_chunks(text, chunk_limit)
    if len(chunks) == 1:
        return _call_single_detail_with_continuation(
            chunks[0], room_name, date_str, provider, provider_info, headers, cancel_event, _logpfx
        )

    logger.info(
        f"{_logpfx} [Detail/{provider_info.name}] 📦 대용량 대화({len(text):,}자) → {len(chunks)}개 구간으로 분할 분석 시작"
    )
    chunk_htmls: list[str] = []
    combined_tokens = 0

    for idx, ch in enumerate(chunks, 1):
        if _is_cancelled(cancel_event):
            return {"success": False, "error": "취소됨", "cancelled": True}
        part_res = _call_single_detail_with_continuation(
            ch, room_name, f"{date_str} ({idx}/{len(chunks)})",
            provider, provider_info, headers, cancel_event,
            f"{_logpfx}[구간 {idx}/{len(chunks)}]"
        )
        if not part_res.get("success"):
            return part_res
        chunk_htmls.append(part_res["content"])
        u_tok = (part_res.get("usage") or {}).get("total_tokens")
        if isinstance(u_tok, int):
            combined_tokens += u_tok

    merged = _merge_chunked_detail_html(chunk_htmls, room_name, date_str)
    merged = ensure_all_raw_urls_in_html(merged, text)
    merged = auto_link_topics_in_html(merged, text)
    merged = sanitize_heading_tags(merged)
    logger.info(
        f"{_logpfx} [Detail/{provider_info.name}] ✅ {len(chunks)}개 구간 병합 완료 (총 {combined_tokens} tokens)"
    )
    return {"success": True, "content": merged, "usage": {"total_tokens": combined_tokens}}
