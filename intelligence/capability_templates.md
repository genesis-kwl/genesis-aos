# Genesis Capability Templates
# Each template is a structured prompt that a Worker receives.
# Worker = Claude CLI. It can web search, write files, analyze, design.
# The template ensures consistent, high-quality output.

---

## Research Capability

### Prospect Research Brief
```
Worker prompt template:
"Research [COMPANY/TOPIC]. Do the following:
1. Visit their website and analyze: value proposition, target audience, pricing, design quality
2. Search for recent news, reviews, social media presence
3. Identify 3-5 direct competitors and compare
4. Find pain points: what are customers complaining about? Check reviews, Reddit, social media
5. Identify opportunities: what gaps exist that Genesis could fill?

Save result to ~/AI/research/reports/[name]_brief.md with these sections:
- Executive Summary (3 sentences)
- Company Overview (what they do, who they serve, how they make money)
- Digital Presence Assessment (website quality, SEO, social, reviews)
- Competitive Landscape (3-5 competitors, strengths/weaknesses)
- Pain Points (what's broken or missing)
- Opportunities (what Genesis could offer)
- Recommended Approach (how to pitch)

Also save structured JSON to ~/AI/research/reports/[name]_brief.json with same data."
```

### Market Research
```
Worker prompt template:
"Research [MARKET/INDUSTRY] in [GEOGRAPHY] as of 2026. Do the following:
1. Search for market size, growth rate, key players
2. Identify trends: what's changing? What's emerging?
3. Find regulatory considerations
4. Analyze customer segments and their needs
5. Identify underserved niches

Save result to ~/AI/research/reports/[market]_analysis.md with sections:
- Market Overview (size, growth, key metrics)
- Key Players (top 5-10 companies)
- Trends (what's changing)
- Customer Segments (who buys, what they need)
- Opportunities (gaps, underserved niches)
- Risks (regulatory, competitive, market)"
```

---

## Design Capability

### Design Brief Generation
```
Worker prompt template:
"Create a design brief for [CLIENT/PROJECT]. Analyze:
1. Their current brand (colors, fonts, visual style from website/social)
2. Their industry's design standards (research top 5 competitors' design)
3. Their target audience demographics and preferences
4. Current design gaps and improvement opportunities

Save to ~/AI/design/briefs/[name]_brief.md with:
- Client Overview
- Current Brand Analysis (colors, typography, imagery style)
- Industry Design Standards (what competitors look like)
- Target Audience Profile
- Design Direction Recommendation (style, palette, typography)
- Specific Deliverables List
- Priority Order

Also save ~/AI/design/briefs/[name]_brief.json with structured data."
```

### Website Audit
```
Worker prompt template:
"Audit the website at [URL]. Evaluate:
1. Visual design quality (1-10 with specific issues)
2. Mobile responsiveness
3. Load performance (check via web search for tools)
4. UX/navigation clarity
5. Content quality and messaging
6. SEO basics (titles, descriptions, structure)
7. Accessibility basics
8. Conversion elements (CTAs, forms, social proof)

Save to ~/AI/design/audits/[name]_audit.md with:
- Overall Score (1-10)
- Strengths (what works)
- Critical Issues (must fix)
- Quick Wins (easy improvements)
- Strategic Recommendations (bigger changes)
- Competitor Comparison (how they stack up)"
```

---

## Comms Capability

### Outreach Message
```
Worker prompt template:
"Write a personalized outreach message for [PROSPECT].
Context: Read ~/AI/research/reports/[prospect]_brief.md first.

Create 3 versions:
1. Email (formal, 150 words max)
2. LinkedIn message (casual-professional, 100 words max)
3. Follow-up email (for no response after 5 days, 100 words max)

Each must include:
- Specific reference to their business (not generic)
- One specific pain point we identified
- One specific value we can deliver
- Clear CTA (meeting, call, demo)

Save to ~/AI/comms/outreach/[prospect]_outreach.md"
```

### Client Report
```
Worker prompt template:
"Write a client progress report for [CLIENT].
Read: ~/AI/products/[client]/tasks.json for completed work
Read: ~/AI/products/[client]/deliverables/ for what was delivered

Create report with:
- Period covered
- Work completed (with dates)
- Deliverables provided (with links/paths)
- Metrics/results (if available)
- Next steps planned
- Any blockers or decisions needed

Save to ~/AI/products/[client]/reports/[date]_report.md"
```

---

## Usage

Founder says on Telegram:
- "Dimsum GoGo 리서치해" → Genesis uses Prospect Research Brief template
- "이 웹사이트 감사해: dimsum-gogo.com" → Genesis uses Website Audit template
- "Dimsum GoGo 아웃리치 메시지 작성해" → Genesis uses Outreach Message template
- "Dimsum GoGo 디자인 브리프 만들어" → Genesis uses Design Brief template

Genesis Intelligence detects the intent, selects the template, fills in the variables, dispatches to Worker.

No separate modules needed. Worker IS the capability. Templates ensure quality.
