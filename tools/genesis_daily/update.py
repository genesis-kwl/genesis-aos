"""
Genesis Daily — Section II: Genesis 업데이트

Extracted from genesis_daily_unified.py for modular maintenance.
Builds the Genesis update/overnight briefing section as HTML.
"""

import re
from pathlib import Path


def _strip_markdown(text):
    """Remove markdown artifacts — output must be pure HTML-safe text."""
    text = re.sub(r'```[\s\S]*?```', '', text)   # fenced code blocks
    text = re.sub(r'`([^`]*)`', r'\1', text)      # inline code
    text = re.sub(r'\*\*([^*]*)\*\*', r'\1', text) # bold
    text = re.sub(r'\*([^*]*)\*', r'\1', text)     # italic
    text = re.sub(r'__([^_]*)__', r'\1', text)     # bold alt
    text = re.sub(r'_([^_]*)_', r'\1', text)       # italic alt
    text = re.sub(r'^#{1,6}\s+', '', text, flags=re.MULTILINE)  # headings
    text = re.sub(r'^-{2,}$', '', text, flags=re.MULTILINE)     # horizontal rules
    text = re.sub(r'^\s*[-*+]\s+', '', text, flags=re.MULTILINE) # list bullets
    text = re.sub(r'^\s*\d+\.\s+', '', text, flags=re.MULTILINE) # numbered lists
    text = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', text)  # links
    return text.strip()


def build_update_html(overnight, hypotheses, reminders, overnight_dispatches, insights):
    """Build Section 2: Genesis 업데이트 — briefing style, not a task list.

    Merges overnight results + Genesis update into one narrative section.
    Each completed task is explained: what capability, what problem, why it matters.

    Args:
        overnight: dict with optional 'briefing' key for morning context.
        hypotheses: list of hypothesis dicts (reserved for future use).
        reminders: list of reminder dicts with 'priority', 'title', 'body'.
        overnight_dispatches: list of dispatch result dicts with 'status', 'summary', etc.
        insights: list of insight strings from the thinking engine.

    Returns:
        HTML string for the Genesis update section.
    """
    update_html = ""

    # Reminders — urgent items first, briefing style
    if reminders:
        update_html += '<div class="update-group">'
        update_html += '<h3 class="update-group-title">파운더 주의사항</h3>'
        for r in reminders:
            priority = r.get("priority", "normal").upper()
            dot_class = "dot-urgent" if priority == "HIGH" else "dot-notice"
            title = _strip_markdown(r.get("title", "리마인더"))
            body = _strip_markdown(r.get("body", ""))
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
                summary = _strip_markdown(d.get("summary", "완료됨"))
                capability = _strip_markdown(d.get("capability", ""))
                problem_solved = _strip_markdown(d.get("problem_solved", ""))
                why_matters = _strip_markdown(d.get("why_matters", ""))

                narrative = f"<p class='update-label'>{summary}</p>"
                detail_parts = []
                if capability:
                    detail_parts.append(f"새로운 기능: {capability}")
                if problem_solved:
                    detail_parts.append(f"해결한 문제: {problem_solved}")
                if why_matters:
                    detail_parts.append(f"의미: {why_matters}")
                if not detail_parts:
                    # Derive unique context from summary instead of generic filler
                    detail_parts.append(
                        f"작업 {task_name} 완료. {summary}"
                    )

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
                summary = _strip_markdown(d.get("summary", "실패"))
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
        briefing_clean = _strip_markdown(briefing)
        briefing_lines = [l.strip() for l in briefing_clean.split("\n") if l.strip()]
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
            update_html += f'<p class="update-detail">{_strip_markdown(i[:300])}</p>'
        update_html += '</div>'

    # Version status — where are we in the build
    v002_plan = Path.home() / "genesis" / "v002_plan.md"
    if v002_plan.exists():
        update_html += '<div class="update-group">'
        update_html += '<h3 class="update-group-title">현재 위치</h3>'
        update_html += '<p class="update-detail">v001 PASS 완료. v002 "먼저 움직이는 AI" 진행 중. '
        update_html += 'Proactive Module, Emotion Module, Validation Module 구축 중입니다.</p>'
        update_html += '</div>'
    else:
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
        update_html += 'Genesis AOS는 계속 진화 중입니다.</p>'
        update_html += '</div>'

    if not update_html:
        update_html = '<div class="empty-state"><p>야간 활동 보고 사항이 없습니다.</p></div>'

    return update_html
