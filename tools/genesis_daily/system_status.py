"""Genesis Daily — Section 3: System Status module.

Extracted from genesis_daily_unified.py.
Single export: build_system_status_html(overnight, hypotheses)
"""


def build_system_status_html(overnight: dict, hypotheses: list) -> str:
    """Build Section 3: 시스템 상태 — what the Founder actually needs to know.

    Args:
        overnight: dict with memory stats, e.g. {"memory": {"total": N, "core": N}, ...}
        hypotheses: list of (name, status, detail) tuples

    Returns:
        HTML string for the system status section.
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
