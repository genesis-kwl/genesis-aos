"""Section I: 뉴스 — NYTimes + research pipeline articles, Korean storytelling."""

import re
import sqlite3

from .utils import MEMORY_DB, get_et_now, extract_brands

# Regex: a sentence that is predominantly ASCII/English (>60% ASCII letters)
_EN_SENTENCE_RE = re.compile(r'(?<![가-힣])[A-Z][^.!?]*[.!?]')


def _wrap_english_fragments(text: str) -> str:
    """Detect standalone English sentences in body text and wrap with Korean context.

    Brand names (OpenAI, Google, etc.) inside Korean sentences are fine.
    Only targets full English sentences that appear to be raw copy-paste.
    """
    def _is_english_sentence(s: str) -> bool:
        s = s.strip()
        if len(s) < 15:
            return False
        ascii_letters = sum(1 for c in s if c.isascii() and c.isalpha())
        total_letters = sum(1 for c in s if c.isalpha())
        if total_letters == 0:
            return False
        return (ascii_letters / total_letters) > 0.6

    # Split into sentences (Korean + English mixed)
    parts = re.split(r'(?<=[.!?])\s+', text)
    result = []
    for part in parts:
        if _is_english_sentence(part):
            # Wrap English sentence with Korean context instead of including raw
            clean = part.rstrip('.!? ')
            result.append(f"해외 보도에 따르면 \"{clean}\"으로 전해졌습니다.")
        else:
            result.append(part)
    return " ".join(result)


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


def _extract_topic_core(title: str, summary: str) -> dict:
    """Extract the core subject, action, and object from article text for Korean rendering."""
    text = f"{title} {summary}".lower()
    brands = extract_brands(text)
    brand_str = ", ".join(brands) if brands else ""

    # Detect primary action verb from title
    title_lower = title.lower()
    action = "발표"  # default
    action_map = [
        (["launch", "release", "unveil", "introduce", "roll out"], "출시"),
        (["acquir", "buy", "merger", "merge"], "인수"),
        (["shut", "clos", "discontinu", "kill", "wind down", "end of"], "종료"),
        (["ban", "block", "restrict", "limit"], "규제"),
        (["invest", "fund", "raise", "valued at"], "투자"),
        (["partner", "collaborat", "team up", "join"], "제휴"),
        (["sue", "lawsuit", "antitrust", "fine", "penalty"], "법적 분쟁"),
        (["warn", "concern", "risk", "danger", "threat"], "경고"),
        (["plan", "prepar", "explor", "consider"], "검토"),
        (["expand", "grow", "scale", "enter"], "확장"),
        (["cut", "layoff", "lay off", "fire", "restructur"], "구조조정"),
        (["test", "experiment", "pilot", "trial"], "테스트"),
        (["open source", "open-source"], "오픈소스 공개"),
        (["update", "upgrade", "improv"], "업데이트"),
    ]
    for keywords, kr_action in action_map:
        if any(k in title_lower for k in keywords):
            action = kr_action
            break

    # Detect domain/object
    domain = ""
    domain_map = [
        (["ai agent", "agentic", "autonomous agent", "multi-agent"], "에이전트 AI"),
        (["video generat", "text to video", "text-to-video", "sora"], "AI 비디오 생성"),
        (["search", "search engine"], "검색"),
        (["self-driving", "autonomous vehicl", "robotaxi"], "자율주행"),
        (["robot", "humanoid"], "로보틱스"),
        (["chip", "semiconductor", "gpu", "tpu", "neural engine"], "AI 반도체"),
        (["health", "medical", "diagnos", "drug", "biotech"], "AI 헬스케어"),
        (["education", "tutor", "learning"], "AI 교육"),
        (["fintech", "banking", "payment", "crypto", "bitcoin"], "핀테크"),
        (["cloud", "aws", "azure", "gcp"], "클라우드"),
        (["personal ai", "companion", "on-device", "local ai", "edge ai"], "개인 AI"),
        (["privacy", "data protection", "surveillance", "encryption"], "데이터 프라이버시"),
        (["open source", "llm", "large language model", "llama", "mistral"], "오픈소스 모델"),
        (["regulation", "policy", "congress", "eu ai act", "compliance"], "AI 규제"),
        (["small business", "workflow", "automation", "smb"], "AI 워크플로우"),
        (["developer", "api", "sdk", "platform"], "개발자 플랫폼"),
        (["image generat", "diffusion", "dall-e", "midjourney", "stable diffusion"], "AI 이미지 생성"),
        (["voice", "speech", "audio", "music", "tts"], "AI 오디오"),
        (["code", "copilot", "coding assistant", "ide"], "AI 코딩"),
    ]
    for keywords, kr_domain in domain_map:
        if any(k in text for k in keywords):
            domain = kr_domain
            break

    return {"brands": brands, "brand_str": brand_str, "action": action, "domain": domain, "text": text}


def _translate_headline_to_korean(title: str, summary: str) -> str:
    """Convert English headline into a concise Korean headline.

    Brand names and product names are kept as proper nouns.
    The headline captures WHO did WHAT (with product name if present) — no trailing commentary.
    """
    info = _extract_topic_core(title, summary)
    brand_str = info["brand_str"]
    action = info["action"]
    domain = info["domain"]

    # Extract specific product/service names from title to keep headlines article-specific
    product_names = []
    product_patterns = [
        "Sora", "GPT", "ChatGPT", "Gemini", "Copilot", "Claude", "Llama", "Mistral",
        "DALL-E", "Midjourney", "Stable Diffusion", "Alexa", "Siri", "Bard", "Grok",
        "Firefly", "Whisper", "Codex", "DeepSeek", "Phi", "Opus", "Sonnet", "Haiku",
        "Vision Pro", "Neuralink", "Waymo", "Cruise", "Perplexity", "Arc",
    ]
    for pn in product_patterns:
        if pn.lower() in title.lower() and pn.lower() not in (b.lower() for b in info["brands"]):
            product_names.append(pn)

    product_str = ", ".join(product_names[:2])  # max 2 product names

    # Build subject
    subj = brand_str if brand_str else ("기술 업계" if not domain else "")

    # Action verb suffix for natural Korean
    action_suffix_map = {
        "출시": "출시", "인수": "인수", "종료": "서비스 종료", "규제": "규제 발표",
        "투자": "투자 발표", "제휴": "전략적 제휴", "법적 분쟁": "법적 분쟁",
        "경고": "관련 경고", "검토": "검토 착수", "확장": "사업 확장",
        "구조조정": "구조조정", "테스트": "테스트 시작", "오픈소스 공개": "오픈소스 공개",
        "업데이트": "주요 업데이트", "발표": "새 발표",
    }
    verb = action_suffix_map.get(action, action)

    # Compose headline: concise, specific, no trailing commentary
    if subj and product_str and domain:
        return f"{subj}, {domain}기 {product_str} {verb}"
    elif subj and product_str:
        return f"{subj}, {product_str} {verb}"
    elif subj and domain:
        return f"{subj}, {domain} {verb}"
    elif subj:
        return f"{subj}, {verb} 결정"
    elif domain:
        return f"{domain} 분야 {verb}"
    else:
        return f"기술 업계 {verb} 소식"


def _build_story_summary(title: str, summary: str, insight: str) -> str:
    """Build a 3-5 sentence Korean storytelling summary based on the ACTUAL article content.

    Structure: 무슨 일이 있었는지 (article-specific) → 왜 중요한지 → Genesis에게 어떤 의미인지.
    ALL output is Korean. Brand names kept as proper nouns. No English copy-paste.
    """
    info = _extract_topic_core(title, summary)
    brand_str = info["brand_str"]
    action = info["action"]
    domain = info["domain"]
    text = info["text"]
    sentences = []

    # ── Sentence 1: What happened (article-specific, not generic) ──
    subj = brand_str if brand_str else "업계"
    if domain:
        action_verb_map = {
            "출시": "새로운 서비스를 출시했습니다",
            "인수": "인수를 진행했습니다",
            "종료": "서비스 종료를 발표했습니다",
            "규제": "에 대한 규제 조치가 발표되었습니다",
            "투자": "에 대규모 투자가 이루어졌습니다",
            "제휴": "와(과) 전략적 제휴를 맺었습니다",
            "법적 분쟁": "이(가) 법적 분쟁에 직면했습니다",
            "경고": "에 대한 우려가 제기되었습니다",
            "검토": "에 대한 새로운 계획을 검토 중입니다",
            "확장": "이(가) 사업 영역을 확장합니다",
            "구조조정": "이(가) 구조조정을 단행했습니다",
            "테스트": "에서 새로운 테스트를 시작했습니다",
            "오픈소스 공개": "이(가) 기술을 오픈소스로 공개했습니다",
            "업데이트": "에서 주요 업데이트를 발표했습니다",
            "발표": "에서 주목할 만한 발표가 있었습니다",
        }
        verb = action_verb_map.get(action, "에서 주목할 만한 움직임이 있었습니다")

        # For actions that attach to subject vs domain
        if action in ("규제", "투자", "경고"):
            sentences.append(f"{domain} 분야{verb}")
        else:
            sentences.append(f"{subj}이(가) {domain} 분야{verb.lstrip('이(가) ')}" if brand_str else f"{domain} 분야{verb}")
    else:
        sentences.append(f"{subj}에서 주목할 만한 변화가 발생했습니다.")

    # ── Sentence 2: Context — why this matters (domain-specific) ──
    context_map = {
        "에이전트 AI": "에이전트 AI가 실험 단계를 넘어 실제 산업에 배포되기 시작하면서, 자율 시스템의 설계와 신뢰성이 핵심 과제로 떠오르고 있습니다.",
        "AI 비디오 생성": "AI 비디오 생성 기술은 콘텐츠 산업의 비용 구조와 창작 방식을 근본적으로 변화시키고 있습니다.",
        "개인 AI": "개인화된 AI에 대한 시장의 관심이 급증하면서, 사용자의 데이터 주권과 맥락 이해가 차별화 요소로 부상하고 있습니다.",
        "데이터 프라이버시": "데이터 프라이버시에 대한 사회적·법적 요구가 강화되면서, 로컬 퍼스트 아키텍처의 전략적 가치가 높아지고 있습니다.",
        "오픈소스 모델": "오픈소스 모델의 성능이 빠르게 향상되면서 특정 제공자에 대한 의존도를 줄일 수 있는 실질적 대안이 형성되고 있습니다.",
        "AI 규제": "규제 환경이 빠르게 변화하고 있으며, 이는 제품 출시 전략과 컴플라이언스 설계에 직접적인 영향을 미칩니다.",
        "AI 워크플로우": "중소기업의 AI 워크플로우 도입이 가속화되면서, 실용적이고 접근 가능한 자동화 솔루션에 대한 수요가 폭발적으로 증가하고 있습니다.",
        "개발자 플랫폼": "플랫폼 생태계의 변화는 개발 도구, API 접근성, 배포 전략에 연쇄적인 영향을 미칩니다.",
        "클라우드": "클라우드 인프라의 변화는 AI 서비스의 비용 구조와 확장성에 직접적 영향을 줍니다.",
        "AI 반도체": "AI 전용 칩의 발전은 추론 속도와 비용 효율성을 결정짓는 핵심 변수입니다.",
        "AI 헬스케어": "AI 헬스케어는 규제 장벽이 높지만, 돌파 시 막대한 사회적·경제적 가치를 창출할 수 있는 영역입니다.",
        "핀테크": "핀테크 분야의 AI 도입은 금융 접근성과 비용 효율성의 새 기준을 만들고 있습니다.",
        "AI 코딩": "AI 코딩 도구의 진화는 개발 생산성의 패러다임을 바꾸고 있으며, 소규모 팀의 역량을 극대화합니다.",
        "검색": "AI 기반 검색의 변화는 정보 접근 방식과 콘텐츠 유통 구조를 근본적으로 재편하고 있습니다.",
        "로보틱스": "로보틱스와 AI의 결합은 물리적 세계에서의 자동화를 현실로 만들고 있습니다.",
        "자율주행": "자율주행 기술의 진전은 모빌리티 산업의 판도를 바꾸는 장기 트렌드입니다.",
        "AI 이미지 생성": "AI 이미지 생성 기술의 발전은 디자인과 콘텐츠 제작의 진입 장벽을 크게 낮추고 있습니다.",
        "AI 오디오": "AI 오디오 기술은 음성 인터페이스와 콘텐츠 제작의 새로운 가능성을 열고 있습니다.",
    }
    if domain and domain in context_map:
        sentences.append(context_map[domain])
    elif brand_str:
        sentences.append(f"{brand_str}의 이번 행보는 관련 생태계 전체에 연쇄적인 영향을 미칠 수 있습니다.")
    else:
        sentences.append("이 변화는 기술 산업의 구조적 흐름을 반영하며, 향후 전략 수립에 참고할 필요가 있습니다.")

    # ── Sentence 3: Connecting to broader picture (action-specific) ──
    if action in ("종료", "구조조정"):
        sentences.append("시장에서 퇴장하는 플레이어가 생기면, 그 빈자리를 누가 채우느냐가 다음 경쟁의 핵심이 됩니다.")
    elif action in ("출시", "오픈소스 공개", "업데이트"):
        sentences.append("새로운 도구와 서비스가 등장할 때마다, 기존 워크플로우에 어떤 변화를 가져올 수 있는지 빠르게 평가해야 합니다.")
    elif action in ("인수", "제휴"):
        sentences.append("기업 간 합종연횡은 경쟁 구도를 재편하며, 독립 개발자와 소규모 팀에게 새로운 기회와 리스크를 동시에 만듭니다.")
    elif action in ("규제", "법적 분쟁"):
        sentences.append("규제와 법적 판단은 산업의 방향을 결정짓는 변곡점이 될 수 있으며, 사전 대비가 핵심 경쟁력이 됩니다.")
    elif action in ("투자",):
        sentences.append("대규모 자금이 특정 분야에 집중되면, 그 분야의 성장 속도와 경쟁 강도가 급격히 달라집니다.")
    else:
        sentences.append("기술 생태계의 각 움직임은 연결되어 있으며, 개별 사건 너머의 흐름을 읽는 것이 중요합니다.")

    return " ".join(sentences)


def _build_genesis_insight(title: str, summary: str) -> str:
    """Generate Genesis 관점 insight that matches the ACTUAL article topic.

    Uses _extract_topic_core to identify article specifics, then generates
    an insight connecting the specific article topic to Genesis strategy.
    """
    info = _extract_topic_core(title, summary)
    brand_str = info["brand_str"]
    action = info["action"]
    domain = info["domain"]

    # Domain-specific insights that reference the actual article content
    domain_insights = {
        "에이전트 AI": (
            f"Genesis 관점: {'이번 ' + brand_str + '의 ' + action + ' 소식은' if brand_str else '에이전트 AI ' + action + ' 소식은'} "
            "Genesis의 핵심 차별화 — 도구가 아닌 파트너로서의 AI — 와 직접 연결됩니다. "
            "다음 액션: 경쟁 제품 대비 Genesis의 관계 지속성과 맥락 이해를 정량적으로 비교하십시오."),
        "AI 비디오 생성": (
            f"Genesis 관점: {'이번 ' + brand_str + '의 ' + action + '은' if brand_str else 'AI 비디오 ' + action + '은'} "
            "콘텐츠 생성 시장의 방향성을 보여줍니다. "
            "다음 액션: VX 워크플로우에 비디오 생성 통합이 필요한 시점을 로드맵에 표시하십시오."),
        "개인 AI": (
            f"Genesis 관점: {'이번 ' + brand_str + '의 ' + action + '은' if brand_str else '개인 AI 분야의 이 움직임은'} "
            "Genesis의 주권 컴퓨팅 원칙이 시장 트렌드와 정확히 맞아떨어짐을 확인해 줍니다. "
            "다음 액션: VX의 로컬 퍼스트 아키텍처를 핵심 마케팅 메시지로 강화하십시오."),
        "데이터 프라이버시": (
            f"Genesis 관점: {'이번 ' + brand_str + ' 관련' if brand_str else '이번'} 프라이버시 {action} 소식은 "
            "'당신의 데이터는 당신의 기기에만 존재합니다' 메시지의 가치를 높여줍니다. "
            "다음 액션: VX 온보딩 플로우에 데이터 주권 메시지를 더 명확히 표현하십시오."),
        "오픈소스 모델": (
            f"Genesis 관점: {'이번 ' + brand_str + '의 ' + action + '은' if brand_str else '오픈소스 모델 ' + action + '은'} "
            "Genesis의 제공자 다양화 전략에 새로운 기회입니다. "
            "다음 액션: 해당 모델의 벤치마크를 확인하고 Genesis 워크플로우에서의 대체 가능성을 평가하십시오."),
        "AI 규제": (
            f"Genesis 관점: {'이번 ' + brand_str + ' 관련' if brand_str else '이번'} 규제 {action}은 "
            "VX의 데이터 처리 방식이 향후 규제와 호환되는지 점검할 계기입니다. "
            "다음 액션: 컴플라이언스를 설계에 미리 내장하고 규제 변화 모니터링을 자동화하십시오."),
        "AI 워크플로우": (
            f"Genesis 관점: {'이번 ' + brand_str + '의 ' + action + '은' if brand_str else 'AI 워크플로우 ' + action + '은'} "
            "소상공인 AI 워크플로우 이니셔티브(리소스 70%)의 시장 타이밍이 정확함을 확인해 줍니다. "
            "다음 액션: 구체적인 소상공인 활용 사례를 이 흐름에 맞춰 검증하십시오."),
        "개발자 플랫폼": (
            f"Genesis 관점: {'이번 ' + brand_str + '의 플랫폼 ' + action + '은' if brand_str else '개발자 플랫폼 ' + action + '은'} "
            "Genesis 아키텍처와 VX 배포 전략에 영향을 줄 수 있습니다. "
            "다음 액션: API 변경사항과 새로운 기능을 확인하고 개발 계획에 반영하십시오."),
        "클라우드": (
            f"Genesis 관점: {'이번 ' + brand_str + '의 ' + action + '은' if brand_str else '클라우드 ' + action + '은'} "
            "Genesis의 로컬 퍼스트 + 클라우드 확장 아키텍처에 비용/성능 영향을 줄 수 있습니다. "
            "다음 액션: 관련 가격/정책 변동이 Genesis 인프라에 미치는 영향을 평가하십시오."),
        "AI 반도체": (
            f"Genesis 관점: {'이번 ' + brand_str + '의 ' + action + '은' if brand_str else 'AI 반도체 ' + action + '은'} "
            "로컬 AI 실행 성능의 상한선을 변화시킬 수 있습니다. "
            "다음 액션: 해당 칩의 로컬 추론 벤치마크를 추적하고 Genesis 하드웨어 요구사항을 업데이트하십시오."),
        "AI 헬스케어": (
            f"Genesis 관점: {'이번 ' + brand_str + '의 ' + action + '은' if brand_str else 'AI 헬스케어 ' + action + '은'} "
            "개인 AI가 건강 관리 영역으로 확장될 가능성을 보여줍니다. "
            "다음 액션: Genesis 컴패니언 제품의 장기 로드맵에서 건강 데이터 통합 가능성을 기록하십시오."),
        "AI 코딩": (
            f"Genesis 관점: {'이번 ' + brand_str + '의 ' + action + '은' if brand_str else 'AI 코딩 도구 ' + action + '은'} "
            "Genesis 자체 개발 효율성에 직접 영향을 줍니다. "
            "다음 액션: 해당 도구가 Genesis 개발 워크플로우에 통합 가능한지 평가하십시오."),
        "검색": (
            f"Genesis 관점: {'이번 ' + brand_str + '의 ' + action + '은' if brand_str else 'AI 검색 ' + action + '은'} "
            "Genesis의 지식 관리 아키텍처에 시사점을 줍니다. "
            "다음 액션: Genesis 메모리 시스템이 이 흐름에 맞춰 진화할 필요가 있는지 점검하십시오."),
        "핀테크": (
            f"Genesis 관점: {'이번 ' + brand_str + '의 ' + action + '은' if brand_str else '핀테크 ' + action + '은'} "
            "소상공인 고객의 재무 워크플로우 자동화 니즈와 직접 연결됩니다. "
            "다음 액션: AI 워크플로우 이니셔티브에 재무 관리 자동화 유스케이스를 추가 검토하십시오."),
        "로보틱스": (
            f"Genesis 관점: {'이번 ' + brand_str + '의 ' + action + '은' if brand_str else '로보틱스 ' + action + '은'} "
            "AI 에이전트가 물리적 세계로 확장되는 트렌드를 보여줍니다. "
            "다음 액션: 장기 비전에서 Genesis 에이전트 프레임워크의 물리적 인터페이스 확장 가능성을 기록하십시오."),
        "자율주행": (
            f"Genesis 관점: {'이번 ' + brand_str + '의 ' + action + '은' if brand_str else '자율주행 ' + action + '은'} "
            "AI 안전성과 규제 대응의 선례를 만들고 있습니다. "
            "다음 액션: 안전성 프레임워크 측면에서 Genesis에 적용 가능한 원칙이 있는지 검토하십시오."),
        "AI 이미지 생성": (
            f"Genesis 관점: {'이번 ' + brand_str + '의 ' + action + '은' if brand_str else 'AI 이미지 생성 ' + action + '은'} "
            "Genesis 사용자의 콘텐츠 제작 워크플로우에 통합할 수 있는 기회입니다. "
            "다음 액션: VX 워크플로우에서 이미지 생성 통합의 우선순위를 평가하십시오."),
        "AI 오디오": (
            f"Genesis 관점: {'이번 ' + brand_str + '의 ' + action + '은' if brand_str else 'AI 오디오 ' + action + '은'} "
            "Genesis의 대화형 경험을 한 단계 높일 수 있습니다. "
            "다음 액션: Genesis 컴패니언 제품에서 음성 인터랙션의 타이밍과 우선순위를 검토하십시오."),
    }

    if domain and domain in domain_insights:
        return domain_insights[domain]

    # Fallback: still article-specific using brand and action
    if brand_str:
        return (f"Genesis 관점: {brand_str}의 이번 {action} 소식은 Genesis 로드맵에 영향을 줄 수 있는 신호입니다. "
                f"다음 액션: {brand_str}의 전략 변화가 Genesis 아키텍처와 제품 방향에 미치는 영향을 주간 리뷰에서 평가하십시오.")

    return (f"Genesis 관점: 이번 {action} 소식은 기술 산업의 구조적 변화를 반영합니다. "
            "다음 액션: 이 흐름이 Genesis 로드맵의 우선순위에 영향을 주는지 주간 리뷰에서 검토하십시오.")


def build_news_html(nyt_articles, research_news):
    """Build Section I: 뉴스 — all Korean storytelling, no raw English."""
    articles_html = ""

    # NYTimes articles
    if nyt_articles:
        for a in nyt_articles:
            title = a.get("title", "제목 없음")
            summary = a.get("summary", "")
            url = a.get("url", "")
            insight = a.get("insight", "")

            kr_headline = _translate_headline_to_korean(title, summary)
            story_text = _wrap_english_fragments(_build_story_summary(title, summary, insight))
            genesis_insight = _build_genesis_insight(title, summary)

            link_el = f' <a href="{url}" class="article-link" style="font-size:12px; font-family:var(--font-sans); color:var(--color-accent);">원문 보기</a>' if url else ""

            articles_html += f"""
            <article class="article-card">
              <h3 class="article-headline">{kr_headline}</h3>
              <p class="article-body">{story_text}</p>
              <div class="article-insight">{genesis_insight}</div>
              <div class="article-meta">
                <span class="article-source">뉴욕타임스 기술</span>{link_el}
              </div>
            </article>"""

    # Research pipeline articles
    if research_news:
        for n in research_news[:6]:
            content = n.get("content", "")
            lines = content.split("\n")
            title = lines[0].strip() if lines else content[:80]
            summary = " ".join(lines[1:]).strip() if len(lines) > 1 else ""
            source = n.get("source", "리서치 파이프라인")

            if not summary:
                continue

            import re as _re
            title = _re.sub(r'^\[.*?\]\s*', '', title).strip()

            text_check = f"{title} {summary}".lower()
            skip_keywords = ["shootout", "benchmark results", "fps comparison", "compilation flag"]
            if any(sk in text_check for sk in skip_keywords) and not any(
                rk in text_check for rk in ["genesis", "personal ai", "agentic", "local ai", "sovereign"]
            ):
                continue

            kr_headline = _translate_headline_to_korean(title, summary)
            story_text = _wrap_english_fragments(_build_story_summary(title, summary, ""))
            genesis_insight = _build_genesis_insight(title, summary)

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
