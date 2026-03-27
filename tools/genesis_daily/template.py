"""HTML/CSS template — header, footer, section wrappers. Design is NYTimes-inspired."""


def build_page(date_str, weekday, time_str, news_html, update_html, system_html, opinions_html):
    """Assemble the four sections into the final HTML page."""
    return f"""<!DOCTYPE html>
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

  /* MASTHEAD */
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

  /* SECTION HEADERS */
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

  /* SECTION 1: NEWS */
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

  /* SECTION 2: GENESIS UPDATE */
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

  /* SECTION 3: GENESIS OPINIONS */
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

  /* EMPTY STATE */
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

  /* FOOTER */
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

  /* RESPONSIVE */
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

<!-- MASTHEAD -->
<header class="masthead">
  <div class="masthead-date">{weekday}, {date_str}</div>
  <h1 class="masthead-title">Genesis 데일리</h1>
  <div class="masthead-rule"></div>
  <div class="masthead-tagline">파운더를 위한 인텔리전스 브리핑 &middot; {time_str}</div>
</header>

<!-- SECTION 1: NEWS -->
<div class="section-divider"></div>
<div class="section-wrapper">
  <div class="section-header">
    <span class="section-number">I</span>
    <h2 class="section-title">뉴스</h2>
  </div>
  {news_html}
</div>

<!-- SECTION 2: GENESIS UPDATE -->
<div class="section-divider"></div>
<div class="section-wrapper">
  <div class="section-header">
    <span class="section-number">II</span>
    <h2 class="section-title">Genesis 업데이트</h2>
  </div>
  {update_html}
</div>

<!-- SECTION 3: SYSTEM STATUS -->
<div class="section-divider"></div>
<div class="section-wrapper">
  <div class="section-header">
    <span class="section-number">III</span>
    <h2 class="section-title">시스템 상태</h2>
  </div>
  {system_html}
</div>

<!-- SECTION 4: GENESIS OPINIONS -->
<div class="section-divider"></div>
<div class="section-wrapper">
  <div class="section-header">
    <span class="section-number">IV</span>
    <h2 class="section-title">Genesis 의견</h2>
  </div>
  <p class="opinions-intro">오늘의 뉴스가 파운더와 Genesis에게 의미하는 것 &mdash; 근거 기반 분석, 구체적 판단, 그리고 Genesis가 할 수 있는 것과 없는 것.</p>
  {opinions_html}
</div>

<!-- FOOTER -->
<footer class="footer">
  <div class="footer-logo">Genesis AI</div>
  <div class="footer-meta">{time_str} 생성 &middot; 모든 데이터 로컬 처리, 클라우드 없음</div>
</footer>

</body>
</html>"""
