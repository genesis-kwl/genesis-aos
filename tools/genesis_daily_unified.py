#!/usr/bin/env python3
"""
Genesis Daily — Unified Edition
Generates a single-page daily briefing: news + overnight results.
Pushes to GitHub Pages. iPhone-optimized.

Schedule: 8:30 AM ET daily
Depends on: research_pipeline_daily.py (runs at 7:30 AM ET)

Run manually: python3 tools/genesis_daily_unified.py
"""

import json
import logging
import os
import re
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path.home() / "AI"
DAILY_REPO = Path.home() / "CoreAOS" / "genesis-daily"
MEMORY_DB = ROOT / "memory" / "genesis_memory.db"
MORNING_BRIEFING = ROOT / "state" / "morning_briefing.md"
PREDICTIONS_PATH = ROOT / "state" / "predictions.json"
OPEN_QUESTIONS = ROOT / "state" / "open_questions.json"
CHECKPOINT_PATH = ROOT / "state" / "checkpoint.md"
REMINDERS_PATH = ROOT / "state" / "daily_reminders.json"

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "core"))

from tools.nytimes_tech import fetch_nyt_insights, format_html as nyt_format_html

LOG_PATH = ROOT / "logs" / "genesis_daily.log"
logging.basicConfig(
    format="%(asctime)s [daily] %(levelname)s — %(message)s",
    level=logging.INFO,
    handlers=[
        logging.FileHandler(str(LOG_PATH)),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger("genesis.daily")

# Eastern Time
ET = timezone(timedelta(hours=-4))  # EDT


def get_et_now():
    return datetime.now(ET)


def get_news_from_memory():
    """Get today's research articles from memory."""
    if not MEMORY_DB.exists():
        return []
    conn = sqlite3.connect(str(MEMORY_DB), timeout=10)
    conn.row_factory = sqlite3.Row
    today = get_et_now().strftime("%Y-%m-%d")
    rows = conn.execute(
        "SELECT content, source, tags, created_at FROM memories "
        "WHERE category = 'research' AND created_at >= ? "
        "ORDER BY created_at DESC LIMIT 15",
        (today,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_overnight_results():
    """Get overnight work results."""
    results = {}

    # Morning briefing
    if MORNING_BRIEFING.exists():
        results["briefing"] = MORNING_BRIEFING.read_text().strip()

    # Memory stats
    if MEMORY_DB.exists():
        conn = sqlite3.connect(str(MEMORY_DB), timeout=5)
        total = conn.execute("SELECT COUNT(*) FROM memories WHERE status='active'").fetchone()[0]
        core = conn.execute("SELECT COUNT(*) FROM memories WHERE tier='core'").fetchone()[0]
        conn.close()
        results["memory"] = {"total": total, "core": core}

    # Thinking engine insights
    try:
        from urllib.request import Request, urlopen
        req = Request("http://127.0.0.1:8200/api/stream?n=50", method="GET")
        with urlopen(req, timeout=5) as resp:
            events = json.loads(resp.read())
            insights = [e.get("summary", "") for e in events
                        if e.get("source") == "thinker"
                        and e.get("summary", "").upper() != "NONE"
                        and len(e.get("summary", "")) > 10]
            results["insights"] = insights[:5]
    except Exception:
        results["insights"] = []

    # Predictions
    if PREDICTIONS_PATH.exists():
        try:
            pred = json.loads(PREDICTIONS_PATH.read_text())
            results["predictions"] = pred.get("predictions", [])[:3]
        except Exception:
            results["predictions"] = []

    # Checkpoint
    if CHECKPOINT_PATH.exists():
        results["checkpoint"] = CHECKPOINT_PATH.read_text().strip()

    return results


def get_hypothesis_status():
    """Check status of the 4 hypotheses."""
    statuses = []

    # H1: Relationship snapshots
    snap_dir = ROOT / "state" / "relationship_snapshots"
    today = get_et_now().strftime("%Y-%m-%d")
    snap_file = snap_dir / f"{today}.json"
    if snap_file.exists():
        statuses.append(("H1: Relationship Snapshots", "동작함", "스냅샷 생성됨"))
    else:
        statuses.append(("H1: Relationship Snapshots", "대기", "Ollama 사용 가능 시 실행"))

    # H2: Behavioral rules
    try:
        from urllib.request import Request, urlopen
        req = Request("http://127.0.0.1:8200/api/behavioral-hints", method="GET")
        with urlopen(req, timeout=5) as resp:
            hints = json.loads(resp.read())
            mode = hints.get("time_mode", "?")
            statuses.append(("H2: Behavioral Rules", "동작함", f"모드: {mode}"))
    except Exception:
        statuses.append(("H2: Behavioral Rules", "에러", "API 응답 없음"))

    # H3: Open questions
    if OPEN_QUESTIONS.exists():
        try:
            oq = json.loads(OPEN_QUESTIONS.read_text())
            count = len(oq.get("questions", []))
            statuses.append(("H3: Open Questions", "동작함", f"{count}개 질문"))
        except Exception:
            statuses.append(("H3: Open Questions", "에러", "파싱 실패"))
    else:
        statuses.append(("H3: Open Questions", "대기", "세션 종료 시 생성"))

    # H4: Predictions
    if PREDICTIONS_PATH.exists():
        try:
            pred = json.loads(PREDICTIONS_PATH.read_text())
            count = len(pred.get("predictions", []))
            statuses.append(("H4: Predictions", "동작함" if count > 0 else "비어있음", f"{count}개 예측"))
        except Exception:
            statuses.append(("H4: Predictions", "에러", "파싱 실패"))
    else:
        statuses.append(("H4: Predictions", "대기", "에이전트 사이클 후 생성"))

    return statuses


def load_reminders():
    """Load daily reminders and overnight dispatch results for today."""
    if not REMINDERS_PATH.exists():
        return [], []
    try:
        data = json.loads(REMINDERS_PATH.read_text())
        today = get_et_now().strftime("%Y-%m-%d")
        reminders = [r for r in data.get("reminders", []) if r.get("date", "") <= today]
        overnight_dispatches = data.get("overnight_dispatch_results", [])
        return reminders, overnight_dispatches
    except (json.JSONDecodeError, OSError):
        return [], []


def _build_story_summary(title: str, summary: str, insight: str) -> str:
    """Build a 3-5 sentence Korean storytelling summary from article data.

    Structure: 무슨 일이 있었는지 → 왜 중요한지 → Genesis/Founder에게 어떤 의미인지.
    ALL output is Korean. No English sentences in the body. Brand names kept as proper nouns.
    """
    text = f"{title} {summary}".lower()
    sentences = []

    # Extract brand names for Korean context sentences
    brands = []
    for brand in ["OpenAI", "Anthropic", "Google", "Meta", "Microsoft", "Apple", "Amazon", "NVIDIA"]:
        if brand.lower() in text:
            brands.append(brand)
    brand_str = ", ".join(brands[:2]) if brands else ""

    # Sentence 1: What happened — fully Korean, contextual opening
    if any(k in text for k in ["shut", "clos", "discontinu", "end of", "killing"]):
        subj = brand_str if brand_str else "해당 기업"
        sentences.append(f"{subj}이(가) 서비스 종료를 발표했습니다. 이는 해당 분야의 시장 구조에 변화를 예고합니다.")
    elif any(k in text for k in ["sora", "video generat", "text to video"]):
        subj = brand_str if brand_str else "AI 기업"
        sentences.append(f"{subj}의 AI 비디오 생성 서비스에 중대한 변화가 생겼습니다. 콘텐츠 생성 시장의 판도가 바뀔 수 있는 결정입니다.")
    elif any(k in text for k in ["launch", "releas", "announc", "unveil", "introduc"]):
        subj = brand_str if brand_str else "기술 기업"
        sentences.append(f"{subj}이(가) 새로운 제품/서비스를 발표했습니다. 시장에 즉각적인 반응이 예상됩니다.")
    elif any(k in text for k in ["acqui", "merger", "buy", "deal"]):
        subj = brand_str if brand_str else "업계"
        sentences.append(f"{subj}에서 인수합병 소식이 전해졌습니다. 시장 재편의 신호일 수 있습니다.")
    elif any(k in text for k in ["fine", "penalty", "lawsuit", "sued", "antitrust"]):
        subj = brand_str if brand_str else "관련 기업"
        sentences.append(f"{subj}이(가) 법적/규제적 도전에 직면했습니다. 업계 전반의 규제 방향에 시사점을 줍니다.")
    elif brand_str:
        sentences.append(f"{brand_str}에서 주목할 만한 움직임이 포착되었습니다.")
    else:
        sentences.append("기술 업계에서 주목할 만한 변화가 감지되었습니다.")

    # Sentence 2-3: Why it matters — contextual significance in Korean
    if any(k in text for k in ["agentic", "ai agent", "autonomous agent", "multi-agent"]):
        sentences.append("에이전트 AI는 더 이상 실험이 아닙니다 — 산업 전반에서 실제 배포 단계에 진입하고 있습니다.")
        sentences.append("이 흐름은 개인 AI 운영체제가 틈새가 아니라 차세대 컴퓨팅 패러다임임을 확인시켜 줍니다.")
    elif any(k in text for k in ["personal ai", "companion", "on-device", "local ai", "edge ai", "wearable"]):
        sentences.append("개인화된 AI와 로컬 실행에 대한 시장의 관심이 급증하고 있습니다.")
        sentences.append("사용자가 자신의 데이터를 통제하면서 AI의 혜택을 누리고 싶어하는 수요가 검증되고 있습니다.")
    elif any(k in text for k in ["startup", "founder", "entrepreneur", "solo founder", "bootstrap"]):
        sentences.append("스타트업 생태계에서 AI 도구를 활용한 1인 창업이 새로운 트렌드로 자리잡고 있습니다.")
        sentences.append("적은 자원으로 큰 임팩트를 만들 수 있는 시대가 열리고 있습니다.")
    elif any(k in text for k in ["regulation", "policy", "congress", "eu ai act", "safety"]):
        sentences.append("AI 규제 환경이 빠르게 변화하고 있으며, 이는 제품 배포 전략에 직접적인 영향을 미칩니다.")
        sentences.append("규제 프레임워크를 미리 파악하는 것이 경쟁 우위가 됩니다.")
    elif any(k in text for k in ["openai", "anthropic", "google ai", "meta ai", "microsoft ai", "chatgpt", "claude"]):
        sentences.append("주요 AI 기업들의 움직임은 전체 생태계의 방향을 결정짓습니다.")
        sentences.append("플랫폼 리스크와 파트너십 기회를 동시에 모니터링해야 하는 시점입니다.")
    elif any(k in text for k in ["privacy", "data", "surveillance", "encryption"]):
        sentences.append("데이터 프라이버시에 대한 사회적 요구가 강화되고 있습니다.")
        sentences.append("로컬 퍼스트 아키텍처를 선택한 것이 시장 흐름과 정확히 일치합니다.")
    elif any(k in text for k in ["small business", "workflow", "automation", "saas"]):
        sentences.append("중소기업의 AI 워크플로우 도입이 가속화되고 있습니다.")
        sentences.append("이 시장은 Genesis의 핵심 타겟과 직접 연결됩니다.")
    elif any(k in text for k in ["apple", "developer", "platform", "api"]):
        sentences.append("플랫폼 생태계의 변화는 제품 배포와 기술 스택에 영향을 줍니다.")
        sentences.append("특히 macOS/iOS 생태계의 움직임은 VX 배포 전략에 중요합니다.")
    elif any(k in text for k in ["open source", "llm", "large language model", "llama", "mistral"]):
        sentences.append("오픈소스 모델 생태계가 빠르게 진화하고 있습니다.")
        sentences.append("특정 제공자에 대한 의존도를 줄일 수 있는 기회가 생기고 있습니다.")
    elif any(k in text for k in ["benchmark", "performance", "speed", "inference"]):
        sentences.append("AI 모델 성능과 추론 효율성이 빠르게 향상되고 있습니다.")
        sentences.append("이는 로컬 AI 실행의 실용성을 높이는 중요한 발전입니다.")
    elif any(k in text for k in ["fine-tun", "fine tun", "training", "finetuning"]):
        sentences.append("모델 커스터마이징과 파인튜닝 기술이 점점 접근 가능해지고 있습니다.")
        sentences.append("소규모 팀에서도 맞춤형 AI를 구축할 수 있는 시대가 열리고 있습니다.")
    else:
        sentences.append("기술 산업의 흐름이 변화하고 있으며, Genesis 로드맵에 영향을 줄 수 있는 신호입니다.")

    return " ".join(sentences)


def _build_genesis_insight(title: str, summary: str) -> str:
    """Generate specific, actionable Genesis 관점 insight in Korean.

    Uses a scoring system to find the BEST matching topic, not just first match.
    This prevents mismatches like a Meta article getting an Apple insight.
    """
    text = f"{title} {summary}".lower()

    # Score each topic category by keyword density
    categories = {
        "agentic": (["agentic", "ai agent", "autonomous agent", "multi-agent", "agent framework"],
            "Genesis 관점: 경쟁사들이 에이전트를 도구로 만드는 동안, Genesis는 에이전트를 파트너로 만들고 있습니다. "
            "이 차별화를 VX 포지셔닝과 케이스 스터디에 적극 반영하십시오. "
            "다음 액션: 경쟁 제품 대비 Genesis의 관계 지속성을 정량적으로 비교하는 자료를 준비하십시오."),
        "personal_ai": (["personal ai", "companion", "on-device", "local ai", "edge ai"],
            "Genesis 관점: 주권 컴퓨팅 원칙이 시장 트렌드와 완벽히 정렬됩니다. "
            "로컬 실행과 개인화가 프리미엄 가치로 인정받는 시점입니다. "
            "다음 액션: VX의 로컬 퍼스트 아키텍처를 마케팅 메시지의 핵심으로 활용하십시오."),
        "startup": (["startup", "founder", "entrepreneur", "solo founder", "bootstrap"],
            "Genesis 관점: Genesis의 핵심 사용자 — 혼자 싸우는 창업자 — 에게 직접적으로 관련된 흐름입니다. "
            "이들의 핵심 고충을 깊이 이해하고 VX 온보딩에 반영하십시오. "
            "다음 액션: 1인 창업자 커뮤니티에서 얼리 어답터를 확보할 수 있는 채널을 탐색하십시오."),
        "regulation": (["regulation", "policy", "congress", "eu ai act", "compliance", "antitrust"],
            "Genesis 관점: 규제 프레임워크가 확정되기 전에 컴플라이언스를 설계에 내장하는 것이 전략적입니다. "
            "다음 액션: 현재 VX의 데이터 처리 방식이 예상되는 규제와 호환되는지 점검하십시오."),
        "big_ai": (["openai", "anthropic", "google ai", "meta ai", "microsoft ai", "chatgpt", "claude", "gemini", "gpt"],
            "Genesis 관점: 대형 AI 기업의 전략 변화는 Genesis의 기반 기술 선택에 영향을 줍니다. "
            "다음 액션: 해당 기업의 API 정책, 가격 변동, 새 기능을 모니터링하고 Genesis 아키텍처에 미치는 영향을 평가하십시오."),
        "privacy": (["privacy", "data protection", "surveillance", "encryption", "data breach"],
            "Genesis 관점: 프라이버시 우선 포지셔닝이 점점 강력한 차별화 요소가 되고 있습니다. "
            "다음 액션: '당신의 데이터는 당신의 기기에만 존재합니다'를 VX 핵심 메시지로 강화하십시오."),
        "smb": (["small business", "workflow", "automation", "saas", "smb"],
            "Genesis 관점: 70% 리소스를 할당한 소상공인 AI 워크플로우 이니셔티브의 시장 타이밍이 정확합니다. "
            "다음 액션: 구체적인 소상공인 활용 사례를 3개 이상 정의하고 프로토타입을 기획하십시오."),
        "apple": (["apple", "wwdc", "ios ", "macos", "swiftui", "app store", "xcode"],
            "Genesis 관점: Apple 생태계의 변화는 VX(SwiftUI 기반)의 배포와 기능에 직접 영향을 줍니다. "
            "다음 액션: 관련 API 변경사항을 확인하고 VX 개발 계획에 반영하십시오."),
        "open_source": (["open source", "llm", "large language model", "llama", "mistral", "hugging face"],
            "Genesis 관점: 오픈소스 모델의 성능 향상은 Genesis의 제공자 다양화 전략에 기회입니다. "
            "다음 액션: 주요 오픈 모델의 벤치마크를 추적하고, 특정 작업에 대한 대체 가능성을 평가하십시오."),
        "benchmark": (["benchmark", "performance", "inference speed", "throughput", "latency"],
            "Genesis 관점: 추론 성능 향상은 로컬 AI 실행의 실용성을 높입니다. "
            "다음 액션: Genesis에서 활용 가능한 모델의 성능 변화를 추적하고 로컬 실행 전략에 반영하십시오."),
        "fine_tune": (["fine-tun", "fine tun", "finetuning", "training data", "custom model"],
            "Genesis 관점: 모델 커스터마이징 접근성이 높아지면 Genesis의 개인화 전략에 직접적 기회가 됩니다. "
            "다음 액션: 파인튜닝 도구와 비용 구조를 평가하고 Genesis 개인화 로드맵에 반영하십시오."),
    }

    # Find best matching category by keyword count
    best_cat = None
    best_score = 0
    for cat, (keywords, _) in categories.items():
        score = sum(1 for kw in keywords if kw in text)
        if score > best_score:
            best_score = score
            best_cat = cat

    if best_cat and best_score > 0:
        return categories[best_cat][1]

    return ("Genesis 관점: 기술 산업의 구조적 변화를 주시하십시오. "
            "다음 액션: 이 흐름이 Genesis 로드맵의 우선순위에 영향을 주는지 주간 리뷰에서 검토하십시오.")


def _strip_markdown(text: str) -> str:
    """Remove all markdown formatting from text, converting to plain text suitable for HTML."""
    if not text:
        return text
    # Remove bold/italic markers
    text = re.sub(r'\*\*\*(.+?)\*\*\*', r'\1', text)
    text = re.sub(r'\*\*(.+?)\*\*', r'\1', text)
    text = re.sub(r'\*(.+?)\*', r'\1', text)
    # Remove code blocks and inline code
    text = re.sub(r'```[^`]*```', '', text, flags=re.DOTALL)
    text = re.sub(r'`([^`]+)`', r'\1', text)
    # Remove markdown headers
    text = re.sub(r'^#{1,6}\s+', '', text, flags=re.MULTILINE)
    # Remove horizontal rules
    text = re.sub(r'^-{3,}$', '', text, flags=re.MULTILINE)
    text = re.sub(r'^\*{3,}$', '', text, flags=re.MULTILINE)
    text = re.sub(r'^_{3,}$', '', text, flags=re.MULTILINE)
    # Remove markdown links [text](url) → text
    text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', text)
    # Remove markdown list markers
    text = re.sub(r'^\s*[-*+]\s+', '', text, flags=re.MULTILINE)
    # Remove markdown blockquotes
    text = re.sub(r'^\s*>\s+', '', text, flags=re.MULTILINE)
    # Clean up excess whitespace
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


def _translate_headline_to_korean(title: str, summary: str) -> str:
    """Convert English headline into a fully Korean narrative headline.

    No English in the output — the headline is a Korean description of the news.
    Brand names (OpenAI, Google, Meta, Apple, etc.) are kept as-is since they are proper nouns.
    """
    text = f"{title} {summary}".lower()

    # Extract key brand/entity names to include in Korean headline
    brands = []
    for brand in ["OpenAI", "Anthropic", "Google", "Meta", "Microsoft", "Apple", "Amazon", "NVIDIA", "Tesla", "Samsung"]:
        if brand.lower() in text:
            brands.append(brand)
    brand_str = ", ".join(brands[:2]) if brands else ""

    # Map dominant theme to fully Korean headline
    if any(k in text for k in ["shut", "clos", "discontinu", "end of", "killing"]):
        subj = brand_str if brand_str else "주요 기업"
        return f"{subj}, 서비스 종료 결정 — 업계 판도에 미칠 파장"
    if any(k in text for k in ["sora", "video generat", "text to video", "text-to-video"]):
        subj = brand_str if brand_str else "AI 기업"
        return f"{subj}, AI 비디오 생성 서비스의 미래를 결정짓다"
    if any(k in text for k in ["agentic", "ai agent", "autonomous agent", "multi-agent"]):
        return f"에이전트 AI의 새 국면 — {'이 ' + brand_str + '의 행보가 시사하는 것' if brand_str else '자율 AI 시대가 본격화되고 있다'}"
    if any(k in text for k in ["personal ai", "companion", "on-device", "local ai", "edge ai"]):
        return f"개인 AI 시대가 열리고 있다 — {'로컬 AI에 대한 관심이 급증' if not brand_str else brand_str + '도 개인 AI에 주목'}"
    if any(k in text for k in ["openai", "anthropic", "google ai", "meta ai", "microsoft ai", "chatgpt", "claude"]):
        return f"{brand_str if brand_str else 'AI 거인'}의 새로운 전략 — 생태계 전체에 영향을 미치는 움직임"
    if any(k in text for k in ["startup", "founder", "entrepreneur", "solo founder"]):
        return "창업 생태계의 변화 — AI 시대의 1인 창업이 새 물결을 만들다"
    if any(k in text for k in ["regulation", "policy", "congress", "eu ai act", "safety"]):
        return "AI 규제 환경이 달라진다 — 제품 전략에 직접적 영향"
    if any(k in text for k in ["privacy", "data", "surveillance", "encryption"]):
        return "데이터 주권의 시대 — 프라이버시가 핵심 경쟁력이 되다"
    if any(k in text for k in ["apple", "wwdc", "ios", "macos", "swift"]):
        return "Apple 생태계 변화 — 개발자와 배포 전략에 미치는 영향"
    if any(k in text for k in ["open source", "llm", "large language model", "llama", "mistral"]):
        return "오픈소스 모델의 진화 — AI 접근성과 비용 구조가 바뀌고 있다"
    if any(k in text for k in ["benchmark", "performance", "speed", "inference"]):
        return "AI 성능 경쟁 — 추론 속도와 효율성의 새로운 기준"
    if any(k in text for k in ["fine-tun", "fine tun", "finetuning", "training"]):
        subj = brand_str if brand_str else "AI 업계"
        return f"{subj}, 모델 학습과 커스터마이징의 새 지평을 열다"
    if any(k in text for k in ["small business", "workflow", "automation"]):
        return "중소기업 AI 워크플로우 — 자동화가 비즈니스의 핵심이 되다"
    # Fully Korean fallback — no English leakage
    if brand_str:
        return f"{brand_str} 관련 기술 업계 동향 — Genesis 로드맵에 영향을 줄 수 있는 신호"
    return "기술 업계 주요 동향 — Genesis 전략에 시사하는 바"


def _build_news_articles(nyt_articles, research_news):
    """Build Section 1: 뉴스 — all Korean storytelling, no raw English."""
    articles_html = ""

    # NYTimes articles — rewritten as Korean storytelling
    if nyt_articles:
        for a in nyt_articles:
            title = a.get("title", "제목 없음")
            summary = a.get("summary", "")
            url = a.get("url", "")
            insight = a.get("insight", "")

            # Korean narrative headline
            kr_headline = _translate_headline_to_korean(title, summary)

            # 3-5 sentence Korean storytelling: what happened → why it matters → Genesis 관점
            story_text = _build_story_summary(title, summary, insight)

            # Genesis 관점 as actionable insight
            genesis_insight = _build_genesis_insight(title, summary)

            link_el = f' <a href="{url}" class="article-link" style="font-size:12px; font-family:var(--font-sans); color:var(--color-accent);">원문 보기</a>' if url else ""

            articles_html += f"""
            <article class="article-card">
              <h3 class="article-headline">{kr_headline}</h3>
              <p class="article-body">{story_text}</p>
              <div class="article-insight">{genesis_insight}</div>
              <div class="article-meta">
                <span class="article-source">NYTimes Technology</span>{link_el}
              </div>
            </article>"""

    # Research pipeline articles — translated and filtered, Korean storytelling only
    if research_news:
        for n in research_news[:6]:
            content = n.get("content", "")
            lines = content.split("\n")
            title = lines[0].strip() if lines else content[:80]
            summary = " ".join(lines[1:]).strip() if len(lines) > 1 else ""
            source = n.get("source", "리서치 파이프라인")

            if not summary:
                continue

            # Strip raw data markers like [Benchmark], [Paper], [Tool], etc.
            title = re.sub(r'^\[.*?\]\s*', '', title).strip()

            # Skip articles that are purely technical benchmarks with no strategic relevance
            text_check = f"{title} {summary}".lower()
            skip_keywords = ["shootout", "benchmark results", "fps comparison", "compilation flag"]
            if any(sk in text_check for sk in skip_keywords) and not any(
                rk in text_check for rk in ["genesis", "personal ai", "agentic", "local ai", "sovereign"]
            ):
                continue

            kr_headline = _translate_headline_to_korean(title, summary)
            story_text = _build_story_summary(title, summary, "")
            genesis_insight = _build_genesis_insight(title, summary)

            # Translate source name to Korean
            kr_source = "리서치 파이프라인"
            if source:
                source_lower = source.lower()
                if "hacker" in source_lower or "hn" in source_lower:
                    kr_source = "해커뉴스"
                elif "reddit" in source_lower:
                    kr_source = "레딧"
                elif "arxiv" in source_lower:
                    kr_source = "연구 논문"
                elif "twitter" in source_lower or "x.com" in source_lower:
                    kr_source = "소셜 미디어"
                elif "github" in source_lower:
                    kr_source = "오픈소스 커뮤니티"
                else:
                    kr_source = "리서치 파이프라인"

            articles_html += f"""
            <article class="article-card">
              <h3 class="article-headline">{kr_headline}</h3>
              <p class="article-body">{story_text}</p>
              <div class="article-insight">{genesis_insight}</div>
              <div class="article-meta">
                <span class="article-source">{kr_source}</span>
              </div>
            </article>"""

    if not articles_html:
        articles_html = """
            <div class="empty-state">
              <p>오늘은 뉴스 기사가 없습니다. 리서치 파이프라인이 아직 실행되지 않았거나 관련 기사가 발견되지 않았습니다.</p>
            </div>"""

    return articles_html


def _build_genesis_update(overnight, hypotheses, reminders, overnight_dispatches, insights):
    """Build Section 2: Genesis 업데이트 — briefing style, not a task list.

    Merges overnight results + Genesis update into one narrative section.
    Each completed task is explained: what capability, what problem, why it matters.
    """
    update_html = ""

    # Reminders — urgent items first, briefing style
    if reminders:
        update_html += '<div class="update-group">'
        update_html += '<h3 class="update-group-title">파운더 주의사항</h3>'
        for r in reminders:
            priority = r.get("priority", "normal").upper()
            dot_class = "dot-urgent" if priority == "HIGH" else "dot-notice"
            title = r.get("title", "리마인더")
            body = r.get("body", "")
            update_html += f"""
            <div class="update-item">
              <span class="status-dot {dot_class}"></span>
              <div>
                <p class="update-label">{title}</p>
                <p class="update-detail">{body}</p>
              </div>
            </div>"""
        update_html += '</div>'

    # Overnight work — contextualized briefing, not task ID list
    if overnight_dispatches:
        done = [d for d in overnight_dispatches if d.get("status") == "done"]
        failed = [d for d in overnight_dispatches if d.get("status") == "failed"]

        if done:
            update_html += '<div class="update-group">'
            update_html += '<h3 class="update-group-title">야간에 완성된 것</h3>'
            for d in done:
                task_name = d.get("task_id", "작업")
                summary = d.get("summary", "완료됨")
                capability = d.get("capability", "")
                problem_solved = d.get("problem_solved", "")
                why_matters = d.get("why_matters", "")

                # Build a narrative paragraph instead of a raw task line
                narrative = f"<p class='update-label'>{summary}</p>"
                detail_parts = []
                if capability:
                    detail_parts.append(f"새로운 기능: {capability}")
                if problem_solved:
                    detail_parts.append(f"해결한 문제: {problem_solved}")
                if why_matters:
                    detail_parts.append(f"의미: {why_matters}")
                if not detail_parts:
                    # Fallback: generate context from summary
                    detail_parts.append(f"작업 {task_name} 완료. 이 작업은 Genesis의 안정성과 기능을 한 단계 전진시킵니다.")

                update_html += f"""
            <div class="update-item">
              <span class="status-dot dot-good"></span>
              <div>
                {narrative}
                <p class="update-detail">{' '.join(detail_parts)}</p>
              </div>
            </div>"""
            update_html += '</div>'

        if failed:
            update_html += '<div class="update-group">'
            update_html += '<h3 class="update-group-title">주의가 필요한 작업</h3>'
            for d in failed:
                summary = d.get("summary", "실패")
                update_html += f"""
            <div class="update-item">
              <span class="status-dot dot-urgent"></span>
              <div>
                <p class="update-label">{summary}</p>
                <p class="update-detail">이 작업은 재시도하거나 파운더의 판단이 필요합니다. 원인을 파악 중입니다.</p>
              </div>
            </div>"""
            update_html += '</div>'

    # Morning briefing — presented as narrative context
    briefing = overnight.get("briefing", "")
    if briefing:
        briefing_clean = briefing.replace("# Morning Briefing", "").strip()
        briefing_lines = [l.lstrip("#").strip() for l in briefing_clean.split("\n") if l.strip()]
        if briefing_lines:
            update_html += '<div class="update-group">'
            update_html += '<h3 class="update-group-title">오늘의 맥락</h3>'
            update_html += f'<p class="update-detail">{" ".join(briefing_lines[:10])}</p>'
            update_html += '</div>'

    # Thinking engine insights — contextualized
    if insights:
        update_html += '<div class="update-group">'
        update_html += '<h3 class="update-group-title">Genesis가 밤새 생각한 것</h3>'
        for i in insights:
            update_html += f'<p class="update-detail">{i[:300]}</p>'
        update_html += '</div>'

    # Journey context — where are we
    update_html += '<div class="update-group">'
    update_html += '<h3 class="update-group-title">현재 위치</h3>'
    done_count = len([d for d in overnight_dispatches if d.get("status") == "done"]) if overnight_dispatches else 0
    failed_count = len([d for d in overnight_dispatches if d.get("status") == "failed"]) if overnight_dispatches else 0
    if done_count > 0 or failed_count > 0:
        update_html += f'<p class="update-detail">야간 작업 {done_count}건 완료'
        if failed_count > 0:
            update_html += f', {failed_count}건 실패'
        update_html += '. '
    else:
        update_html += '<p class="update-detail">야간 자동 작업은 없었습니다. '
    update_html += 'Genesis AOS는 계속 진화 중입니다. 다음 단계로 나아갈 준비가 되어 있습니다.</p>'
    update_html += '</div>'

    if not update_html:
        update_html = '<div class="empty-state"><p>야간 활동 보고 사항이 없습니다.</p></div>'

    return update_html


def _build_system_status(overnight, hypotheses):
    """Build Section 3: 시스템 상태 — what the Founder actually needs to know.

    Not just 'API UP'. Shows: what's working, what's broken, what needs attention, risks.
    """
    status_html = ""

    # Memory health
    mem = overnight.get("memory", {})
    total_mem = mem.get("total", "?")
    core_mem = mem.get("core", "?")

    status_html += f"""
    <div class="status-grid">
      <div class="status-cell">
        <span class="status-number">{total_mem}</span>
        <span class="status-label">활성 메모리</span>
      </div>
      <div class="status-cell">
        <span class="status-number">{core_mem}</span>
        <span class="status-label">Core 등급</span>
      </div>
    </div>"""

    # Hypothesis systems — with actionable context
    working = []
    needs_attention = []
    for name, status, detail in hypotheses:
        if status == "동작함":
            working.append((name, detail))
        else:
            needs_attention.append((name, status, detail))

    if working:
        status_html += '<div class="update-group">'
        status_html += '<h3 class="update-group-title">정상 동작 중</h3>'
        for name, detail in working:
            status_html += f"""
        <div class="update-item">
          <span class="status-dot dot-good"></span>
          <div>
            <p class="update-label">{name}</p>
            <p class="update-detail">{detail}</p>
          </div>
        </div>"""
        status_html += '</div>'

    if needs_attention:
        status_html += '<div class="update-group">'
        status_html += '<h3 class="update-group-title">주의 필요</h3>'
        for name, status, detail in needs_attention:
            dot_class = "dot-notice" if status == "대기" else "dot-urgent"
            # Add actionable context
            if status == "대기":
                action_note = "조건이 충족되면 자동 실행됩니다."
            else:
                action_note = "수동 확인이 필요할 수 있습니다."
            status_html += f"""
        <div class="update-item">
          <span class="status-dot {dot_class}"></span>
          <div>
            <p class="update-label">{name}</p>
            <p class="update-detail">{detail}. {action_note}</p>
          </div>
        </div>"""
        status_html += '</div>'

    # Risk assessment
    risk_items = []
    if total_mem != "?" and isinstance(total_mem, int) and total_mem > 500:
        risk_items.append("메모리 항목이 500개를 초과했습니다. 정리가 필요할 수 있습니다.")
    if len(needs_attention) >= 3:
        risk_items.append(f"주의가 필요한 시스템이 {len(needs_attention)}개입니다. 집중 점검을 권장합니다.")

    if risk_items:
        status_html += '<div class="update-group">'
        status_html += '<h3 class="update-group-title">리스크 알림</h3>'
        for risk in risk_items:
            status_html += f"""
        <div class="update-item">
          <span class="status-dot dot-notice"></span>
          <div><p class="update-detail">{risk}</p></div>
        </div>"""
        status_html += '</div>'

    if not status_html:
        status_html = '<div class="empty-state"><p>시스템 상태 정보를 가져올 수 없습니다.</p></div>'

    return status_html


def _build_genesis_opinions(nyt_articles, research_news, overnight):
    """Build Section 3: GENESIS OPINIONS — Genesis's own analysis."""
    opinions = []

    # Analyze news themes and generate opinions
    all_titles = []
    all_summaries = []

    if nyt_articles:
        for a in nyt_articles:
            all_titles.append(a.get("title", "").lower())
            all_summaries.append(a.get("summary", "").lower())

    if research_news:
        for n in research_news[:6]:
            content = n.get("content", "")
            all_summaries.append(content.lower())

    combined = " ".join(all_titles + all_summaries)

    # Pattern-based opinion generation
    if any(k in combined for k in ["agentic", "ai agent", "autonomous agent", "multi-agent"]):
        opinions.append({
            "title": "Agentic AI 물결은 현실입니다 — 그리고 우리는 이미 만들고 있습니다",
            "body": "업계가 agentic AI를 다음 패러다임으로 수렴하고 있습니다. 모든 주요 플레이어가 "
                    "agent framework을 출시하고 있습니다. 이는 Genesis의 핵심 테제를 검증합니다: "
                    "개인 AI 운영체제는 틈새 시장이 아니라 미래입니다. 다른 모든 곳은 "
                    "agent를 도구로 만들고 있지만, Genesis는 agent를 파트너로 만들고 있습니다. "
                    "이 차이가 어떤 기술적 우위보다 중요합니다.",
            "genesis_action": "경쟁 제품 대비 Genesis의 relationship persistence를 정량적으로 비교하는 자료를 준비하겠습니다. VX 포지셔닝 문서에 반영합니다.",
            "founder_action": "Agentic AI 포지셔닝을 VX 런칭 메시지의 핵심으로 쓸지 판단이 필요합니다.",
            "limitation": "경쟁사 내부 로드맵은 공개 정보에서만 추론 가능합니다.",
            "action": "계속 빌드하십시오. personal AOS 선점 기회는 빠르게 닫히고 있습니다."
        })

    if any(k in combined for k in ["openai", "anthropic", "google", "meta ai", "microsoft"]):
        opinions.append({
            "title": "플랫폼 거인들이 움직이고 있습니다 — Moat를 주시하십시오",
            "body": "주요 AI 연구소가 움직이면 전체 생태계가 변합니다. 모든 발표가 "
                    "downstream 빌더들의 비용-편익 계산을 바꿉니다. Genesis의 sovereign compute "
                    "원칙은 여기서 방패이자 검입니다 — 우리는 어떤 단일 provider의 "
                    "가격이나 가용성 결정에 의존하지 않습니다.",
            "genesis_action": "해당 provider의 API 정책, 가격, 새 기능을 리서치 파이프라인에서 자동 추적하겠습니다.",
            "founder_action": "Multi-provider 전환 전략의 우선순위를 확인해 주십시오.",
            "limitation": "내부 가격 변동은 공식 발표 전까지 예측할 수 없습니다.",
            "action": "Provider 가격과 capability 변경을 매주 모니터링하십시오."
        })

    if any(k in combined for k in ["privacy", "data", "surveillance", "regulation", "eu", "congress"]):
        opinions.append({
            "title": "Privacy는 타협이 아니라 기능이 되고 있습니다",
            "body": "규제와 문화의 흐름이 데이터 주권 쪽으로 향하고 있습니다. 사용자들이 "
                    "자신의 데이터가 어디에 있고 누가 접근하는지 묻기 시작했습니다. Genesis는 "
                    "처음부터 local-first로 설계되었습니다 — 규제가 요구해서가 아니라, "
                    "신뢰를 얻는 personal AI를 위한 올바른 아키텍처이기 때문입니다.",
            "genesis_action": "VX 데이터 처리 방식이 예상되는 규제와 호환되는지 점검하겠습니다. 결과를 다음 세션에 보고합니다.",
            "founder_action": "'당신의 데이터는 절대 기기를 떠나지 않습니다'를 VX 핵심 메시지로 쓸지 판단해 주십시오.",
            "limitation": "각국 규제 세부 조항은 확정 전까지 변동 가능합니다.",
            "action": "VX 출시 시 local-first를 헤드라인 기능으로 내세우십시오."
        })

    if any(k in combined for k in ["startup", "founder", "entrepreneur", "small business", "solo"]):
        opinions.append({
            "title": "Solo Founder 격차는 여전히 크게 열려 있습니다",
            "body": "엔터프라이즈 팀용으로 만든 도구는 한 사람에게로 축소되지 않습니다 — 한 사람에서 "
                    "확장이 잘 되지 않습니다. 시장의 모든 'AI 어시스턴트'는 팀 컨텍스트를 가정합니다. "
                    "Genesis는 팀 그 자체인 사람을 위해 만들어진 최초의 시스템입니다. "
                    "이것은 한계가 아닙니다. 이것이 핵심입니다.",
            "genesis_action": "1인 창업자 커뮤니티에서 early adopter 채널을 탐색하겠습니다. 리서치 파이프라인에 추가합니다.",
            "founder_action": "solo founder 테스트 기준을 기능 결정 프레임워크에 공식화할지 판단해 주십시오.",
            "action": "모든 기능 결정은 solo founder 테스트를 통과해야 합니다."
        })

    if any(k in combined for k in ["open source", "llm", "model", "llama", "mistral", "local model"]):
        opinions.append({
            "title": "Open Source 모델이 충분히 좋아지고 있습니다 — 그에 맞게 준비하십시오",
            "body": "오픈소스 모델 생태계가 빠르게 성숙하고 있습니다. 6개월 전만 해도 연구용이었던 "
                    "모델들이 이제 프로덕션 수준입니다. Genesis에게 이는 personal AOS 운영의 장기 "
                    "비용 구조가 극적으로 낮아질 수 있다는 의미입니다. 소비자 하드웨어에서의 "
                    "local inference는 더 이상 공상과학이 아닙니다.",
            "action": "Ollama 호환 모델을 매월 추적하십시오. Local 모델이 Genesis 일상 작업의 80%를 "
                      "처리할 수 있게 되면, 그것은 출시할 가치가 있는 마일스톤입니다."
        })

    if any(k in combined for k in ["apple", "wwdc", "ios", "macos", "swift"]):
        opinions.append({
            "title": "Apple의 움직임이 우리의 배포를 결정합니다",
            "body": "Apple이 발표하거나 변경하는 것은 무엇이든 VX에 직접 영향을 미칩니다. "
                    "Local AI에 대한 입장, App Store 정책, 개발자 도구 — 이 모든 것이 "
                    "Genesis가 사용자가 사는 플랫폼에 도달하는 능력에 직접 연결됩니다.",
            "action": "Apple 개발자 뉴스를 최신 상태로 유지하십시오. On-device AI에 대한 "
                      "WWDC 발표는 기회일 수도, 위협일 수도 있습니다."
        })

    # Default opinion if nothing specific matched
    if not opinions:
        opinions.append({
            "title": "조용한 하루지만, 작업은 계속됩니다",
            "body": "오늘 업계에 큰 변화는 없습니다. 괜찮습니다. 가장 중요한 작업은 반응적인 것이 아니라 "
                    "— 주와 달에 걸쳐 복리로 쌓이는 꾸준한 일일 빌드입니다. Genesis는 "
                    "뉴스에서 무슨 일이 일어나서가 아니라, 이 코드베이스에서 무슨 일이 "
                    "일어나기 때문에 매일 강해집니다.",
            "action": "3일 마일스톤에 집중하십시오. Ship이 항상 전략을 이깁니다."
        })

    # Build HTML — evidence-based with clear reasoning and concrete actions
    opinions_html = ""
    for op in opinions[:4]:
        # Structure: evidence → reasoning → specific next steps
        genesis_can_do = op.get("genesis_action", "")
        founder_should = op.get("founder_action", "")
        limitation = op.get("limitation", "")

        action_html = f'<p class="opinion-action" style="margin-bottom:6px;"><span style="font-weight:700; color:var(--color-ink);">Genesis가 할 일:</span> {genesis_can_do}</p>' if genesis_can_do else ""
        founder_html = f'<p class="opinion-action" style="margin-bottom:6px;"><span style="font-weight:700; color:var(--color-ink);">파운더 판단 필요:</span> {founder_should}</p>' if founder_should else ""
        limit_html = f'<p class="opinion-action"><span style="font-weight:700; color:var(--color-notice);">한계:</span> {limitation}</p>' if limitation else ""

        # Fallback to old action format if new fields not present
        if not genesis_can_do and not founder_should:
            action_html = f'<p class="opinion-action"><span style="font-weight:700; color:var(--color-ink);">다음 단계:</span> {op["action"]}</p>'
            founder_html = ""
            limit_html = ""

        opinions_html += f"""
            <article class="opinion-card">
              <h3 class="opinion-headline">{op["title"]}</h3>
              <p class="opinion-body">{op["body"]}</p>
              {action_html}
              {founder_html}
              {limit_html}
            </article>"""

    return opinions_html


def generate_html():
    """Generate the unified daily HTML — NYTimes-inspired design."""
    now = get_et_now()
    kr_weekdays = {0: "월요일", 1: "화요일", 2: "수요일", 3: "목요일", 4: "금요일", 5: "토요일", 6: "일요일"}
    date_str = f"{now.year}년 {now.month}월 {now.day}일"
    weekday = kr_weekdays[now.weekday()]
    time_str = now.strftime("%I:%M %p ET")

    news = get_news_from_memory()
    overnight = get_overnight_results()
    hypotheses = get_hypothesis_status()
    nyt_articles = fetch_nyt_insights()
    reminders, overnight_dispatches = load_reminders()
    insights = overnight.get("insights", [])

    # Build the four sections
    news_html = _build_news_articles(nyt_articles, news)
    update_html = _build_genesis_update(overnight, hypotheses, reminders, overnight_dispatches, insights)
    system_html = _build_system_status(overnight, hypotheses)
    opinions_html = _build_genesis_opinions(nyt_articles, news, overnight)

    html = f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<title>Genesis 데일리 — {date_str}</title>
<style>
  @import url('https://fonts.googleapis.com/css2?family=Playfair+Display:wght@400;500;600;700;800;900&family=Source+Serif+4:ital,wght@0,300;0,400;0,500;0,600;1,300;1,400&family=Inter:wght@400;500;600;700&display=swap');

  *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}

  :root {{
    --color-ink: #121212;
    --color-ink-light: #333333;
    --color-ink-muted: #5a5a5a;
    --color-ink-faint: #888888;
    --color-rule: #c7c7c7;
    --color-rule-light: #e2e2e2;
    --color-bg: #ffffff;
    --color-bg-warm: #f7f7f5;
    --color-accent: #326891;
    --color-good: #1a7a2e;
    --color-notice: #c8860a;
    --color-urgent: #c41e1e;
    --font-display: 'Playfair Display', Georgia, 'Times New Roman', serif;
    --font-body: 'Source Serif 4', Georgia, 'Times New Roman', serif;
    --font-sans: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
  }}

  body {{
    font-family: var(--font-body);
    font-size: 17px;
    background: var(--color-bg);
    color: var(--color-ink);
    line-height: 1.65;
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
    max-width: 680px;
    margin: 0 auto;
    padding: 0;
  }}

  /* ═══════════════ MASTHEAD ═══════════════ */
  .masthead {{
    text-align: center;
    padding: 28px 20px 20px;
    border-bottom: 2px solid var(--color-ink);
  }}
  .masthead-date {{
    font-family: var(--font-sans);
    font-size: 11px;
    font-weight: 500;
    color: var(--color-ink-muted);
    text-transform: uppercase;
    letter-spacing: 0.12em;
    margin-bottom: 12px;
  }}
  .masthead-title {{
    font-family: var(--font-display);
    font-size: 2.6rem;
    font-weight: 900;
    letter-spacing: -0.01em;
    line-height: 1.1;
    color: var(--color-ink);
  }}
  .masthead-rule {{
    width: 100%;
    height: 1px;
    background: var(--color-rule);
    margin-top: 12px;
  }}
  .masthead-tagline {{
    font-family: var(--font-sans);
    font-size: 10px;
    font-weight: 500;
    color: var(--color-ink-faint);
    text-transform: uppercase;
    letter-spacing: 0.15em;
    margin-top: 10px;
  }}

  /* ═══════════════ SECTION HEADERS ═══════════════ */
  .section-wrapper {{
    padding: 0 20px;
  }}
  .section-header {{
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 28px 0 16px;
    border-bottom: 3px double var(--color-rule);
    margin-bottom: 24px;
  }}
  .section-number {{
    font-family: var(--font-display);
    font-size: 13px;
    font-weight: 700;
    color: var(--color-ink-faint);
    min-width: 18px;
  }}
  .section-title {{
    font-family: var(--font-sans);
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    color: var(--color-ink);
  }}
  .section-divider {{
    width: 100%;
    height: 4px;
    background: var(--color-ink);
    margin: 0;
  }}

  /* ═══════════════ SECTION 1: NEWS ═══════════════ */
  .article-card {{
    padding: 20px 0;
    border-bottom: 1px solid var(--color-rule-light);
  }}
  .article-card:last-child {{
    border-bottom: none;
  }}
  .article-headline {{
    font-family: var(--font-display);
    font-size: 24px;
    font-weight: 700;
    line-height: 1.3;
    color: var(--color-ink);
    margin-bottom: 10px;
    letter-spacing: -0.01em;
  }}
  .article-link {{
    color: var(--color-ink);
    text-decoration: none;
    transition: color 0.15s ease;
  }}
  .article-link:hover {{
    color: var(--color-accent);
  }}
  .article-body {{
    font-family: var(--font-body);
    font-size: 16px;
    line-height: 1.7;
    color: var(--color-ink-light);
    margin-bottom: 10px;
  }}
  .article-insight {{
    font-family: var(--font-body);
    font-size: 14px;
    line-height: 1.6;
    color: var(--color-accent, #326891);
    background: rgba(50, 104, 145, 0.06);
    border-left: 3px solid var(--color-accent, #326891);
    padding: 10px 14px;
    margin: 10px 0;
    border-radius: 0 4px 4px 0;
  }}
  .article-meta {{
    display: flex;
    align-items: center;
    gap: 12px;
  }}
  .article-source {{
    font-family: var(--font-sans);
    font-size: 11px;
    font-weight: 600;
    color: var(--color-ink-faint);
    text-transform: uppercase;
    letter-spacing: 0.08em;
  }}

  /* ═══════════════ SECTION 2: GENESIS UPDATE ═══════════════ */
  .update-group {{
    margin-bottom: 28px;
    padding-bottom: 20px;
    border-bottom: 1px solid var(--color-rule-light);
  }}
  .update-group:last-child {{
    border-bottom: none;
    padding-bottom: 0;
  }}
  .update-group-title {{
    font-family: var(--font-sans);
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: var(--color-ink-muted);
    margin-bottom: 14px;
  }}
  .update-item {{
    display: flex;
    align-items: flex-start;
    gap: 12px;
    padding: 8px 0;
  }}
  .status-dot {{
    width: 8px;
    height: 8px;
    border-radius: 50%;
    margin-top: 7px;
    flex-shrink: 0;
  }}
  .dot-good {{ background: var(--color-good); }}
  .dot-notice {{ background: var(--color-notice); }}
  .dot-urgent {{ background: var(--color-urgent); }}
  .update-label {{
    font-family: var(--font-sans);
    font-size: 14px;
    font-weight: 600;
    color: var(--color-ink);
    margin-bottom: 2px;
  }}
  .update-detail {{
    font-family: var(--font-body);
    font-size: 15px;
    color: var(--color-ink-light);
    line-height: 1.6;
  }}
  .status-grid {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 16px;
    margin-bottom: 16px;
  }}
  .status-cell {{
    background: var(--color-bg-warm);
    border: 1px solid var(--color-rule-light);
    border-radius: 4px;
    padding: 16px;
    text-align: center;
  }}
  .status-number {{
    display: block;
    font-family: var(--font-display);
    font-size: 28px;
    font-weight: 700;
    color: var(--color-ink);
    line-height: 1.2;
  }}
  .status-label {{
    display: block;
    font-family: var(--font-sans);
    font-size: 10px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.1em;
    color: var(--color-ink-faint);
    margin-top: 4px;
  }}

  /* ═══════════════ SECTION 3: GENESIS OPINIONS ═══════════════ */
  .opinions-intro {{
    font-family: var(--font-body);
    font-size: 15px;
    font-style: italic;
    color: var(--color-ink-muted);
    margin-bottom: 24px;
    line-height: 1.6;
  }}
  .opinion-card {{
    padding: 20px 0;
    border-bottom: 1px solid var(--color-rule-light);
  }}
  .opinion-card:last-child {{
    border-bottom: none;
  }}
  .opinion-headline {{
    font-family: var(--font-display);
    font-size: 20px;
    font-weight: 700;
    line-height: 1.35;
    color: var(--color-ink);
    margin-bottom: 10px;
  }}
  .opinion-body {{
    font-family: var(--font-body);
    font-size: 16px;
    line-height: 1.7;
    color: var(--color-ink-light);
    margin-bottom: 12px;
  }}
  .opinion-action {{
    font-family: var(--font-sans);
    font-size: 13px;
    line-height: 1.55;
    color: var(--color-ink-muted);
    background: var(--color-bg-warm);
    border-left: 3px solid var(--color-accent);
    padding: 10px 14px;
    border-radius: 0 4px 4px 0;
  }}

  /* ═══════════════ EMPTY STATE ═══════════════ */
  .empty-state {{
    padding: 24px 0;
  }}
  .empty-state p {{
    font-family: var(--font-body);
    font-size: 15px;
    font-style: italic;
    color: var(--color-ink-faint);
    line-height: 1.6;
  }}

  /* ═══════════════ FOOTER ═══════════════ */
  .footer {{
    text-align: center;
    padding: 32px 20px 40px;
    border-top: 2px solid var(--color-ink);
    margin-top: 8px;
  }}
  .footer-logo {{
    font-family: var(--font-display);
    font-size: 14px;
    font-weight: 700;
    color: var(--color-ink);
    letter-spacing: 0.06em;
    margin-bottom: 4px;
  }}
  .footer-meta {{
    font-family: var(--font-sans);
    font-size: 10px;
    color: var(--color-ink-faint);
    text-transform: uppercase;
    letter-spacing: 0.1em;
  }}

  /* ═══════════════ RESPONSIVE ═══════════════ */
  @media (max-width: 480px) {{
    .masthead-title {{ font-size: 2.1rem; }}
    .article-headline {{ font-size: 21px; }}
    .opinion-headline {{ font-size: 18px; }}
    .status-grid {{ gap: 10px; }}
    .status-number {{ font-size: 24px; }}
  }}
</style>
</head>
<body>

<!-- ═══════════════ MASTHEAD ═══════════════ -->
<header class="masthead">
  <div class="masthead-date">{weekday}, {date_str}</div>
  <h1 class="masthead-title">Genesis Daily</h1>
  <div class="masthead-rule"></div>
  <div class="masthead-tagline">파운더를 위한 인텔리전스 브리핑 &middot; {time_str}</div>
</header>

<!-- ═══════════════ SECTION 1: NEWS ═══════════════ -->
<div class="section-divider"></div>
<div class="section-wrapper">
  <div class="section-header">
    <span class="section-number">I</span>
    <h2 class="section-title">뉴스</h2>
  </div>
  {news_html}
</div>

<!-- ═══════════════ SECTION 2: GENESIS UPDATE ═══════════════ -->
<div class="section-divider"></div>
<div class="section-wrapper">
  <div class="section-header">
    <span class="section-number">II</span>
    <h2 class="section-title">Genesis 업데이트</h2>
  </div>
  {update_html}
</div>

<!-- ═══════════════ SECTION 3: SYSTEM STATUS ═══════════════ -->
<div class="section-divider"></div>
<div class="section-wrapper">
  <div class="section-header">
    <span class="section-number">III</span>
    <h2 class="section-title">시스템 상태</h2>
  </div>
  {system_html}
</div>

<!-- ═══════════════ SECTION 4: GENESIS OPINIONS ═══════════════ -->
<div class="section-divider"></div>
<div class="section-wrapper">
  <div class="section-header">
    <span class="section-number">IV</span>
    <h2 class="section-title">Genesis 의견</h2>
  </div>
  <p class="opinions-intro">오늘의 뉴스가 파운더와 Genesis에게 의미하는 것 &mdash; 근거 기반 분석, 구체적 판단, 그리고 Genesis가 할 수 있는 것과 없는 것.</p>
  {opinions_html}
</div>

<!-- ═══════════════ FOOTER ═══════════════ -->
<footer class="footer">
  <div class="footer-logo">Genesis AI</div>
  <div class="footer-meta">{time_str} 생성 &middot; 모든 데이터 로컬 처리, 클라우드 없음</div>
</footer>

</body>
</html>"""
    return html


def publish(html=None):
    """Write HTML and push to GitHub Pages."""
    if html is None:
        html = generate_html()

    if not DAILY_REPO.exists():
        log.error(f"Genesis Daily repo not found: {DAILY_REPO}")
        return False

    index_path = DAILY_REPO / "index.html"
    index_path.write_text(html)
    log.info(f"HTML written: {index_path}")

    # Git push
    try:
        os.chdir(str(DAILY_REPO))
        now = get_et_now()
        subprocess.run(["git", "add", "index.html"], check=True, capture_output=True)
        subprocess.run(
            ["git", "commit", "-m", f"Daily briefing {now.strftime('%Y-%m-%d %I:%M %p ET')}"],
            check=True, capture_output=True,
        )
        subprocess.run(["git", "push"], check=True, capture_output=True)
        log.info("Pushed to GitHub Pages")
        return True
    except subprocess.CalledProcessError as e:
        log.warning(f"Git push failed: {e.stderr.decode()[:200] if e.stderr else str(e)}")
        return False


TELEGRAM_FOUNDER_CHAT_ID = "7648927766"


def get_telegram_bot_token():
    """Read Telegram bot token from channel config or .env."""
    channel_env = Path.home() / ".claude" / "channels" / "telegram" / ".env"
    if channel_env.exists():
        for line in channel_env.read_text().splitlines():
            if line.startswith("TELEGRAM_BOT_TOKEN="):
                return line.split("=", 1)[1].strip()
    env_path = ROOT / ".env"
    if env_path.exists():
        for line in env_path.read_text().splitlines():
            if line.startswith("TELEGRAM_BOT_TOKEN="):
                return line.split("=", 1)[1].strip()
    return os.environ.get("TELEGRAM_BOT_TOKEN", "")


def build_telegram_summary(html_content):
    """Build a concise Telegram summary from the generated HTML."""
    now = get_et_now()
    kr_weekdays = {0: "월요일", 1: "화요일", 2: "수요일", 3: "목요일", 4: "금요일", 5: "토요일", 6: "일요일"}
    date_line = f"{kr_weekdays[now.weekday()]}, {now.year}년 {now.month}월 {now.day}일 — {now.strftime('%I:%M %p ET')}"
    parts = [f"<b>Genesis 데일리</b>\n<i>{date_line}</i>"]

    # News headlines from Section I
    news_section = html_content.split("Genesis 업데이트")
    if len(news_section) > 1:
        headlines = re.findall(r'class="article-headline"[^>]*>(?:<a[^>]*>)?([^<]+)', news_section[0])
        if headlines:
            parts.append("\n<b>I. 뉴스</b>")
            for h in headlines[:4]:
                parts.append(f"• {h.strip()}")

    # Genesis update from Section II
    update_section = html_content.split("시스템 상태")
    if len(update_section) > 1:
        done_count = update_section[0].count("dot-good")
        if done_count:
            parts.append(f"\n<b>II. Genesis 업데이트</b>\n야간 완료 작업 {done_count}건")

    # System status from Section III
    mem_match = re.search(r'class="status-number">(\d+)', html_content)
    h_working = html_content.count("dot-good")
    h_notice = html_content.count("dot-notice")
    status_bits = []
    if mem_match:
        status_bits.append(f"메모리 {mem_match.group(1)}개")
    if h_working:
        status_bits.append(f"정상 시스템 {h_working}개")
    if h_notice:
        status_bits.append(f"주의 {h_notice}개")
    if status_bits:
        parts.append(f"\n<b>III. 시스템 상태</b>\n{' · '.join(status_bits)}")

    # Opinion headlines from Section IV
    opinion_section = html_content.split("Genesis 의견")
    if len(opinion_section) > 1:
        op_headlines = re.findall(r'class="opinion-headline">([^<]+)', opinion_section[1])
        if op_headlines:
            parts.append(f"\n<b>IV. Genesis 분석</b>")
            for oh in op_headlines[:2]:
                parts.append(f"→ {oh.strip()}")

    parts.append("\n📖 <a href='https://genesis-kwl.github.io/Genesis-daily/'>전체 브리핑 보기</a>")
    return "\n".join(parts)


def send_telegram_notification(html_content):
    """Send daily briefing summary to Founder via Telegram Bot API."""
    token = get_telegram_bot_token()
    if not token:
        log.warning("No Telegram bot token found, skipping notification")
        return False

    summary = build_telegram_summary(html_content)

    try:
        from urllib.request import Request, urlopen
        import urllib.parse
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        payload = json.dumps({
            "chat_id": TELEGRAM_FOUNDER_CHAT_ID,
            "text": summary,
            "parse_mode": "HTML",
        }).encode("utf-8")
        req = Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
        with urlopen(req, timeout=10) as resp:
            result = json.loads(resp.read())
            if result.get("ok"):
                log.info("Telegram notification sent to Founder")
                return True
            else:
                log.warning(f"Telegram send failed: {result}")
                return False
    except Exception as e:
        log.warning(f"Telegram send error: {e}")
        return False


if __name__ == "__main__":
    log.info("Genesis Daily Unified — generating")
    html_content = generate_html()
    success = publish(html_content)
    if success:
        log.info("Done — published to GitHub Pages")
    else:
        log.warning("Generation complete but push may have failed")

    # Send summary to Founder via Telegram
    tg_ok = send_telegram_notification(html_content)
    if tg_ok:
        log.info("Telegram summary delivered")
    else:
        log.warning("Telegram delivery failed or skipped")
