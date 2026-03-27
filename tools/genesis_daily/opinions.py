"""Genesis Daily — Section 3: Genesis 의견 모듈."""


def build_opinions_html(nyt_articles, research_news, overnight=None):
    """Section 3: Genesis 의견 — 근거 기반 분석.

    Args:
        nyt_articles: NYT 기사 딕셔너리 리스트 ('title', 'summary' 키 포함).
        research_news: 리서치 뉴스 딕셔너리 리스트 ('content' 키 포함).
        overnight: 야간 데이터 (향후 사용 예정).

    Returns:
        의견 카드 HTML 문자열.
    """
    opinions = []

    # 뉴스 테마 분석 및 의견 생성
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

    # 패턴 기반 의견 생성
    if any(k in combined for k in ["agentic", "ai agent", "autonomous agent", "multi-agent"]):
        opinions.append({
            "title": "에이전트 AI 물결은 현실입니다 — 그리고 우리는 이미 만들고 있습니다",
            "body": "업계가 에이전트 AI를 다음 패러다임으로 수렴하고 있습니다. 모든 주요 플레이어가 "
                    "에이전트 프레임워크를 출시하고 있습니다. 이는 Genesis의 핵심 테제를 검증합니다: "
                    "개인 AI 운영체제는 틈새 시장이 아니라 미래입니다. 다른 모든 곳은 "
                    "에이전트를 도구로 만들고 있지만, Genesis는 에이전트를 파트너로 만들고 있습니다. "
                    "이 차이가 어떤 기술적 우위보다 중요합니다.",
            "genesis_action": "경쟁 제품 대비 Genesis의 관계 지속성을 정량적으로 비교하는 자료를 준비하겠습니다. VX 포지셔닝 문서에 반영합니다.",
            "founder_action": "에이전트 AI 포지셔닝을 VX 런칭 메시지의 핵심으로 쓸지 판단이 필요합니다.",
            "limitation": "경쟁사 내부 로드맵은 공개 정보에서만 추론 가능합니다.",
            "action": "계속 빌드하십시오. 개인 AOS 선점 기회는 빠르게 닫히고 있습니다."
        })

    if any(k in combined for k in ["openai", "anthropic", "google", "meta ai", "microsoft"]):
        opinions.append({
            "title": "플랫폼 거인들이 움직이고 있습니다 — 경쟁 해자를 주시하십시오",
            "body": "주요 AI 연구소가 움직이면 전체 생태계가 변합니다. 모든 발표가 "
                    "하위 생태계 빌더들의 비용-편익 계산을 바꿉니다. Genesis의 주권 컴퓨팅 "
                    "원칙은 여기서 방패이자 검입니다 — 우리는 어떤 단일 제공자의 "
                    "가격이나 가용성 결정에 의존하지 않습니다.",
            "genesis_action": "해당 제공자의 API 정책, 가격, 새 기능을 리서치 파이프라인에서 자동 추적하겠습니다.",
            "founder_action": "다중 제공자 전환 전략의 우선순위를 확인해 주십시오.",
            "limitation": "내부 가격 변동은 공식 발표 전까지 예측할 수 없습니다.",
            "action": "제공자 가격과 기능 변경을 매주 모니터링하십시오."
        })

    if any(k in combined for k in ["privacy", "data", "surveillance", "regulation", "eu", "congress"]):
        opinions.append({
            "title": "프라이버시는 타협이 아니라 기능이 되고 있습니다",
            "body": "규제와 문화의 흐름이 데이터 주권 쪽으로 향하고 있습니다. 사용자들이 "
                    "자신의 데이터가 어디에 있고 누가 접근하는지 묻기 시작했습니다. Genesis는 "
                    "처음부터 로컬 우선으로 설계되었습니다 — 규제가 요구해서가 아니라, "
                    "신뢰를 얻는 개인 AI를 위한 올바른 아키텍처이기 때문입니다.",
            "genesis_action": "VX 데이터 처리 방식이 예상되는 규제와 호환되는지 점검하겠습니다. 결과를 다음 세션에 보고합니다.",
            "founder_action": "'당신의 데이터는 절대 기기를 떠나지 않습니다'를 VX 핵심 메시지로 쓸지 판단해 주십시오.",
            "limitation": "각국 규제 세부 조항은 확정 전까지 변동 가능합니다.",
            "action": "VX 출시 시 로컬 우선을 헤드라인 기능으로 내세우십시오."
        })

    if any(k in combined for k in ["startup", "founder", "entrepreneur", "small business", "solo"]):
        opinions.append({
            "title": "1인 창업자 격차는 여전히 크게 열려 있습니다",
            "body": "엔터프라이즈 팀용으로 만든 도구는 한 사람에게로 축소되지 않습니다 — 한 사람에서 "
                    "확장이 잘 되지 않습니다. 시장의 모든 'AI 어시스턴트'는 팀 컨텍스트를 가정합니다. "
                    "Genesis는 팀 그 자체인 사람을 위해 만들어진 최초의 시스템입니다. "
                    "이것은 한계가 아닙니다. 이것이 핵심입니다.",
            "genesis_action": "1인 창업자 커뮤니티에서 얼리 어답터 채널을 탐색하겠습니다. 리서치 파이프라인에 추가합니다.",
            "founder_action": "1인 창업자 테스트 기준을 기능 결정 프레임워크에 공식화할지 판단해 주십시오.",
            "action": "모든 기능 결정은 1인 창업자 테스트를 통과해야 합니다."
        })

    if any(k in combined for k in ["open source", "llm", "model", "llama", "mistral", "local model"]):
        opinions.append({
            "title": "오픈소스 모델이 충분히 좋아지고 있습니다 — 그에 맞게 준비하십시오",
            "body": "오픈소스 모델 생태계가 빠르게 성숙하고 있습니다. 6개월 전만 해도 연구용이었던 "
                    "모델들이 이제 프로덕션 수준입니다. Genesis에게 이는 개인 AOS 운영의 장기 "
                    "비용 구조가 극적으로 낮아질 수 있다는 의미입니다. 소비자 하드웨어에서의 "
                    "로컬 추론은 더 이상 공상과학이 아닙니다.",
            "action": "Ollama 호환 모델을 매월 추적하십시오. 로컬 모델이 Genesis 일상 작업의 80%를 "
                      "처리할 수 있게 되면, 그것은 출시할 가치가 있는 마일스톤입니다."
        })

    if any(k in combined for k in ["apple", "wwdc", "ios", "macos", "swift"]):
        opinions.append({
            "title": "Apple의 움직임이 우리의 배포를 결정합니다",
            "body": "Apple이 발표하거나 변경하는 것은 무엇이든 VX에 직접 영향을 미칩니다. "
                    "로컬 AI에 대한 입장, App Store 정책, 개발자 도구 — 이 모든 것이 "
                    "Genesis가 사용자가 사는 플랫폼에 도달하는 능력에 직접 연결됩니다.",
            "action": "Apple 개발자 뉴스를 최신 상태로 유지하십시오. 온디바이스 AI에 대한 "
                      "WWDC 발표는 기회일 수도, 위협일 수도 있습니다."
        })

    # 특별히 매칭된 것이 없을 때의 기본 의견
    if not opinions:
        opinions.append({
            "title": "조용한 하루지만, 작업은 계속됩니다",
            "body": "오늘 업계에 큰 변화는 없습니다. 괜찮습니다. 가장 중요한 작업은 반응적인 것이 아니라 "
                    "— 주와 달에 걸쳐 복리로 쌓이는 꾸준한 일일 빌드입니다. Genesis는 "
                    "뉴스에서 무슨 일이 일어나서가 아니라, 이 코드베이스에서 무슨 일이 "
                    "일어나기 때문에 매일 강해집니다.",
            "action": "3일 마일스톤에 집중하십시오. 출시가 항상 전략을 이깁니다."
        })

    # HTML 빌드 — 근거 기반, 명확한 논리, 구체적 액션
    opinions_html = ""
    for op in opinions[:4]:
        genesis_can_do = op.get("genesis_action", "")
        founder_should = op.get("founder_action", "")
        limitation = op.get("limitation", "")

        action_html = f'<p class="opinion-action" style="margin-bottom:6px;"><span style="font-weight:700; color:var(--color-ink);">Genesis가 할 일:</span> {genesis_can_do}</p>' if genesis_can_do else ""
        founder_html = f'<p class="opinion-action" style="margin-bottom:6px;"><span style="font-weight:700; color:var(--color-ink);">파운더 판단 필요:</span> {founder_should}</p>' if founder_should else ""
        limit_html = f'<p class="opinion-action"><span style="font-weight:700; color:var(--color-notice);">한계:</span> {limitation}</p>' if limitation else ""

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
